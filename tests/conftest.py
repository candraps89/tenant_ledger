from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.database import connect
from app.main import app
from scripts.seed import seed


@pytest.fixture
def api(tmp_path, monkeypatch):
    # Give each test its own file so concurrent requests share state without touching
    # the demo database.
    monkeypatch.setenv("LEDGER_DB", str(tmp_path / "test.sqlite"))
    # Entering the client context runs startup before seeding the two firms.
    with TestClient(app, base_url="http://testserver/api/v1/") as client:
        with closing(connect()) as db:
            keys = seed(db)
        # Keep credentials in memory so tests can switch identities without changing the
        # database.
        client.auth_headers = {
            name.split()[0] + "." + role: {"Authorization": "Bearer " + key}
            for (name, role), key in keys.items()
        }
        # Use an advisor by default to catch accidental reliance on administrator
        # privileges.
        client.headers.update(client.auth_headers["Northbridge.advisor"])
        yield client


@pytest.fixture
def movement():
    # Start with a valid movement and vary only the field under test.
    return {
        "source": "bank",
        "client_ref": "CLIENT-001",
        "external_id": "m1",
        "amount": "12.30",
        "currency": "USD",
        "effective_date": "2025-01-01",
        "transaction_type": "DEPOSIT",
    }
