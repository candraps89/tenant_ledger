import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest

from app.database import connect
from scripts.generate_sample import sample

# Read the actual sample distributed with the service to catch template drift.
SAMPLE = Path("samples/transactions.xlsx").read_bytes()
BASE = "clients/CLIENT-001/"


def upload(api, blob=SAMPLE):
    # Use multipart form data to exercise the same upload path as Swagger.
    return api.post(
        "imports", data={"source": "bank"}, files={"file": ("test.xlsx", blob)}
    )


def test_sample(api):
    # The sample combines valid movements, two invalid rows and one retry.
    response = upload(api)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["summary"] == {
        "total": 8,
        "accepted": 5,
        "rejected": 2,
        "duplicates": 1,
    }
    assert [e["code"] for e in data["errors"]] == ["INVALID_AMOUNT", "INVALID_CURRENCY"]
    # Verify the persisted batch and worksheet outcomes match the upload response.
    path = "imports/" + str(data["batch_id"])
    assert api.get(path).json()["accepted_rows"] == 5
    assert api.get(path + "/rows?limit=1&offset=7").json()[0]["status"] == "DUPLICATE"
    # Only the five accepted rows affect the ledger. Transfers create no matching entry
    # for a second client.
    assert len(api.get(BASE + "transactions").json()) == 5
    assert api.get("clients/CLIENT-002/transactions").json() == []
    assert api.get(BASE + "balance").json()["balances"] == [
        {"currency": "USD", "balance": "1190.00"}
    ]
    assert api.get(BASE + "summary?month=2026-01").json()["summaries"] == [
        {
            "currency": "USD",
            "inflows": "1500.00",
            "outflows": "300.00",
            "fees": "10.00",
            "net_change": "1190.00",
        }
    ]
    # The second firm cannot inspect the first batch, but can import the same source
    # IDs.
    api.headers.update(api.auth_headers["Evergreen.admin"])
    assert api.get(path).status_code == 404
    assert api.get(path + "/rows").status_code == 404
    assert upload(api).json()["summary"]["accepted"] == 5


def test_simultaneous_uploads(api):
    # Race two uploads. Either can win, but only one may post the five movements.
    with ThreadPoolExecutor(max_workers=2) as pool:
        summaries = list(pool.map(lambda _: upload(api).json()["summary"], range(2)))
    assert sorted(r["accepted"] for r in summaries) == [0, 5]
    assert sorted(r["duplicates"] for r in summaries) == [1, 6]
    assert len(api.get(BASE + "transactions").json()) == 5


def encode(book):
    # Serialize the edited workbook in memory without overwriting the sample.
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()


def test_bad_cells_conflict_and_date(api):
    book = sample()
    sheet = book.active
    # Mix a native Excel date with invalid cells and a changed amount for a repeated ID.
    sheet["F2"] = date(2026, 1, 1)
    sheet["D3"] = "=1+2"
    sheet["A4"] = None
    sheet["B5"] = "NO-CLIENT"
    sheet["D9"] = 75
    data = upload(api, encode(book)).json()
    assert [e["code"] for e in data["errors"]] == [
        "INVALID_CELL",
        "MISSING_FIELD",
        "CLIENT_NOT_FOUND",
        "INVALID_AMOUNT",
        "INVALID_CURRENCY",
        "DUPLICATE_CONFLICT",
    ]
    assert data["summary"]["accepted"] == 2


def test_workbook_errors(api):
    # File format, schema and size errors apply to the entire workbook.
    assert upload(api, b"garbage").status_code == 422
    book = sample()
    book.active["A1"] = "firm_id"
    assert upload(api, encode(book)).status_code == 422
    assert upload(api, b"x" * (5 * 1024 * 1024 + 1)).status_code == 413
    # A sparse worksheet must still respect the physical row limit.
    book = sample()
    book.active["A5003"] = "extra"
    assert upload(api, encode(book)).status_code == 413


def test_audit_failure_rolls_back_entire_upload(api):
    # Force failure at the final audit event, after individual rows have been processed.
    with closing(connect()) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON audit_logs WHEN NEW.action='IMPORT_COMPLETED'
            BEGIN SELECT RAISE(ABORT,'audit unavailable'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit unavailable"):
            upload(api)
        # No batch, movement or transaction audit event may survive the failed commit.
        for table in ("transactions", "import_batches", "import_rows"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
        assert (
            db.execute(
                "SELECT COUNT(*) FROM audit_logs WHERE action='TRANSACTION_CREATED'"
            ).fetchone()[0]
            == 0
        )
