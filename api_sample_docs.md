# Tenant Ledger API examples

These requests cover all 14 endpoints. The walkthrough uses a separate SQLite database so you can try imports, retries and a reversal without changing your existing ledger.

## Start the demo

From the project root on macOS or Linux, use Python 3.12 with SQLite 3.35 or later. For a fresh checkout, install dependencies first. Skip this block if the virtual environment is ready.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Run these commands in the same terminal. Save the Northbridge Advisory admin key privately when the seed script prints it. Only new keys are displayed.

```bash
.venv/bin/python -m pytest -q
export LEDGER_DB="$(mktemp)"
.venv/bin/python -m scripts.seed
.venv/bin/python -m uvicorn app.main:app
```

Leave the server running. To try requests in [Swagger UI](http://127.0.0.1:8000/docs), click **Authorize** and paste the key without the Bearer prefix.

## Set up curl

Open a second terminal in the project root. In Bash or Zsh, run these commands and paste the admin key at the prompt.

```bash
BASE=http://127.0.0.1:8000
API="$BASE/api/v1"
printf 'Demo admin key: '
read -rs KEY
printf '\n'
ledger_request() { curl -sS -H "Authorization: Bearer $KEY" "$@"; }
```

The key selects the firm. Never supply a firm ID in a request or workbook.
Admins can run every example. Advisors can do everything below except reverse entries and read audit logs.
Support can check identity and look up client references. Health is public.
GET requests use path and query parameters and have no request body.

### 1. Check health and identity

```bash
curl -sS "$BASE/health"
ledger_request "$API/me"
```

Expect `{"status":"ok"}` and then your user, firm ID and role. Confirm the identity before writing data.

### 2. Register and look up a client

Use an opaque reference unique within the firm. The demo already includes `CLIENT-001` and `CLIENT-002`.

```bash
ledger_request -H 'Content-Type: application/json' -d '{"client_ref":"CLIENT-003"}' "$API/clients"
ledger_request "$API/clients/CLIENT-003"
```

### 3. Record and retrieve a movement

The `-d` option selects POST. The Content-Type header identifies the JSON body. Use a positive amount and a date on or before today in UTC.
Choose `DEPOSIT`, `WITHDRAWAL`, `FEE`, `TRANSFER_IN` or `TRANSFER_OUT`. Each transfer records one client movement. Supported currencies are USD, EUR, GBP, IDR and JPY.

```bash
ledger_request -H 'Content-Type: application/json' -d '{
  "source": "manual",
  "external_id": "DEMO-001",
  "client_ref": "CLIENT-003",
  "transaction_type": "DEPOSIT",
  "amount": "125.50",
  "currency": "USD",
  "effective_date": "2026-01-15"
}' "$API/transactions"
```

Set `TX_ID` to the returned `id`. The first transaction in a fresh demo has ID 1.

```bash
TX_ID=1
ledger_request "$API/transactions/$TX_ID"
```

An identical retry returns the original ID with `DUPLICATE`. Changing the amount under the same firm, source and external ID returns HTTP 409.

### 4. Upload Excel and inspect the batch

The `-F` fields send a multipart POST. Use the [sample workbook](samples/transactions.xlsx) or replace the path after `@` with your local file.
The `Transactions` sheet needs `external_id`, `client_ref`, `transaction_type`, `amount`, `currency` and `effective_date`. Keep the source stable across retries.

```bash
ledger_request -F 'source=bank' -F 'file=@samples/transactions.xlsx' "$API/imports"
```

Set `BATCH_ID` to the returned `batch_id`. The first sample upload accepts five rows, rejects two and skips one duplicate.

```bash
BATCH_ID=1
ledger_request "$API/imports/$BATCH_ID"
ledger_request "$API/imports/$BATCH_ID/rows?limit=50&offset=0"
```

Repeating the same upload yields zero accepted rows, two rejections and six duplicates. Use the new batch ID to inspect the retry.

### 5. Check balances, monthly totals and transaction history

Use the seeded client from the workbook. The January closing balance should be USD 1,190.00.
Choose either an inclusive cutoff date or the previous calendar quarter-end. Omit both for today's balance.

```bash
ledger_request "$API/clients/CLIENT-001/balance?as_of=2026-01-31"
ledger_request "$API/clients/CLIENT-001/balance?period=last_quarter"
ledger_request "$API/clients/CLIENT-001/summary?month=2026-01"
ledger_request "$API/clients/CLIENT-001/transactions?limit=20&offset=0"
```

### 6. Reverse the demo deposit and check the audit log

Admin only. Verify that `TX_ID` points to the `CLIENT-003` deposit before running this POST.
A reversal creates an offsetting entry effective today in UTC. The original remains in history.

```bash
ledger_request -H 'Content-Type: application/json' -d '{"reason":"Incorrect demo deposit amount"}' "$API/transactions/$TX_ID/reverse"
ledger_request "$API/audit-logs?limit=20&offset=0"
```

Look for `TRANSACTION_REVERSED` to see the actor, UTC timestamp, original transaction ID, reversal ID and reason.
