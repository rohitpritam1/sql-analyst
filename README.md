# Ask Your Data in Plain English: as accurate as a one-shot prompt that may decline (30/30 each when extra columns are allowed), with exact answer shape and honest declines

**Personal demonstration project.**

## The decision

A business person wants a number from the database and does not write SQL. Can the answer be trusted without an analyst checking it? Two things decide that. Is the number right, and does the tool say "the data cannot tell you this" instead of inventing something? This project measures both on a fixed question set.

## Recommendation

- **Ship the full prompt for self-serve questions on a clean schema, with the SQL shown next to every answer.** The decline option and the "return only the columns asked" rule do the work. A one-shot baseline that may decline finds the same answers, in a different shape (30/30 for both on the lenient check). The strict score of 29/30 against 23/30 measures that shape, not extra accuracy.
- **Do not pay for a repair loop yet.** It was never used in 30 questions. Keep it as a safety net, not as a feature.
- **Effort and cost:** one model call per question to produce the query. 30 questions cost USD 0.136 at API list prices through the command line tool, which is USD 4.52 per 1,000 questions, or USD 45 a month at 10,000 questions a month. The app makes a second call to write the plain-English sentence, which is not in these figures, so its running cost is higher.
- **Revisit if** the schema grows past what fits in the prompt, the model changes, or the weekly frozen-set re-run shows the decline rate or the miss rate moving. Money decisions still get an analyst check.

## Data

[Chinook](https://github.com/lerocha/chinook-database) (MIT licence), a sample online music store. SQLite file of about 1 MB with 11 tables: customers, invoices, invoice lines, tracks, albums, artists, genres, playlists, employees. `python -m sqlanalyst.fetch` downloads it to `data/` and checks its SHA-256. A row is one customer, invoice, track and so on, depending on the table.

## Approach

1. The model gets the schema (tables, columns, keys, two example rows each) and the question.
2. It replies with one SELECT statement or a decline with a reason.
3. The query runs against a read-only connection (the file is opened `mode=ro`, `query_only` is on, and a SQLite authorizer refuses anything that is not a plain read).
4. If SQL fails, the error goes back to the model for up to 2 repairs. This step exists but was never needed in the evaluation.
5. The answer is the rows plus the SQL, so a person can check the query.

Why this and not the alternatives: no vector search or agent framework, because the schema is small enough to fit in the prompt. Declining is part of the answer format, not a separate classifier.

## Test set and protocol

Written down in `eval/PROTOCOL.md`, which carries its own timestamp (2026-12-13T00:08:10Z, before the first run). The public git history starts at publication, so git does not prove that order. 30 questions in `eval/questions.jsonl`: 25 answerable (5 easy, 10 medium, 10 hard) with reference SQL and frozen answers, and 5 the database cannot answer (profit margin, customer age, plays, ratings, web traffic).

Scoring is plain code, no AI judge:
- Answerable: the returned rows must equal the frozen answer. Same columns in the same order, numbers within 0.01, row order ignored unless the question asks for a ranking.
- Unanswerable: pass only if the system declines.

Three systems, same model and schema:
- **Full system.** Decline option, a rule to return only the columns asked, read-only run, up to 2 repairs.
- **Baseline, SQL only.** One query, no way to say "the data cannot answer this". This is what a team gets from pasting a schema into a chat box and running what comes back.
- **Baseline, may decline.** The same one shot, with a decline option added and nothing else. Added on 14 Dec 2026 (IST) because the SQL-only baseline has no way to refuse except inside a SELECT (see below).

One correction after the first run. The reference SQL for q23 ("Which playlist contains the most tracks?") used `LIMIT 1`, but two playlists are both named Music with 3290 tracks, so the frozen answer kept one of two tied rows. The corrected answer is in `eval/expected_v2.json` (change recorded in `eval/gold_fixes.json`). `python eval/check_gold.py` now flags any reference query with a tie at its LIMIT cut. q23 is the only one.

## Results

Models: `claude-sonnet-5-5`, run through the Claude Code command line tool (`--backend claude-cli`, alias `sonnet`). The 30 new calls on 14 Dec 2026 recorded this exact id. The 60 calls from the first runs (13 Dec 2026) recorded only the alias, and were replayed from the response cache. Run id `20261213-230837`, file `results/run-20261213-230837.json`.

| Category | Questions | Full system | Baseline, may decline | Baseline, SQL only |
|---|---|---|---|---|
| Easy | 5 | 5 | 5 | 5 |
| Medium | 10 | 9 | 5 | 5 |
| Hard | 10 | 10 | 8 | 8 |
| Unanswerable (must decline) | 5 | 5 | 5 | 0 |
| **Total** | **30** | **29** | **23** | **18** |

The fair comparison is the middle column. Strictly scored it is 29/30 against 23/30, but all seven baseline misses are extra columns. **On the lenient check that allows extra columns it is 30/30 against 30/30, so accuracy is tied and the difference is answer shape.**

What the table shows:
- **The decline gap was mostly a format effect.** The SQL-only baseline has no way to refuse except inside a query. For q26, q27, q29 and q30 it returned a SELECT whose text says the data cannot answer the question (for example `SELECT 'Cannot be calculated: the Customer table has no birth date or age column ...'`). Only q28 was a real wrong answer (purchases, labelled as a stand-in for plays). Count those four refusals and the SQL-only baseline scores 22/30, not 18 (field `baseline_text_declines_counted` in the results file). Give the baseline a decline option and it declines all five.
- **The remaining 6-point gap is answer shape.** The baseline's seven misses on answerable questions (q07, q08, q10, q13, q15, q23, q25) all add a column such as an id or a revenue figure next to the answer. The full system's prompt says "return only the columns the question asks for", and the strict rule rewards that. On `eval/lenient_check.py`, which allows extra columns and rows, the result is **30/30 full, 30/30 baseline that may decline, 25/30 SQL only** (`results/lenient-run-20261213-230837.json`).
- **The full system's one miss is q15**, where it returned the revenue next to each genre name. A reasonable answer that the strict rule rejects.
- **The repair step never ran.** Every full-system answer took one attempt, so in this evaluation the full system is a one-shot query with a better prompt and a decline option.
- **"Return only the columns asked" is the line that earns the 6 points,** and the strict rule rewards it. Treat 29 vs 23 as a measure of output discipline, not of SQL ability. Some extra columns are more useful than the frozen answer: for q23 the baseline adds the playlist id, which tells apart the two playlists both named Music.
- **The prompt was written by the person who wrote the questions.** The test set was committed (4 Dec 2026) before the agent code, and the prompt rules (columns asked only, list all tied rows, date functions) were written knowing the question types and the format of the reference SQL. The test set is therefore not held out from the prompt design, and the 6 points partly measure agreement between the prompt and the author's own answer format.

### Run history

| Run | What changed | Full | Baseline, SQL only | Baseline, may decline | Cost shown |
|---|---|---|---|---|---|
| `run-20261213-001244` | First run, original frozen answers. The process crashed at q25 (the command line tool failed to start), so it was resumed from the response cache. | 28/30 | 18/30 | not run | USD 0.056 (only the calls made after the crash) |
| `run-20261213-001308` | Not a new run. A replay of the first run from the cache so the cost covers all 60 calls. Same SQL on every row. | 28/30 | 18/30 | not run | USD 0.276 |
| `run-20261213-230837` | q23 reference answer corrected. Third system added. Full and SQL-only replies replayed from the cache, 30 new calls for the may-decline baseline. | 29/30 | 18/30 | 23/30 | USD 0.408 shown, of which USD 0.132 is new spend |

All files are kept. The first two used the original frozen answers, so they score q23 against the tied reference. The prompts of the full system and the SQL-only baseline were not changed after seeing results. `results/*.json` holds every raw model reply in `trace`, so each number can be re-scored without new calls.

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
- Strict scoring penalises format (extra columns), and all of the gap between the systems is format. The lenient diagnostic shows it.
- The prompt was written after the questions and the reference answers, and its rules match the format of those answers. Every change after the first run (the q23 fix, the second baseline) also helped the full system or was neutral for it.
- The q23 reference answer was wrong and was fixed after the first run. A reference answer found wrong after the fact is a sign others could be, although all 25 reference queries re-run to their frozen answers and `check_gold.py` finds no other tie. That tool only sees ties in numeric output columns, so 8 of the 11 reference queries with a LIMIT are not fully covered by it. A manual check of the sort values found no other tie.
- The 5 unanswerable questions are obvious gaps. Subtler ones (a column that looks right but means something else) are not tested.
- One model, one run each (the second run in the history is a cache replay, not a new run). No repeat runs, so run-to-run variation is unmeasured.
- The 60 first-run calls did not record the exact model id, only the alias `sonnet`.
- The model was reached through the Claude Code command line tool, which adds its own fixed overhead per call. Answers through the plain API may differ slightly.
- The plain-English sentence in the app is written by the model from the returned rows. It is not scored.

## How to run

Windows:
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
set PYTHONUTF8=1
python -m sqlanalyst.fetch                          # download the database, checks SHA-256
python -m pytest -q                                 # scoring, guard and agent tests
python eval/check_gold.py                           # tie check on reference queries
python eval/run_eval.py --backend claude-cli --model sonnet   # no key, uses a signed-in Claude Code command line tool
python eval/run_eval.py                             # default backend: Anthropic API, needs ANTHROPIC_API_KEY
python eval/lenient_check.py results/run-<id>.json  # diagnostic re-score
streamlit run app.py                                # question screen (set LLM_BACKEND=claude-cli if no key)
```

macOS and Linux:
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export PYTHONUTF8=1
python -m sqlanalyst.fetch
python -m pytest -q
python eval/check_gold.py
python eval/run_eval.py --backend claude-cli --model sonnet     # or leave out the flags to use the API with ANTHROPIC_API_KEY
python eval/lenient_check.py results/run-<id>.json
streamlit run app.py
```

A full run takes about 7 minutes (90 model calls, roughly 5 seconds per question). Responses are cached in `.cache/llm/` (not committed), so a rerun on the same machine is free. A stranger without the cache pays for new calls, about USD 0.41 at API list prices. Cost of the figures above: USD 0.408 shown for run `20261213-230837` (USD 0.136 full system, USD 0.140 SQL-only baseline, USD 0.132 may-decline baseline), of which USD 0.132 was new spend.
