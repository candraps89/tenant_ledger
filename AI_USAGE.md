# AI usage
OpenAI Codex read the saved challenge, helped design the schema and API, generated the implementation and sample workbook, wrote tests and ran the checks.
Key prompts requested FastAPI with SQLite, Excel input per firm, duplicate and bad-row handling, quarter-end balances, audit history and a resumable handoff.
The user rejected automatic two-client transfers and chose one TRANSFER_IN or TRANSFER_OUT per input row.
The implementation uses immutable self-referencing reversal entries instead of the initial separate reversal table.
Validation includes concurrent retries, cross-firm reads and writes, an audit failure rollback and totals above SQLite's signed integer range.
The user requested comments and a separate database layer. Codex moved SQL into repositories and checked the public OpenAPI schema and test suite after the refactor.
Codex implemented the requested insert-first duplicate check and tested that a new transaction skips the existing-transaction lookup.
