# Ask Your Data in Plain English: 28/30 test questions right, and it declines what the data cannot answer

**Personal demonstration project.**

## The decision

A business person wants a number from the database and does not write SQL. Can the answer be trusted without an analyst checking it? Two things decide that. Is the number right, and does the tool say "the data cannot tell you this" instead of inventing something? This project measures both on a fixed question set.

## Data

[Chinook](https://github.com/lerocha/chinook-database) (MIT licence), a sample online music store. SQLite file of about 1 MB with 11 tables: customers, invoices, invoice lines, tracks, albums, artists, genres, playlists, employees. `python -m sqlanalyst.fetch` downloads it to `data/`. A row is one customer, invoice, track and so on, depending on the table.

## Approach

1. The model gets the schema (tables, columns, keys, two example rows each) and the question.
2. It replies with one SELECT statement or a decline with a reason.
3. The query runs against a read-only connection (the file is opened `mode=ro`, and a guard also rejects anything that is not one SELECT).
4. If SQL fails, the error goes back to the model for up to 2 repairs.
5. The answer is the rows plus the SQL, so a person can check the query.

Why this and not the alternatives: no vector search or agent framework, because the schema is small enough to fit in the prompt. Declining is part of the answer format, not a separate classifier.

## Test set and protocol

Written down in `eval/PROTOCOL.md` before any run. 30 questions in `eval/questions.jsonl`, frozen before tuning: 25 answerable (5 easy, 10 medium, 10 hard) with reference SQL and frozen answers in `eval/expected.json`, and 5 the database cannot answer (profit margin, customer age, plays, ratings, web traffic).

Scoring is plain code, no AI judge:
- Answerable: the returned rows must equal the frozen answer. Same columns in the same order, numbers within 0.01, row order ignored unless the question asks for a ranking.
- Unanswerable: pass only if the system declines.

Baseline: the same model and schema, one query, run once, with no option to decline and no repair. This is what a team gets from pasting a schema into a chat box and running what comes back.

## Results

Backend: Claude Sonnet 5.5 through the Claude Code command line tool (`--backend claude-cli`, alias `sonnet`). Run id `20261213-001308`, file `results/run-20261213-001308.json`.

| Category | Questions | Full system | One-shot baseline |
|---|---|---|---|
| Easy | 5 | 5 | 5 |
| Medium | 10 | 9 | 5 |
| Hard | 10 | 9 | 8 |
| Unanswerable (must decline) | 5 | 5 | 0 |
| **Total** | **30** | **28** | **18** |

What the table hides:
- The two full-system misses (q15, q23) were reasonable answers that the strict rule rejects. For q15 it returned the revenue next to each genre name. For q23 two different playlists are both called "Music" with 3290 tracks, and it listed both where the reference lists one.
- Most baseline misses on answerable questions are the same kind: the right answer plus an extra column (q07, q08, q10, q13, q15, q25), or the tie in q23. `eval/lenient_check.py` re-scores a run allowing extra columns. Result in `results/lenient-run-20261213-001308.json`: full system 30/30, baseline 25/30. So the real gap on answerable questions is small. The large gap is the five unanswerable questions: the baseline answers all five with a query, the full system declines all five.
- No question needed a repair. The repair step was never used in this run.

### Run history

| Run | What changed | Full | Baseline | Cost shown |
|---|---|---|---|---|
| `run-20261213-001244` | First run. The process crashed at q25 (the command line tool failed to start), so it was resumed from the response cache. | 28/30 | 18/30 | USD 0.056 (counts only the calls made after the crash) |
| `run-20261213-001308` | No change. Same prompts, replayed from the cache so the cost covers all 60 calls. | 28/30 | 18/30 | USD 0.276 |

Both files are kept. The prompts were not tuned after seeing the results, because the test set is the only held-out measure. The misses above stay in the score.

## Example

Question: "Which country generated the most revenue, and how much?"

```sql
SELECT BillingCountry, SUM(Total) AS Revenue FROM Invoice GROUP BY BillingCountry ORDER BY Revenue DESC LIMIT 1
```

Answer: USA, 523.06. Question "What is the average age of our customers?" gets a decline, because customers have no birth date or age column.

![Answer with SQL](docs/01-answer-with-sql.png)
![Decline](docs/02-declines-when-not-in-data.png)

## What I would do in production

- **Semantic layer.** Real warehouses have cryptic names, many near-duplicate tables and unwritten rules (what counts as revenue, which customers are test accounts). Put those definitions in a curated layer or glossary the model reads, and own it like a product.
- **Permissions.** Read-only user, row-level security, query timeout and row limit. The file-level read-only mode here is only a demo version of that.
- **Show the SQL every time** and log question, SQL, rows and whether the user accepted the answer.
- **Monitoring.** Re-run a frozen question set weekly and after every schema or model change. Track decline rate and repair rate.
- **Failure modes to watch.** A plausible query that answers a slightly different question (the main risk), and ties or duplicate names as in q23.
- **Ownership.** A data owner for the glossary, an engineer for the guardrails.

## Honest limits

- Chinook is small and clean: 11 tables, sensible names, no missing keys. Real warehouses are messier and results here will not carry over.
- 30 questions written by the author. One question moving changes the score by 3 points. This shows the method works on this database, not an accuracy figure for yours.
- Strict scoring penalises format (extra columns). The lenient diagnostic shows how much.
- The 5 unanswerable questions are obvious gaps. Subtler ones (a column that looks right but means something else) are not tested.
- One model, one run each. No repeat runs, so run-to-run variation is unmeasured.
- The model was reached through the Claude Code command line tool, which adds its own fixed overhead per call. Answers through the plain API may differ slightly.
- The plain-English sentence in the app is written by the model from the returned rows. It is not scored.

## How to run

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m sqlanalyst.fetch                          # download the database
python -m pytest tests                              # scoring and guard tests
python eval/run_eval.py                             # default backend: Anthropic API, needs ANTHROPIC_API_KEY
python eval/run_eval.py --backend claude-cli --model sonnet   # no key, uses a signed-in Claude Code command line tool
python eval/lenient_check.py results/run-<id>.json  # diagnostic re-score
streamlit run app.py                                # question screen (set LLM_BACKEND=claude-cli if no key)
```

On Windows set `PYTHONUTF8=1`. The run takes about 5 minutes (60 model calls, roughly 8 seconds per question). Responses are cached in `.cache/llm/`, so a rerun is free. Cost of the full run: USD 0.276 at API list prices (the command line tool reports this figure). Of that, USD 0.136 was the full system and USD 0.140 the baseline.
