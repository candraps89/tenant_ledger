# Tenant Ledger · Python 3.12 · SQLite 3.35+ for RETURNING
1. From a fresh checkout run `python3.12 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`.
2. Run `.venv/bin/python -m pytest -q` and `.venv/bin/python -m scripts.seed`. Save the demo API keys printed once.
3. Start with `.venv/bin/python -m uvicorn app.main:app` and enter an admin key in [Swagger Authorize](http://127.0.0.1:8000/docs).
4. POST `samples/transactions.xlsx` and source `bank` to `/api/v1/imports`, then GET `/api/v1/clients/CLIENT-001/balance?as_of=2026-01-31` for USD 1190.00.
