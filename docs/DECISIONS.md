# Decisions

- **Schema in the prompt, no retrieval.** 11 tables fit in about 3,400 characters. Retrieval would add moving parts with nothing to gain here. At 100x scale (hundreds of tables) this changes: retrieve relevant tables and glossary entries first.
- **Decline is a first-class answer.** The output format has a decline option with a reason. An unanswerable question is a scored test case, because a wrong confident number is worse than no number.
- **Fair baseline, not a straw man.** Same model, same schema, one shot. The baseline is deliberately not told it may decline. A team using a chat box would not tell it either.
- **Strict scoring rule kept.** Extra columns fail. I kept this because it is the rule written before the run, and added a separate lenient diagnostic instead of changing the headline.
- **No tuning after the first run.** Two misses were visible, but fixing the prompt against known test questions would use up the held-out set. They stay in the score and are explained.
- **Read-only twice.** The database is opened read-only and the guard rejects non-SELECT text. Either alone could fail.
- **Deliberately not done.** No chart generation, no multi-turn chat memory, no multi-database support, no repeat runs for variance, no human review of the unanswerable list beyond the author.
- **At 100x scale.** A curated semantic layer owned by the data team, query cost limits, per-user permissions, a weekly regression set, and human review for questions that drive money decisions.
