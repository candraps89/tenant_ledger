# Tenant Ledger handoff

Work from /Users/macbook/Go/tenant_ledger. The user will handle staging and commits. Do not commit or publish.
The initial bootstrap commit is d4732cc. The challenge requires incremental commits within 60 minutes of the first.
Inspect git status including untracked files and git log before resuming. Keep secrets, .tools, .venv and databases out of Git.

## Current state
Service and sample complete. Verified 26 tests in the workspace and in a clean Python 3.12 environment.
Use .venv/bin/python here because system Python is 3.9. The local interpreter depends on .tools/python.
Run `.venv/bin/python -m pytest -q` and `.venv/bin/ruff check app scripts tests`.
Tests use temporary files. Starlette warns about future TestClient HTTPX support.
Run `.venv/bin/python -m scripts.seed` once for the demo. Save printed keys privately. Reruns preserve existing credentials.
The default database is ledger.sqlite3. Set LEDGER_DB for a separate file. Startup creates missing schema objects, with no migration framework.
Run `.venv/bin/python -m uvicorn app.main:app` and open /docs. All business routes use /api/v1 and Bearer keys.

## API structure
- app/main.py wires the routers. Each endpoint has a FastAPI handler in app/handlers. Request models live in app/schemas.py.
- Keep queries in app/repositories by domain. Pass the authenticated firm and request connection. Repositories never commit.
- app/database.py owns connection setup, transaction boundaries and row savepoints. The import service and individual write handlers group changes with their audit events.
- Follow POST /imports through handlers/imports.py, workbook.py, import_service.py, ledger.py and the import, transaction and audit repositories.

## Design and verification
- app/schema.sql defines seven tables and ledger_entries. app/database.py sets WAL, foreign keys, immutable triggers and immediate write transactions.
- app/auth.py resolves firm and role. Scope every read, join and write. Admin and advisor can post, admin alone can reverse and view audit logs. Support only looks up clients and its identity.
- app/ledger.py normalizes both input paths and attempts insertion first. Only a conflict on firm, source and external ID triggers a transaction lookup. Use decimal strings. One transfer row affects exactly one client. Never add a counterparty.
- app/workbook.py parses and app/import_service.py processes the Transactions worksheet. Savepoints isolate invalid rows. Unexpected failures roll back the whole batch including audit entries.
- POST /imports with source bank and samples/transactions.xlsx. A fresh demo yields five accepted, two rejected and one duplicate. Retry yields six duplicates and two rejections.
- app/handlers/reports.py serves /clients/CLIENT-001/balance?period=last_quarter or ?as_of=2026-01-31 and /clients/CLIENT-001/summary?month=2026-01. Expected January net is USD 1190.00.
- GET /audit-logs lists actor, UTC timestamp, action and details. Reversals reference originals. For corrections post a replacement with a fresh ID.
- README.md must stay within five lines and NOTES.md within ten. Update AI_USAGE.md honestly as work evolves.
