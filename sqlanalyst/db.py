"""Read-only access to the sample database: schema text for the model, and safe query execution."""
import re
import sqlite3
from pathlib import Path

from .fetch import DB_PATH

MAX_ROWS = 200
_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def _authorizer(action, *_):
    """Let SQLite itself refuse anything that is not a plain read (no writes, PRAGMA, ATTACH)."""
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    # mode=ro: the database file itself refuses writes, whatever the SQL says
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.execute("pragma query_only = on")
    return conn


def schema_text(conn: sqlite3.Connection, sample_rows: int = 2) -> str:
    """Tables, columns, keys and a couple of example rows, as plain text for the prompt."""
    out = []
    tables = [r[0] for r in conn.execute(
        "select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
    for t in tables:
        cols = conn.execute(f'pragma table_info("{t}")').fetchall()
        fks = conn.execute(f'pragma foreign_key_list("{t}")').fetchall()
        fk_map = {fk[3]: f"{fk[2]}.{fk[4]}" for fk in fks}
        parts = []
        for _, name, ctype, _, _, pk in cols:
            tag = " PK" if pk else ""
            if name in fk_map:
                tag += f" -> {fk_map[name]}"
            parts.append(f"{name} {ctype}{tag}")
        n = conn.execute(f'select count(*) from "{t}"').fetchone()[0]
        out.append(f"TABLE {t} ({n} rows): " + ", ".join(parts))
        if sample_rows:
            rows = conn.execute(f'select * from "{t}" limit {sample_rows}').fetchall()
            for row in rows:
                out.append("  e.g. " + " | ".join(str(v)[:40] for v in row))
    return "\n".join(out)


class QueryError(Exception):
    pass


def run_query(conn: sqlite3.Connection, sql: str, max_rows: int = MAX_ROWS):
    """Run one read-only SELECT. Returns (column_names, rows)."""
    s = sql.strip().rstrip(";").strip()
    if ";" in s:
        raise QueryError("Only one statement is allowed.")
    if not re.match(r"^(select|with)\b", s, re.I):
        raise QueryError("Only SELECT queries are allowed.")
    conn.set_authorizer(_authorizer)
    try:
        cur = conn.execute(s)
        rows = cur.fetchmany(max_rows + 1)
    except sqlite3.Error as e:
        raise QueryError(str(e)) from e
    finally:
        conn.set_authorizer(None)
    cols = [d[0] for d in cur.description or []]
    return cols, rows[:max_rows]
