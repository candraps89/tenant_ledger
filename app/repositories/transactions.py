# Share the same public fields and firm-scoped client join for detail and history.
SELECT_TX = """SELECT t.id,c.client_ref,t.external_id,t.source,t.transaction_type,t.amount_minor,
t.currency,t.effective_date,t.created_by,t.created_at,t.reversal_of_id,t.reversal_reason
FROM transactions t JOIN clients c ON c.firm_id=t.firm_id AND c.id=t.client_id WHERE t.firm_id=?"""


def find(db, firm, tx_id):
    # Combine the requested ID with the caller's firm so foreign IDs also return 404.
    return db.execute(SELECT_TX + " AND t.id=?", (firm, tx_id)).fetchone()


def find_external(db, firm, source, external_id):
    # External IDs are unique within a firm's source. A second source may reuse the ID.
    return db.execute(
        """SELECT id,client_id,transaction_type,amount_minor,currency,effective_date
        FROM transactions WHERE firm_id=? AND source=? AND external_id=?""",
        (firm, source, external_id),
    ).fetchone()


def insert(db, firm, actor, client, source, data, import_row) -> int | None:
    # Each transaction affects exactly one client, including transfers. The optional
    # import row links a movement back to its worksheet position.
    cur = db.execute(
        """INSERT INTO transactions(firm_id,client_id,source,external_id,transaction_type,
        amount_minor,currency,effective_date,created_by,import_row_id)
        VALUES(:firm,:client,:source,:external_id,:transaction_type,:amount_minor,
               :currency,:effective_date,:actor,:row)
        ON CONFLICT(firm_id, source, external_id) DO NOTHING
        RETURNING id""",
        dict(
            data,
            firm=firm,
            client=client,
            source=source,
            actor=actor,
            row=import_row,
        ),
    )
    # A skipped insert returns no row. lastrowid could refer to an earlier insert.
    inserted = cur.fetchone()
    return inserted["id"] if inserted is not None else None


def has_reversal(db, firm, tx_id):
    return (
        db.execute(
            "SELECT 1 FROM transactions WHERE firm_id=? AND reversal_of_id=?",
            (firm, tx_id),
        ).fetchone()
        is not None
    )


def insert_reversal(db, firm, actor, tx_id, external_id, day, reason):
    cur = db.execute(
        """INSERT INTO transactions(firm_id,client_id,source,external_id,transaction_type,
        amount_minor,currency,effective_date,created_by,reversal_of_id,reversal_reason)
        SELECT firm_id,client_id,'@reversal',?,transaction_type,amount_minor,currency,?,?,id,?
        FROM transactions WHERE firm_id=? AND id=?""",
        (external_id, day, actor, reason, firm, tx_id),
    )
    return cur.lastrowid


def history(db, firm, client, limit, offset):
    return db.execute(
        SELECT_TX
        + " AND t.client_id=? ORDER BY t.effective_date DESC,t.id DESC LIMIT ? OFFSET ?",
        (firm, client, limit, offset),
    ).fetchall()
