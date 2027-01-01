def active_user(db, key_hash):
    return db.execute(
        """SELECT id,firm_id,username,role FROM users
       WHERE api_key_hash=? AND is_active=1""",
        (key_hash,),
    ).fetchone()


def find_client(db, firm, ref):
    # An opaque reference identifies a client only within the authenticated firm.
    found = db.execute(
        "SELECT id FROM clients WHERE firm_id=? AND client_ref=?",
        (firm, ref),
    ).fetchone()
    return found[0] if found else None


def add_client(db, firm, ref):
    # The authenticated firm owns the reference. Other firms may reuse it.
    cur = db.execute(
        "INSERT INTO clients(firm_id,client_ref) VALUES(?,?) ON CONFLICT DO NOTHING",
        (firm, ref),
    )
    # SQLite skips a conflicting insert, so a zero row count identifies a duplicate.
    return cur.lastrowid if cur.rowcount else None


def ensure_firm(db, name):
    # Reuse existing firms on subsequent runs and look up their actual database
    # IDs.
    db.execute("INSERT OR IGNORE INTO firms(name) VALUES(?)", (name,))
    return db.execute("SELECT id FROM firms WHERE name=?", (name,)).fetchone()[0]


def add_user(db, firm, username, role, key_hash):
    cur = db.execute(
        "INSERT OR IGNORE INTO users(firm_id,username,role,api_key_hash) VALUES(?,?,?,?)",
        (firm, username, role, key_hash),
    )
    return bool(cur.rowcount)


def admin_id(db, firm):
    return db.execute(
        "SELECT id FROM users WHERE firm_id=? AND role='admin'", (firm,)
    ).fetchone()[0]
