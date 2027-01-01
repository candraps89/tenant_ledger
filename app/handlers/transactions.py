from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response

from .. import ledger
from ..auth import admin, writer
from ..database import database, write
from ..repositories import audit, transactions
from ..schemas import Movement, Reason, RecordID

router = APIRouter()


@router.post("/transactions", status_code=201)
def create(
    item: Movement, response: Response, user=Depends(writer), db=Depends(database)
):
    # Use the same recording path as imports, with one transaction per JSON request.
    with write(db):
        try:
            result = ledger.record(db, user, item.source, item.model_dump())
        except ledger.Invalid as exc:
            # A reused key with conflicting data is a conflict. Other invalid input
            # fails validation.
            raise HTTPException(
                409 if exc.code == "DUPLICATE_CONFLICT" else 422, exc.code
            )
        # Only newly inserted entries receive HTTP 201.
        if result["status"] == "DUPLICATE":
            response.status_code = 200
        return result


def require_transaction(db, firm, tx_id):
    row = transactions.find(db, firm, tx_id)
    if row is None:
        raise HTTPException(404, "Transaction not found")
    return ledger.public(row)


@router.get("/transactions/{tx_id}")
def detail(tx_id: RecordID, user=Depends(writer), db=Depends(database)):
    # Combine the requested ID with the caller's firm so foreign IDs also return 404.
    return require_transaction(db, user["firm_id"], tx_id)


@router.post("/transactions/{tx_id}/reverse", status_code=201)
def reverse(tx_id: RecordID, body: Reason, user=Depends(admin), db=Depends(database)):
    firm = user["firm_id"]
    # Serialize competing reversals before checking the original transaction.
    with write(db):
        original = require_transaction(db, firm, tx_id)
        # Only an original entry with no existing reversal can be reversed.
        if original["reversal_of_id"] or transactions.has_reversal(db, firm, tx_id):
            raise HTTPException(409, "Cannot reverse a reversal or reversed entry")
        # Copy the original amount, client and category. The view flips the sign on
        # today's UTC date, preserving earlier balances.
        reversal_id = transactions.insert_reversal(
            db,
            firm,
            user["id"],
            tx_id,
            uuid4().hex,
            ledger.today().isoformat(),
            body.reason,
        )
        # Attach the reason and new entry ID to the original transaction's audit
        # history.
        audit.append(
            db,
            user,
            "TRANSACTION_REVERSED",
            "TRANSACTION",
            tx_id,
            {"reason": body.reason, "reversal_id": reversal_id},
        )
        # Return the new reversal so the caller can trace both sides of the correction.
        return require_transaction(db, firm, reversal_id)
