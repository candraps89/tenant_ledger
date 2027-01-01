"""Provision local demo firms. Existing credentials are never replaced."""

import secrets
from contextlib import closing

from app.auth import digest
from app.database import connect, initialize, write
from app.repositories import accounts, audit


def seed(db):
    keys = {}
    # Provision both demo firms atomically so a failure cannot leave a half-seeded demo.
    with write(db):
        for name in ("Northbridge Advisory", "Evergreen Advisory"):
            firm = accounts.ensure_firm(db, name)
            for role in ("admin", "advisor", "support"):
                # Generate independent random credentials and persist only their
                # digests.
                key = secrets.token_urlsafe(32)

                username = name.split()[0] + "." + role
                # Only disclose keys that were actually inserted. Existing users keep
                # their keys.
                if accounts.add_user(db, firm, username, role, digest(key)):
                    keys[name, role] = key
            # Attribute demo client creation to the firm's admin and label it as seed
            # data.
            admin = accounts.admin_id(db, firm)
            # Reuse references across firms deliberately so isolation can be
            # demonstrated.
            for ref in ("CLIENT-001", "CLIENT-002"):
                client = accounts.add_client(db, firm, ref)
                # Repeated setup must not produce duplicate client creation events.
                if client is not None:
                    audit.append(
                        db,
                        {"firm_id": firm, "id": admin},
                        "CLIENT_CREATED",
                        "CLIENT",
                        client,
                        {"client_ref": ref, "source": "demo seed"},
                    )
    return keys


if __name__ == "__main__":
    # Create the schema first. Save the printed credentials because hashes cannot
    # recover them.
    initialize()
    with closing(connect()) as db:
        for (name, role), key in seed(db).items():
            print(name, role, key)
