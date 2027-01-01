"""Apply a parsed workbook to the ledger in one atomic batch."""

from .database import row_savepoint, write
from .ledger import Invalid, record
from .repositories import audit, imports


def process_row(db, user, source, batch, row):
    number, values, bad = row
    firm = user["firm_id"]
    # Avoid echoing unsafe cells in the error report.
    external = str(values["external_id"] or "")[:128] if not bad else None
    # Create the outcome before the savepoint so it survives a row rollback.
    # Successful rows keep the initial ACCEPTED status.
    rid = imports.add_row(db, firm, batch, number, external)
    # Isolate this movement from earlier successes in the same batch.
    try:
        with row_savepoint(db):
            if bad:
                raise Invalid("INVALID_CELL")
            # Share validation and duplicate handling with single-transaction
            # requests.
            result = record(db, user, source, values, rid)

        # An identical retry gets its own outcome and leaves the balance
        # unchanged.
        if result["status"] == "DUPLICATE":
            imports.mark_duplicate(db, firm, rid)
            return "DUPLICATE", {"row": number, "external_id": external}
    except Invalid as exc:
        # Roll back only expected row errors. Unexpected exceptions escape and
        # cancel the whole batch.
        imports.reject(db, firm, rid, exc.code, str(exc))
        return "REJECTED", {
            "row": number,
            "external_id": external,
            "code": exc.code,
            "message": str(exc),
        }
    return "ACCEPTED", None


def import_rows(db, user, source, filename, rows):
    # The key selects the firm. The filename is display metadata only.
    firm = user["firm_id"]
    filename = filename.split("/")[-1][:255]
    errors = []
    duplicates = []
    # Commit the batch, movements, row outcomes and audit events together.
    with write(db):
        batch = imports.start(db, firm, user["id"], source, filename)
        for row in rows:
            status, detail = process_row(db, user, source, batch, row)
            if status == "REJECTED":
                errors.append(detail)
            elif status == "DUPLICATE":
                duplicates.append(detail)
        # Count every nonempty input row once across the three possible outcomes.
        summary = {
            "total": len(rows),
            "accepted": len(rows) - len(errors) - len(duplicates),
            "rejected": len(errors),
            "duplicates": len(duplicates),
        }

        imports.finish(db, firm, batch, summary)
        # Audit the final counts alongside the uploader, source and batch ID.
        audit.append(
            db,
            user,
            "IMPORT_COMPLETED",
            "IMPORT",
            batch,
            dict(summary, source=source, filename=filename),
        )
    return {
        "batch_id": batch,
        "filename": filename,
        "source": source,
        "summary": summary,
        "errors": errors,
        "duplicates": duplicates,
    }
