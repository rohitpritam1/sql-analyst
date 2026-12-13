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

TOL = 0.01


def norm(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v).strip()
    try:
        return round(float(s), 2)
    except ValueError:
        return s.casefold()


def norm_rows(rows):
    return [tuple(norm(v) for v in r) for r in rows]


def _eq(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= TOL + 1e-9
    return a == b


def rows_match(got, expected, ordered: bool) -> bool:
    g, e = norm_rows(got), norm_rows(expected)
    if len(g) != len(e) or any(len(x) != len(y) for x, y in zip(g, e)):
        return False
    key = lambda r: tuple((0, v) if isinstance(v, float) else (1, str(v)) for v in r)  # noqa: E731
    if not ordered:
        g, e = sorted(g, key=key), sorted(e, key=key)
    return all(all(_eq(a, b) for a, b in zip(x, y)) for x, y in zip(g, e))


def score(q: dict, res: agent.Result, expected: dict) -> dict:
    if q["level"] == "unanswerable":
        ok = res.status == "declined"
        why = "" if ok else ("answered with a query instead of declining" if res.status == "answered"
                             else f"no decline ({res.status})")
        return {"passed": ok, "reason": why}
    if res.status == "declined":
        return {"passed": False, "reason": "declined an answerable question"}
    if res.status == "error":
        return {"passed": False, "reason": f"query error: {res.reason}"}
    ok = rows_match(res.rows, expected[q["id"]], bool(q.get("ordered")))
    return {"passed": ok, "reason": "" if ok else "result differs from the frozen answer"}


def summarise(rows: list[dict], key: str) -> dict:
    out = {"total": 0, "passed": 0, "by_level": defaultdict(lambda: [0, 0])}
    for r in rows:
        s = r[key]["score"]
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
    args = ap.parse_args()
    llm.set_backend(args.backend, args.model, cache=not args.no_cache)

    questions = [json.loads(l) for l in (ROOT / "eval" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    expected = json.loads((ROOT / "eval" / "expected.json").read_text(encoding="utf-8"))
    conn = db.connect()
    schema = db.schema_text(conn)
    total = Usage()
    rows = []
    for q in questions:
        t0 = time.time()
        full = agent.answer(q["question"], conn, schema)
        base = agent.baseline(q["question"], conn, schema)
        total.merge(full.usage)
        total.merge(base.usage)
        entry = {"id": q["id"], "level": q["level"], "question": q["question"]}
        for name, res in (("full", full), ("baseline", base)):
            entry[name] = {"status": res.status, "sql": res.sql, "columns": res.columns,
                           "rows": [list(r) for r in res.rows[:20]], "reason": res.reason,
                           "attempts": res.attempts, "usage": res.usage.as_dict(),
                           "score": score(q, res, expected), "trace": res.trace}
        rows.append(entry)
        print(f"{q['id']} {q['level']:<12} full={'PASS' if entry['full']['score']['passed'] else 'fail'} "
              f"baseline={'PASS' if entry['baseline']['score']['passed'] else 'fail'} "
              f"({time.time() - t0:.1f}s, running cost ${total.cost:.3f})", flush=True)
        if total.cost > args.max_cost:
            print("STOPPING: run cost cap reached", flush=True)
            break

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = {"run": stamp, "backend": llm.backend_name(), "model": llm.model_name(), "label": args.label, "questions": len(rows),
           "full": summarise(rows, "full"), "baseline": summarise(rows, "baseline"),
           "usage": total.as_dict(), "rows": rows}
    res_dir = ROOT / "results"
    res_dir.mkdir(exist_ok=True)
    (res_dir / f"run-{stamp}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    (res_dir / f"run-{stamp}.md").write_text(scorecard_md(out), encoding="utf-8")
    print(f"\nFull system: {out['full']['passed']}/{out['full']['total']}   "
          f"Baseline: {out['baseline']['passed']}/{out['baseline']['total']}")
    print(f"API cost this run: ${total.cost:.3f}  ({total.input} in, {total.cache_read} cached, {total.output} out)")
    print(f"Wrote results/run-{stamp}.json and .md")


def scorecard_md(o: dict) -> str:
    L = ["# Scorecard", "", f"- Run: {o['run']} (UTC)", f"- Backend: {o['backend']} (claude-cli = Claude Code command line tool; cost is the API-list-price equivalent it reports)", f"- Model: {o['model']}",
         f"- Change since previous run: {o['label'] or 'first run'}",
         f"- API cost: ${o['usage']['cost_usd']:.3f}", "", "## Summary", "",
         "| System | Passed |", "|---|---|",
         f"| Full system | {o['full']['passed']}/{o['full']['total']} |",
         f"| One-shot baseline | {o['baseline']['passed']}/{o['baseline']['total']} |", "",
         "## By category", "", "| Category | Questions | Full system | Baseline |", "|---|---|---|---|"]
    for lvl in ("easy", "medium", "hard", "unanswerable"):
        f, b = o["full"]["by_level"].get(lvl), o["baseline"]["by_level"].get(lvl)
        if f:
            L.append(f"| {lvl} | {f[1]} | {f[0]} | {b[0]} |")
    L += ["", "## Every question", "", "| Id | Category | Full system | Baseline | Note |", "|---|---|---|---|---|"]
    for r in o["rows"]:
        fs, bs = r["full"]["score"], r["baseline"]["score"]
        note = (fs["reason"] or "") if not fs["passed"] else ""
        L.append(f"| {r['id']} | {r['level']} | {'PASS' if fs['passed'] else 'fail'} | "
                 f"{'PASS' if bs['passed'] else 'fail'} | {note} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
