# Tenant Ledger handoff

Work in /Users/macbook/Go/tenant_ladger. Python 3.12, FastAPI, SQLite, openpyxl.
Use .venv/bin/python locally. Run from repo root. Ignore .tools (local uv and Python).
Challenge requires incremental commits within 60 minutes of first commit. Check git log and git status before resuming.
No remote publication requested. Never commit API keys or live data.

Record external movements only. Each transfer is one signed client movement. Never create a counterparty.
Firm comes only from the authenticated user. Scope every lookup, join and write. Preserve immutable transaction history.
Planned milestones: schema/auth, ledger, Excel imports, reporting/audit, tests, sample and docs.
