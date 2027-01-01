import json


def append(db, user, action, entity, identifier, details):
    # Use the caller's transaction so a financial change and its audit event commit
    # together. Actor and firm come from the authenticated context.
    db.execute(
        """INSERT INTO audit_logs(firm_id,user_id,action,entity_type,entity_id,details)
        VALUES(?,?,?,?,?,?)""",
        (user["firm_id"], user["id"], action, entity, identifier, json.dumps(details)),
    )


def history(db, firm, limit, offset):
    # Join the actor within the same firm. Sort by event time and ID so simultaneous
    # events have a stable order.
    rows = db.execute(
        """SELECT a.id,u.username,a.user_id,a.action,a.entity_type,a.entity_id,a.details,a.created_at
      FROM audit_logs a JOIN users u ON u.firm_id=a.firm_id AND u.id=a.user_id
      WHERE a.firm_id=? ORDER BY a.created_at DESC,a.id DESC LIMIT ? OFFSET ?""",
        (firm, limit, offset),
    )
    # Decode stored JSON so clients can inspect details without another parsing step.
    return [dict(dict(row), details=json.loads(row["details"])) for row in rows]
