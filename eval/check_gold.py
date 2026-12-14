"""Gold-answer tie check. For every reference query that ends in LIMIT n, run it with LIMIT n+1 and flag it when the
extra row ties on a numeric value with the last kept row (the cut is then arbitrary and the frozen answer is unsafe).
    python eval/check_gold.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sqlanalyst import db  # noqa: E402


def tied_at_limit(conn, sql: str) -> bool:
    m = re.search(r"\blimit\s+(\d+)\s*$", sql.strip().rstrip(";"), re.I)
    if not m:
        return False
    n = int(m.group(1))
    _, rows = db.run_query(conn, sql[:m.start()] + f"limit {n + 1}")
    if len(rows) <= n:
        return False
    a, b = rows[n - 1], rows[n]
    return any(isinstance(x, (int, float)) and x == y for x, y in zip(a, b))


def main() -> int:
    conn = db.connect()
    flagged = []
    for line in (ROOT / "eval" / "questions.jsonl").read_text(encoding="utf-8").splitlines():
        q = json.loads(line)
        if q.get("gold_sql") and tied_at_limit(conn, q["gold_sql"]):
            flagged.append(q["id"])
    print("gold queries with a tie at the LIMIT cut:", flagged or "none")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
