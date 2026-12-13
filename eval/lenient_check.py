"""Diagnostic only, not the headline score. Re-scores a run allowing extra columns and extra helper values:
an answerable question passes if every expected row has a matching returned row that contains all its values.
Shows how much of each system's loss is answer format and how much is a wrong answer.
    python eval/lenient_check.py results/run-<timestamp>.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_eval import norm  # noqa: E402


def lenient(got, exp) -> bool:
    g = [list(map(norm, r)) for r in got]
    for e in map(lambda r: list(map(norm, r)), exp):
        if not any(all(any(x == y or (isinstance(x, float) and isinstance(y, float) and abs(x - y) <= 0.01) for y in row)
                       for x in e) for row in g):
            return False
    return True


def main(path: str):
    o = json.loads(Path(path).read_text(encoding="utf-8"))
    exp = json.loads((ROOT / "eval" / "expected.json").read_text(encoding="utf-8"))
    out = {"source": Path(path).name, "note": "diagnostic, extra columns allowed", "systems": {}}
    for sysname in ("full", "baseline"):
        passed, fixed = 0, []
        for r in o["rows"]:
            s = r[sysname]
            if r["level"] == "unanswerable":
                passed += s["score"]["passed"]
            elif s["score"]["passed"]:
                passed += 1
            elif s["status"] == "answered" and lenient(s["rows"], exp[r["id"]]):
                passed += 1
                fixed.append(r["id"])
        out["systems"][sysname] = {"passed": passed, "total": len(o["rows"]), "rescued_by_lenient_rule": fixed}
    dest = ROOT / "results" / f"lenient-{Path(path).stem}.json"
    dest.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out["systems"]))


if __name__ == "__main__":
    main(sys.argv[1])
