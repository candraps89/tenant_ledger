import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from unittest.mock import patch

import pytest

from app import ledger
from app.database import connect
from app.handlers import reports
from app.repositories import transactions

BASE = "clients/CLIENT-001/"


def test_only_conflicts_fetch_the_existing_transaction(api, movement):
    with patch.object(
        transactions, "find_external", wraps=transactions.find_external
    ) as lookup:
        first = api.post("transactions", json=movement)
        assert first.status_code == 201
        lookup.assert_not_called()

        retry = api.post("transactions", json=movement)
        assert retry.json() == {"id": first.json()["id"], "status": "DUPLICATE"}
        lookup.assert_called_once()

        changed = api.post("transactions", json=dict(movement, amount="9"))
        assert changed.status_code == 409
        assert lookup.call_count == 2


def test_retries(api, movement):
    # Submit the same movement concurrently and verify that every response identifies
    # one stored entry.
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(
            pool.map(lambda _: api.post("transactions", json=movement), range(4))
        )
    assert sorted(r.status_code for r in responses) == [200, 200, 200, 201]
    assert len({r.json()["id"] for r in responses}) == 1
    # Changing the amount conflicts within the original source. A distinct source owns
    # its own IDs.
    assert api.post("transactions", json=dict(movement, amount="9")).status_code == 409
    assert (
        api.post("transactions", json=dict(movement, source="other")).status_code == 201
    )


# Cover invalid financial input, reserved sources and attempts to supply a firm.
@pytest.mark.parametrize(
    "field,value",
    [
        ("amount", "0"),
        ("amount", "-1"),
        ("amount", "0.001"),
        ("amount", "NaN"),
        ("amount", "92233720368547758.08"),
        ("amount", True),
        ("currency", "ABC"),
        ("effective_date", "9999-12-31"),
        ("effective_date", "2025-02-29"),
        ("external_id", " "),
        ("transaction_type", "TRANSFER"),
        ("client_ref", "UNKNOWN"),
        ("firm_id", 2),
        ("source", "@reversal"),
    ],
)
def test_invalid(api, movement, field, value):
    # Reject the input before it leaves any financial history.
    movement[field] = value
    assert api.post("transactions", json=movement).status_code == 422
    assert api.get(BASE + "transactions").json() == []


def test_quarter_and_currency(api, movement, monkeypatch):
    # Freeze January to exercise the quarter boundary across a calendar year.
    monkeypatch.setattr(reports, "today", lambda: date(2026, 1, 3))
    # Combine exact decimal additions, a separate currency and an entry after the
    # cutoff.
    for key, amount, currency, day in [
        ("a", "0.10", "USD", "2025-12-31"),
        ("b", "0.20", "USD", "2025-06-30"),
        ("c", 5, "JPY", "2025-01-01"),
        ("d", 1, "USD", "2026-01-01"),
    ]:
        assert (
            api.post(
                "transactions",
                json=dict(
                    movement,
                    amount=amount,
                    currency=currency,
                    effective_date=day,
                    external_id=key,
                ),
            ).status_code
            == 201
        )
    result = api.get(BASE + "balance?period=last_quarter").json()
    assert result["as_of"] == "2025-12-31"
    assert result["balances"] == [
        {"currency": "JPY", "balance": "5"},
        {"currency": "USD", "balance": "0.30"},
    ]
    # The named period and its explicit end date must agree when requested separately.
    assert api.get(BASE + "balance?as_of=2025-12-31").json() == result
    assert (
        api.get(BASE + "balance?as_of=2025-12-31&period=last_quarter").status_code
        == 422
    )


def test_reverse_and_audit(api, movement, monkeypatch):
    # Post the correction in February to verify that January retains the original
    # amount.
    monkeypatch.setattr(ledger, "today", lambda: date(2025, 2, 1))
    tx = api.post("transactions", json=movement).json()["id"]
    path = f"transactions/{tx}/reverse"
    reason = {"reason": "Wrong amount"}
    # An advisor can post the original, but only an admin can correct it.
    assert api.post(path, json=reason).status_code == 403
    api.headers.update(api.auth_headers["Northbridge.admin"])
    rev = api.post(path, json=reason)
    assert rev.status_code == 201
    # Prevent both repeated reversals and reversing a reversal.
    assert api.post(path, json=reason).status_code == 409
    assert (
        api.post(f"transactions/{rev.json()['id']}/reverse", json=reason).status_code
        == 409
    )
    # Check the balance on either side of the reversal and its February category.
    assert (
        api.get(BASE + "balance?as_of=2025-01-31").json()["balances"][0]["balance"]
        == "12.30"
    )
    assert (
        api.get(BASE + "balance?as_of=2025-02-01").json()["balances"][0]["balance"]
        == "0.00"
    )
    assert (
        api.get(BASE + "summary?month=2025-02").json()["summaries"][0]["inflows"]
        == "-12.30"
    )
    # Verify who created and reversed the entry, when it happened and why.
    reversal, original = api.get("audit-logs?limit=2").json()["data"]
    assert original["username"] == "Northbridge.advisor"
    assert reversal["username"] == "Northbridge.admin"
    assert reversal["action"] == "TRANSACTION_REVERSED"
    assert reversal["details"]["reason"] == "Wrong amount"
    assert reversal["created_at"]
    # Exercise the database triggers directly, independently of the API routes.
    with closing(connect()) as db:
        for table in ("transactions", "audit_logs"):
            for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET id=id"):
                with pytest.raises(sqlite3.IntegrityError, match="immutable"):
                    db.execute(sql)


def test_isolation(api, movement):
    # Set up a private reference and a movement under a reference shared by both firms.
    assert api.post("clients", json={"client_ref": "PRIVATE"}).status_code == 201
    tx = api.post("transactions", json=movement).json()["id"]
    # Switch firms and check reads, reversals, reports and audit history for leaks.
    api.headers.update(api.auth_headers["Evergreen.admin"])
    assert api.get(f"transactions/{tx}").status_code == 404
    assert (
        api.post(f"transactions/{tx}/reverse", json={"reason": "oops"}).status_code
        == 404
    )
    assert api.get("clients/PRIVATE").status_code == 404
    assert api.get(BASE + "balance").json()["balances"] == []
    assert api.get(BASE + "transactions").json() == []
    assert api.get(BASE + "summary?month=2025-01").json()["summaries"] == []
    assert all(
        r["username"].startswith("Evergreen.")
        for r in api.get("audit-logs").json()["data"]
    )
    assert api.post("transactions", json=movement).status_code == 201
    # Bypass the API to confirm SQLite also rejects a cross-firm client link.
    with (
        closing(connect()) as db,
        pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"),
    ):
        db.execute("""INSERT INTO transactions(firm_id,client_id,created_by,source,external_id,transaction_type,amount_minor,currency,effective_date)
        SELECT firm_id,(SELECT id FROM clients WHERE client_ref='PRIVATE'),created_by,source,'bad',transaction_type,amount_minor,currency,effective_date
        FROM transactions WHERE firm_id=2""")


def test_roles(api, movement):
    # Compare advisor, support and unauthenticated access on the same database.
    assert api.get("audit-logs").status_code == 403
    api.headers.update(api.auth_headers["Northbridge.support"])
    assert api.get(BASE.rstrip("/")).json() == {
        "client_ref": "CLIENT-001",
        "exists": True,
    }
    assert api.get(BASE + "balance").status_code == 403
    assert api.post("transactions", json=movement).status_code == 403
    api.headers.clear()
    assert api.get("me").status_code == 401


def test_large_totals_and_out_of_range_ids(api, movement):
    # Two maximum-sized entries overflow a native SQLite integer when summed.
    for i in range(2):
        response = api.post(
            "transactions",
            json=dict(movement, external_id=str(i), amount="92233720368547758.07"),
        )
        assert response.status_code == 201
    assert (
        api.get(BASE + "balance").json()["balances"][0]["balance"]
        == "184467440737095516.14"
    )
    # Reject oversized path IDs during validation before binding them to SQL.
    assert api.get("transactions/9223372036854775808").status_code == 422
    assert api.get("imports/9223372036854775808").status_code == 422
