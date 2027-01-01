from fastapi import APIRouter, Depends, HTTPException

from ..auth import current_user, writer
from ..database import database, write
from ..repositories import accounts, audit
from ..schemas import Client

router = APIRouter()


@router.post("/clients", status_code=201)
def register(client: Client, user=Depends(writer), db=Depends(database)):
    # Register the client and audit the action in a single transaction.
    with write(db):
        identifier = accounts.add_client(db, user["firm_id"], client.client_ref)
        if identifier is None:
            raise HTTPException(409, "Client already exists")
        audit.append(
            db, user, "CLIENT_CREATED", "CLIENT", identifier, client.model_dump()
        )
    return client


@router.get("/clients/{ref}")
def lookup(ref: str, user=Depends(current_user), db=Depends(database)):
    # Support may confirm a reference within its firm. A missing or foreign reference
    # gets the same 404.
    if accounts.find_client(db, user["firm_id"], ref) is None:
        raise HTTPException(404, "Client not found")
    # Return only the reference and existence flag to keep financial data private.
    return {"client_ref": ref, "exists": True}
