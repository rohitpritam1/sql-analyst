import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import pytest  # noqa: E402

import run_eval as r  # noqa: E402
from sqlanalyst import db  # noqa: E402
from sqlanalyst.agent import Result  # noqa: E402
from sqlanalyst.llm import extract_json  # noqa: E402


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
