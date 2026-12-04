# Ask Your Data in Plain English

**Personal demonstration project, work in progress.** Plain-English business questions are turned into SQL, run read-only against a public sample database, and answered with the number and the query used. A fixed set of test questions scores it.

## Data

[Chinook](https://github.com/lerocha/chinook-database) (MIT licence): a sample online music store with customers, invoices, tracks, albums, genres and staff. `python -m sqlanalyst.fetch` downloads it to `data/`.

## Test set

`eval/questions.jsonl` holds 30 questions, written and frozen before any tuning:

- 25 answerable (5 easy, 10 medium, 10 hard), each with a reference SQL query. Their answers are frozen in `eval/expected.json`.
- 5 the database cannot answer (profit margin, customer age, plays, ratings, web traffic). The right response is to decline.
