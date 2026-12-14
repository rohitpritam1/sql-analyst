# Decisions

- **Schema in the prompt, no retrieval.** 11 tables fit in about 3,400 characters. Retrieval would add moving parts with nothing to gain here. At 100x scale (hundreds of tables) this changes: retrieve relevant tables and glossary entries first.
- **Decline is a first-class answer.** The output format has a decline option with a reason. An unanswerable question is a scored test case, because a wrong confident number is worse than no number.
- **Two baselines.** The first baseline was SQL only, as a chat-box user would run it. It could only refuse inside a SELECT, so its 0/5 on unanswerable questions overstated the gap (4 of its 5 answers were refusals written as text). The second baseline is the same one shot with a decline option and nothing else. The second is the fair comparison: 29/30 against 23/30. The remaining gap is answer shape (extra columns), which the full system's prompt rules out.
- **Repair is unproven.** It never ran in 30 questions, so it is not a measured benefit. It stays as a safety net.
- **Strict scoring rule kept.** Extra columns fail. I kept this because it is the rule in the protocol file, and added a separate lenient diagnostic instead of changing the headline.
- **No prompt tuning after the first run.** Two misses were visible, but fixing the prompt against known test questions would use up the held-out set. They stay in the score and are explained.
- **One reference answer was fixed.** q23 used LIMIT 1 on a tie. I corrected the frozen answer (new file, old one kept), re-scored both systems, and added a tie check for every reference query. Lesson: check reference SQL for ties before freezing.
- **Read-only in layers.** The database file is opened read-only, `query_only` is on, and a SQLite authorizer refuses anything that is not a plain read. The SELECT-only text check is a first filter, not the safety layer.
- **Deliberately not done.** No chart generation, no multi-turn chat memory, no multi-database support, no repeat runs for variance, no human review of the unanswerable list beyond the author.
- **At 100x scale.** A curated semantic layer owned by the data team, query cost limits, per-user permissions, a weekly regression set, and human review for questions that drive money decisions.
