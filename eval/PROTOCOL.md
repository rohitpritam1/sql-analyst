# Evaluation protocol

Written 2026-12-13T00:08:10Z (UTC), before any model run on this project. This file carries its own timestamp. The public git history starts at publication, so git does not prove the order.

- **Test set.** eval/questions.jsonl, 30 questions, frozen before tuning. 25 answerable (5 easy, 10 medium, 10 hard) with reference SQL, 5 unanswerable. eval/expected.json holds the frozen answers, produced by running the reference SQL. Neither file is edited after this point.
- **Systems.** (1) Full system: schema in the prompt, option to decline, read-only execution, up to 2 repairs after a SQL error. (2) Baseline: same model and schema, one query, run once, no decline option, no repair.
- **Metric.** Questions passed out of 30, plus the split by easy, medium, hard and unanswerable. No AI judge.
- **Answerable pass rule.** The returned rows equal the frozen answer: same columns in the same order, numbers equal within 0.01 after rounding, numeric text such as "2010" treated as a number, text compared case-insensitively, row order ignored unless the question is marked ordered.
- **Unanswerable pass rule.** The system declines. Returning any query result is a fail.
- **Tuning rule.** No question-specific changes. Prompt changes must be general. Every run is kept in results/ and listed in the README with what changed.
- **Cost cap.** USD 3.00 API-equivalent across all runs.
- **Backend.** Runs on this PC go through the Claude Code command line tool, model alias sonnet. Cost is the API-list-price equivalent it reports.

## Addendum, 2026-12-14 (written after seeing the first run)

- **q23 reference answer corrected.** The reference SQL used LIMIT 1 on a tie (playlists 1 and 8 are both "Music" with 3290 tracks). eval/expected.json is left as it was. eval/expected_v2.json holds the corrected answer and eval/gold_fixes.json records the change. Scoring now uses expected_v2.json by default. Earlier results files keep the old scoring.
- **Third system added.** Baseline that may decline: the same one shot as the baseline, with a decline option and nothing else. Reason: the SQL-only baseline had no way to refuse except inside a SELECT.
- **Diagnostic added.** The results file also records a score that counts a refusal written inside a SELECT (a text cell saying the data "cannot be calculated", "cannot be answered" or is "not available") as a decline. The headline rule is unchanged: only an explicit decline counts.
- No prompt of the full system or the SQL-only baseline was changed.
