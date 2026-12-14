"""Streamlit screen: ask a question, see the answer, the SQL and the rows. Read-only on the sample database."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from sqlanalyst import agent, db, llm  # noqa: E402

llm.set_backend(os.environ.get("LLM_BACKEND", "api"))
SAMPLES = [
    "Which country generated the most revenue, and how much?",
    "How many customers have never bought a Jazz track?",
    "Who does the employee Jane Peacock report to? Give the manager's first and last name.",
    "What is the average age of our customers?",
]

st.set_page_config(page_title="Ask Your Data in Plain English", layout="wide")
st.title("Ask Your Data in Plain English")
st.caption("Personal demonstration project. Sample database: Chinook, a small online music store. Queries run read-only.")

if "q" not in st.session_state:
    st.session_state.q = ""
cols = st.columns(len(SAMPLES))
for c, s in zip(cols, SAMPLES):
    if c.button(s, use_container_width=True):
        st.session_state.q = s
question = st.text_input("Your question", key="q")

if st.button("Ask", type="primary") and question.strip():
    conn = db.connect()
    with st.spinner("Writing and running the query..."):
        res = agent.answer(question.strip(), conn, db.schema_text(conn), summary=True)
    if res.status == "answered":
        st.success(res.answer.replace("$", "\\$"))
        st.markdown("**SQL used**")
        st.code(res.sql, language="sql")
        st.dataframe(pd.DataFrame(res.rows, columns=res.columns), use_container_width=True)
        st.caption(f"{res.attempts} attempt(s)")
    elif res.status == "declined":
        st.warning("This database cannot answer that. " + (res.reason or ""))
    else:
        st.error(f"Could not get a working query: {res.reason}")

st.divider()
st.subheader("Latest evaluation")
runs = sorted((ROOT / "results").glob("run-*.json"))
if runs:
    o = json.loads(runs[-1].read_text(encoding="utf-8"))
    st.write(f"Run {o['run']}, {o['backend']}, {', '.join(o.get('model_ids') or [o.get('model_alias', '')])}")
    table = [{"Category": k, "Questions": v[1], "Full system": v[0], "Baseline, SQL only": o["baseline"]["by_level"][k][0],
              "Baseline, may decline": o["baseline_decline"]["by_level"][k][0]}
             for k, v in o["full"]["by_level"].items()]
    table.append({"Category": "All", "Questions": o["full"]["total"], "Full system": o["full"]["passed"],
                  "Baseline, SQL only": o["baseline"]["passed"],
                  "Baseline, may decline": o["baseline_decline"]["passed"]})
    st.table(pd.DataFrame(table))
