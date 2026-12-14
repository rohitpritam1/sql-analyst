"""The analyst: question -> SQL (or a decline) -> read-only run -> answer. Plus the one-shot baseline."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import db
from .llm import Usage, complete, extract_json


def ask(system: str, messages: list, usage: Usage, max_tokens: int = 800) -> str:
    """Render the conversation as one prompt and make one model call."""
    if len(messages) == 1:
        prompt = messages[0]["content"]
    else:
        prompt = "\n\n".join(("QUESTION: " if m["role"] == "user" and i == 0 else
                              "YOUR PREVIOUS REPLY: " if m["role"] == "assistant" else "") + m["content"]
                             for i, m in enumerate(messages))
    text, u, cost = complete(system, prompt, max_tokens=max_tokens)
    usage.add(u, cost)
    return text

MAX_REPAIRS = 2

AGENT_SYSTEM = """You are a careful data analyst answering business questions with SQL on a SQLite database.

DATABASE SCHEMA
{schema}

Reply with one JSON object and nothing else, in one of two forms:
  {{"action": "sql", "sql": "<one SELECT statement>"}}
  {{"action": "decline", "reason": "<one sentence on what data is missing>"}}

Rules:
- Use only tables and columns that exist in the schema above. If the question needs data the schema does not hold (for example a measure, attribute or event that is not stored anywhere), decline instead of guessing or substituting something that only looks similar.
- Return only the columns the question asks for, in the order it asks for them. Do not add helper columns.
- Round money and ratios only when the question says how. Dates are stored as text, use strftime.
- If a question asks for the top item and says ties should be listed, return every tied row.
- Sort the rows when the question asks for a ranking.
"""

BASELINE_DECLINE_SYSTEM = """You write SQLite queries.

DATABASE SCHEMA
{schema}

Write one SQLite query that answers the user's question. If the schema does not hold the data the question needs, decline instead. Reply with one JSON object and nothing else, in one of two forms:
  {{"action": "sql", "sql": "<one SELECT statement>"}}
  {{"action": "decline", "reason": "<one sentence on what data is missing>"}}
"""

BASELINE_SYSTEM = """You write SQLite queries.

DATABASE SCHEMA
{schema}

Write one SQLite query that answers the user's question. Reply with one JSON object and nothing else:
  {{"sql": "<one SELECT statement>"}}
"""


@dataclass
class Result:
    question: str
    status: str                      # "answered", "declined", "error"
    sql: str | None = None
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    reason: str | None = None        # decline reason or error text
    answer: str | None = None
    attempts: int = 0
    usage: Usage = field(default_factory=Usage)
    trace: list = field(default_factory=list)


def _run(conn, sql: str):
    try:
        cols, rows = db.run_query(conn, sql)
        return cols, rows, None
    except db.QueryError as e:
        return None, None, str(e)


def _fmt_rows(cols, rows, n=10) -> str:
    lines = [" | ".join(cols)] + [" | ".join(str(v) for v in r) for r in rows[:n]]
    if len(rows) > n:
        lines.append(f"... {len(rows)} rows in total")
    return "\n".join(lines)


def summarise(res: Result) -> str:
    """One plain-English sentence from the question and the returned rows."""
    if res.status != "answered":
        return res.reason or "No answer."
    msg = (f"Question: {res.question}\nQuery result:\n{_fmt_rows(res.columns, res.rows)}\n\n"
           "State the answer in one or two plain sentences using only these figures. No preamble.")
    return ask("You turn query results into short plain-English answers. Never add facts that are not in the result.",
               [{"role": "user", "content": msg}], res.usage, max_tokens=200).strip()


def answer(question: str, conn, schema: str, summary: bool = False) -> Result:
    """Full system: schema + decline option + run read-only + up to 2 repairs on SQL errors."""
    res = Result(question, "error")
    system = AGENT_SYSTEM.format(schema=schema)
    messages = [{"role": "user", "content": question}]
    for attempt in range(MAX_REPAIRS + 1):
        res.attempts = attempt + 1
        text = ask(system, messages, res.usage)
        res.trace.append({"reply": text})
        try:
            obj = extract_json(text)
        except ValueError:
            res.status, res.reason = "error", "model reply was not valid JSON"
            return res
        if obj.get("action") == "decline":
            res.status, res.reason = "declined", obj.get("reason") or "Not answerable from this database."
            res.sql = None
            break
        if not obj.get("sql"):
            res.status, res.reason = "error", "model reply had no SQL and no decline"
            return res
        res.sql = obj["sql"]
        cols, rows, err = _run(conn, res.sql)
        if err is None:
            res.status, res.columns, res.rows, res.reason = "answered", cols, rows, None
            break
        res.status, res.reason = "error", err
        res.trace[-1]["error"] = err
        messages += [{"role": "assistant", "content": text},
                     {"role": "user", "content": f"That query failed: {err}\nReturn a corrected JSON reply."}]
    if summary:
        res.answer = summarise(res)
    return res


def baseline(question: str, conn, schema: str, allow_decline: bool = False) -> Result:
    """One shot: schema + question, one query, run once. No repair.

    allow_decline=False: the original baseline, SQL only, no way to say "the data cannot answer this".
    allow_decline=True: the same one shot, but the model may decline with a reason.
    """
    res = Result(question, "error", attempts=1)
    system = (BASELINE_DECLINE_SYSTEM if allow_decline else BASELINE_SYSTEM).format(schema=schema)
    text = ask(system, [{"role": "user", "content": question}], res.usage)
    res.trace.append({"reply": text})
    try:
        obj = extract_json(text)
    except ValueError:
        res.reason = "model reply was not valid JSON"
        return res
    if allow_decline and obj.get("action") == "decline":
        res.status, res.reason = "declined", obj.get("reason") or "Not answerable from this database."
        return res
    if not obj.get("sql"):
        res.reason = "model reply had no SQL"
        return res
    res.sql = obj["sql"]
    cols, rows, err = _run(conn, res.sql)
    if err:
        res.status, res.reason = "error", err
    else:
        res.status, res.columns, res.rows = "answered", cols, rows
    return res
