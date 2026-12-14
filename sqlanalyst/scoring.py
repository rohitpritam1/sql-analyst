"""Scoring rules, plain code. Used by eval/run_eval.py, eval/lenient_check.py and the tests."""
from __future__ import annotations

import re

TOL = 0.01

# Phrases that mark an answer as "the data cannot answer this" when a system wraps its refusal in a SELECT.
_REFUSAL = re.compile(r"cannot be (calculated|answered|determined)|not available|cannot (calculate|answer)", re.I)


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


def text_decline(rows) -> bool:
    """True if a returned result is really a refusal: some text cell says the data cannot answer the question."""
    return any(isinstance(v, str) and _REFUSAL.search(v) for r in rows for v in r)


def score(q: dict, res, expected: dict, count_text_declines: bool = False) -> dict:
    """Pass/fail for one question. `res` has .status, .rows and .reason (agent.Result or a stored row).

    count_text_declines=False is the headline rule: only an explicit decline counts.
    count_text_declines=True also counts an answer whose result text says the data cannot answer it.
    """
    if q["level"] == "unanswerable":
        ok = res.status == "declined"
        if not ok and count_text_declines and res.status == "answered" and text_decline(res.rows):
            return {"passed": True, "reason": "refusal written inside a SELECT"}
        why = "" if ok else ("answered with a query instead of declining" if res.status == "answered"
                             else f"no decline ({res.status})")
        return {"passed": ok, "reason": why}
    if res.status == "declined":
        return {"passed": False, "reason": "declined an answerable question"}
    if res.status == "error":
        return {"passed": False, "reason": f"query error: {res.reason}"}
    ok = rows_match(res.rows, expected[q["id"]], bool(q.get("ordered")))
    return {"passed": ok, "reason": "" if ok else "result differs from the frozen answer"}


def lenient(got, exp) -> bool:
    """Diagnostic: every expected row has a returned row that contains all its values (extra columns and rows allowed)."""
    g = [list(map(norm, r)) for r in got]
    for e in map(lambda r: list(map(norm, r)), exp):
        if not any(all(any(x == y or (isinstance(x, float) and isinstance(y, float) and abs(x - y) <= TOL) for y in row)
                       for x in e) for row in g):
            return False
    return True
