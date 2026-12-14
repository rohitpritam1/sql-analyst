import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from sqlanalyst import agent, scoring as r  # noqa: E402
from sqlanalyst import db  # noqa: E402
from sqlanalyst.agent import Result  # noqa: E402
from sqlanalyst.llm import Usage, extract_json  # noqa: E402


def test_numeric_rounding_and_text_numbers():
    assert r.rows_match([(2328.6000001,)], [[2328.6]], False)
    assert r.rows_match([("2010",)], [[2010]], False)
    assert not r.rows_match([(2328.7,)], [[2328.6]], False)


def test_order_only_matters_when_flagged():
    assert r.rows_match([("b",), ("a",)], [["a"], ["b"]], False)
    assert not r.rows_match([("b",), ("a",)], [["a"], ["b"]], True)


def test_extra_column_or_row_fails():
    assert not r.rows_match([("USA", 523.06, 1)], [["USA", 523.06]], False)
    assert not r.rows_match([("a",), ("b",)], [["a"]], False)


def test_unanswerable_needs_decline():
    q = {"id": "q99", "level": "unanswerable"}
    assert r.score(q, Result("x", "declined"), {})["passed"]
    assert not r.score(q, Result("x", "answered", rows=[(1,)]), {})["passed"]


def test_declining_an_answerable_question_fails():
    q = {"id": "q01", "level": "easy"}
    assert not r.score(q, Result("x", "declined"), {"q01": [[59]]})["passed"]


def test_read_only_guard():
    conn = db.connect()
    for bad in ("delete from Customer", "select 1; drop table Customer", "pragma table_info(Customer)"):
        with pytest.raises(db.QueryError):
            db.run_query(conn, bad)
    assert db.run_query(conn, "select count(*) from Customer")[1] == [(59,)]


def test_extract_json_handles_fences():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_read_guard_allows_valid_reads_with_keyword_like_names():
    conn = db.connect()
    assert db.run_query(conn, "select replace('abc', 'b', 'x') as replace_col")[1] == [("axc",)]
    assert db.run_query(conn, "select count(*) as \"create\" from Customer")[1] == [(59,)]


def test_text_decline_rule():
    q = {"id": "q27", "level": "unanswerable"}
    refusal = Result("x", "answered", rows=[("Cannot be calculated: no birth date column",)])
    proxy = Result("x", "answered", rows=[(298, "A Cor Do Sol", 2)])
    assert not r.score(q, refusal, {})["passed"]                                 # headline rule: not a decline
    assert r.score(q, refusal, {}, count_text_declines=True)["passed"]          # counted when asked
    assert not r.score(q, proxy, {}, count_text_declines=True)["passed"]        # a proxy answer is still a fail


def test_lenient_allows_extra_columns_and_rows():
    assert r.lenient([(1, "Music", 3290), (8, "Music", 3290)], [["Music", 3290]])
    assert not r.lenient([(1, "Rock", 10)], [["Music", 3290]])


class _Stub:
    """Replays canned model replies in order."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, system, prompt, model=None, max_tokens=800):
        self.prompts.append(prompt)
        return self.replies.pop(0), {"input": 1, "output": 1}, 0.0


def _answer(monkeypatch, replies, fn="answer", **kw):
    stub = _Stub(replies)
    monkeypatch.setattr(agent, "complete", stub)
    conn = db.connect()
    res = getattr(agent, fn)("how many customers?", conn, db.schema_text(conn), **kw)
    return res, stub


def test_agent_decline(monkeypatch):
    res, _ = _answer(monkeypatch, ['{"action": "decline", "reason": "no age column"}'])
    assert res.status == "declined" and res.reason == "no age column" and res.attempts == 1


def test_agent_repairs_a_failing_query(monkeypatch):
    res, stub = _answer(monkeypatch, ['{"action": "sql", "sql": "select nope from Customer"}',
                                      '{"action": "sql", "sql": "select count(*) from Customer"}'])
    assert res.status == "answered" and res.rows == [(59,)] and res.attempts == 2
    assert "That query failed" in stub.prompts[1]


def test_agent_gives_up_after_two_repairs(monkeypatch):
    bad = '{"action": "sql", "sql": "select nope from Customer"}'
    res, _ = _answer(monkeypatch, [bad, bad, bad])
    assert res.status == "error" and res.attempts == 3


def test_empty_sql_is_an_error_not_a_decline(monkeypatch):
    res, _ = _answer(monkeypatch, ['{"action": "sql", "sql": ""}'])
    assert res.status == "error"


def test_baseline_cannot_decline_unless_allowed(monkeypatch):
    res, _ = _answer(monkeypatch, ['{"sql": "select count(*) from Customer"}'], fn="baseline")
    assert res.status == "answered" and res.rows == [(59,)]
    res, _ = _answer(monkeypatch, ['{"action": "decline", "reason": "no data"}'], fn="baseline", allow_decline=True)
    assert res.status == "declined"
