def start(db, firm, actor, source, filename):
    return db.execute(
        """INSERT INTO import_batches(firm_id,uploaded_by,source,filename)
     VALUES(?,?,?,?)""",
        (firm, actor, source, filename),
    ).lastrowid


def add_row(db, firm, batch, number, external):
    return db.execute(
        """INSERT INTO import_rows(firm_id,batch_id,row_number,external_id,status)
      VALUES(?,?,?,?,'ACCEPTED')""",
        (firm, batch, number, external),
    ).lastrowid


def mark_duplicate(db, firm, rid):
    db.execute(
        "UPDATE import_rows SET status='DUPLICATE' WHERE firm_id=? AND id=?",
        (firm, rid),
    )


def reject(db, firm, rid, code, message):
    db.execute(
        """UPDATE import_rows SET status='REJECTED',error_code=?,error_message=?
       WHERE firm_id=? AND id=?""",
        (code, message, firm, rid),
    )


def finish(db, firm, batch, summary):
    db.execute(
        """UPDATE import_batches SET total_rows=:total,accepted_rows=:accepted,
    rejected_rows=:rejected,duplicate_rows=:duplicates WHERE firm_id=:firm AND id=:batch""",
        dict(summary, firm=firm, batch=batch),
    )


def find(db, firm, batch_id):
    # Scope by firm even when the caller knows the exact batch ID.
    return db.execute(
        "SELECT * FROM import_batches WHERE firm_id=? AND id=?",
        (firm, batch_id),
    ).fetchone()


def outcomes(db, firm, batch_id, limit, offset):
    # Use worksheet order for stable paging and keep the firm filter on the row query.
    return [
        dict(r)
        for r in db.execute(
            """SELECT row_number,external_id,status,error_code,error_message
     FROM import_rows WHERE firm_id=? AND batch_id=? ORDER BY row_number LIMIT ? OFFSET ?""",
            (firm, batch_id, limit, offset),
        )
    ]
