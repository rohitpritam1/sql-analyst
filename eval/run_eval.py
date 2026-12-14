"""Run the full system and the one-shot baseline on all questions, score by code, write results/.

    python eval/run_eval.py [--label "what changed"] [--max-cost 1.0]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlanalyst import agent, db  # noqa: E402
from sqlanalyst import llm  # noqa: E402
from sqlanalyst.llm import Usage  # noqa: E402
from sqlanalyst.scoring import score  # noqa: E402

SYSTEMS = ("full", "baseline", "baseline_decline")
LABELS = {"full": "Full system", "baseline": "One-shot baseline (SQL only)",
          "baseline_decline": "One-shot baseline (may decline)"}


def summarise(rows: list[dict], key: str, score_key: str = "score") -> dict:
    out = {"total": 0, "passed": 0, "by_level": defaultdict(lambda: [0, 0])}
    for r in rows:
        s = r[key][score_key]
        out["total"] += 1
        out["passed"] += s["passed"]
        out["by_level"][r["level"]][0] += s["passed"]
        out["by_level"][r["level"]][1] += 1
    out["by_level"] = dict(out["by_level"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="", help="short note on what changed since the previous run")
    ap.add_argument("--max-cost", type=float, default=1.0, help="stop if this run's API cost passes this (USD)")
    ap.add_argument("--backend", choices=["api", "claude-cli"], default=os.environ.get("LLM_BACKEND", "api"))
    ap.add_argument("--model", default=None, help="model alias or id (cli default: sonnet, api default: claude-sonnet-5-5)")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--expected", default="expected_v2.json",
                    help="frozen answers in eval/ (expected_v2.json has the q23 tie fixed, expected.json is the original)")
    args = ap.parse_args()
    llm.set_backend(args.backend, args.model, cache=not args.no_cache)

    questions = [json.loads(l) for l in (ROOT / "eval" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    expected = json.loads((ROOT / "eval" / args.expected).read_text(encoding="utf-8"))
    conn = db.connect()
    schema = db.schema_text(conn)
    total = Usage()
    rows = []
    for q in questions:
        t0 = time.time()
        results = {"full": agent.answer(q["question"], conn, schema),
                   "baseline": agent.baseline(q["question"], conn, schema),
                   "baseline_decline": agent.baseline(q["question"], conn, schema, allow_decline=True)}
        entry = {"id": q["id"], "level": q["level"], "question": q["question"]}
        for name, res in results.items():
            total.merge(res.usage)
            entry[name] = {"status": res.status, "sql": res.sql, "columns": res.columns,
                           "rows": [list(r) for r in res.rows[:20]], "reason": res.reason,
                           "attempts": res.attempts, "usage": res.usage.as_dict(),
                           "score": score(q, res, expected),
                           "score_text_declines": score(q, res, expected, count_text_declines=True),
                           "trace": res.trace}
        rows.append(entry)
        print(f"{q['id']} {q['level']:<12} " + " ".join(
              f"{n}={'PASS' if entry[n]['score']['passed'] else 'fail'}" for n in SYSTEMS) + " "
              f"({time.time() - t0:.1f}s, running cost ${total.cost:.3f})", flush=True)
        if total.cost > args.max_cost:
            print("STOPPING: run cost cap reached", flush=True)
            break

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = {"run": stamp, "backend": llm.backend_name(), "model_alias": llm.model_name(),
           "model_ids": sorted(llm.MODEL_IDS), "replayed_calls_without_recorded_id": llm.UNRECORDED[0],
           "expected_file": args.expected, "label": args.label, "questions": len(rows),
           "usage": total.as_dict(), "rows": rows}
    for n in SYSTEMS:
        out[n] = summarise(rows, n)
        out[n + "_text_declines_counted"] = summarise(rows, n, "score_text_declines")
    res_dir = ROOT / "results"
    res_dir.mkdir(exist_ok=True)
    (res_dir / f"run-{stamp}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    (res_dir / f"run-{stamp}.md").write_text(scorecard_md(out), encoding="utf-8")
    print("\n" + "   ".join(f"{LABELS[n]}: {out[n]['passed']}/{out[n]['total']}" for n in SYSTEMS))
    print(f"API cost this run: ${total.cost:.3f}  ({total.input} in, {total.cache_read} cached, {total.output} out)")
    print(f"Wrote results/run-{stamp}.json and .md")


def scorecard_md(o: dict) -> str:
    ids = ", ".join(o["model_ids"]) or "not recorded"
    L = ["# Scorecard", "", f"- Run: {o['run']} (UTC)",
         f"- Backend: {o['backend']} (claude-cli = Claude Code command line tool; cost is the API-list-price equivalent it reports)",
         f"- Model alias: {o['model_alias']}. Exact model ids seen in responses: {ids}. "
         f"Replayed responses with no recorded id: {o['replayed_calls_without_recorded_id']}",
         f"- Frozen answers: eval/{o['expected_file']}",
         f"- Change since previous run: {o['label'] or 'first run'}",
         f"- API cost: ${o['usage']['cost_usd']:.3f}", "", "## Summary", "",
         "| System | Headline rule | Refusal written in a SELECT also counted |", "|---|---|---|"]
    for n in SYSTEMS:
        L.append(f"| {LABELS[n]} | {o[n]['passed']}/{o[n]['total']} | "
                 f"{o[n + '_text_declines_counted']['passed']}/{o[n + '_text_declines_counted']['total']} |")
    L += ["", "## By category (headline rule)", "", "| Category | Questions | " + " | ".join(LABELS[n] for n in SYSTEMS) + " |",
          "|---|---|---|---|---|"]
    for lvl in ("easy", "medium", "hard", "unanswerable"):
        cells = [o[n]["by_level"].get(lvl) for n in SYSTEMS]
        if cells[0]:
            L.append(f"| {lvl} | {cells[0][1]} | " + " | ".join(str(c[0]) for c in cells) + " |")
    L += ["", "## Every question", "", "| Id | Category | " + " | ".join(LABELS[n] for n in SYSTEMS) + " | Note |",
          "|---|---|---|---|---|---|"]
    for r in o["rows"]:
        fs = r["full"]["score"]
        L.append(f"| {r['id']} | {r['level']} | " + " | ".join("PASS" if r[n]["score"]["passed"] else "fail" for n in SYSTEMS)
                 + f" | {(fs['reason'] or '') if not fs['passed'] else ''} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
