from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile

from ..auth import writer
from ..database import database
from ..import_service import import_rows
from ..repositories import imports
from ..schemas import SOURCE, RecordID
from ..workbook import parse

router = APIRouter()


@router.post("/imports")
def upload(
    file: UploadFile,
    source: str = Form(pattern=SOURCE),
    user=Depends(writer),
    db=Depends(database),
):
    # Parse before taking SQLite's writer lock so a slow workbook does not block writes.
    rows = parse(file)
    return import_rows(db, user, source, file.filename, rows)


def require_batch(db, firm, batch_id):
    row = imports.find(db, firm, batch_id)
    if row is None:
        raise HTTPException(404, "Import not found")
    return dict(row)


@router.get("/imports/{batch_id}")
def batch_detail(batch_id: RecordID, user=Depends(writer), db=Depends(database)):
    return require_batch(db, user["firm_id"], batch_id)


@router.get("/imports/{batch_id}/rows")
def outcomes(
    batch_id: RecordID,
    # ge = greater than or equal to, le = less than or equal to
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=2**63 - 1),
    user=Depends(writer),
    db=Depends(database),
):
    # Validate ownership before pagination so an inaccessible batch returns 404 and an
    # exhausted page returns an empty list.
    require_batch(db, user["firm_id"], batch_id)
    return imports.outcomes(db, user["firm_id"], batch_id, limit, offset)
