from calendar import monthrange
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import admin, writer
from ..database import database
from ..ledger import money, public, today
from ..repositories import accounts, audit, reports, transactions

router = APIRouter()


def client_id(db, user, ref):
    identifier = accounts.find_client(db, user["firm_id"], ref)
    if identifier is None:
        raise HTTPException(404, "Client not found")
    return identifier


@router.get("/clients/{ref}/balance")
def balance(
    ref: str,
    as_of: date | None = None,
    period: Literal["last_quarter"] | None = None,
    user=Depends(writer),
    db=Depends(database),
):
    # Reject competing cutoff rules so the requested period is unambiguous.
    if as_of and period:
        raise HTTPException(422, "Choose as_of or period")
    # Default to the current UTC day when the caller omits a cutoff.
    day = as_of or today()
    if period:
        # Find the first day of this quarter and step back one day. January naturally
        # rolls back to December of the previous year.
        day = day.replace(month=((day.month - 1) // 3) * 3 + 1, day=1) - timedelta(
            days=1
        )
    # Resolve the client within the firm before aggregating any financial history.
    client = client_id(db, user, ref)

    rows = reports.balances(db, user["firm_id"], client, day)
    return {
        "client_ref": ref,
        "as_of": day,
        "balances": [
            {"currency": r["currency"], "balance": money(r["total"], r["currency"])}
            for r in rows
        ],
    }


@router.get("/clients/{ref}/summary")
def summary(
    ref: str,
    month: str = Query(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$"),
    user=Depends(writer),
    db=Depends(database),
):
    # The month pattern checks syntax. Calendar years start at one.
    if month.startswith("0000"):
        raise HTTPException(422, "Invalid year")
    client = client_id(db, user, ref)
    # Use the actual last day, including leap days, for the inclusive date range.
    end = monthrange(*map(int, month.split("-")))[1]

    rows = reports.summary(db, user["firm_id"], client, month + "-01", f"{month}-{end}")
    results = []
    # Format each group using its own currency precision before returning it.
    for row in rows:
        currency = row["currency"]
        results.append(
            dict(
                currency=currency,
                **{
                    key: money(row[key], currency)
                    for key in ("inflows", "outflows", "fees", "net_change")
                },
            )
        )
    return {"client_ref": ref, "month": month, "summaries": results}


@router.get("/clients/{ref}/transactions")
def history(
    ref: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=2**63 - 1),
    user=Depends(writer),
    db=Depends(database),
):
    # Resolve the reference within this firm, then use the transaction ID to break ties
    # between entries with the same effective date.
    client = client_id(db, user, ref)

    rows = transactions.history(db, user["firm_id"], client, limit, offset)
    return [public(row) for row in rows]


@router.get("/audit-logs")
def logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=2**63 - 1),
    user=Depends(admin),
    db=Depends(database),
):
    return {"data": audit.history(db, user["firm_id"], limit, offset)}
