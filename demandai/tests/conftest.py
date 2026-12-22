import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="demandai_test_")
os.environ.update({
    "DATA_DIR": _tmp,
    "DATABASE_URL": os.getenv("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db"),
    "DATASET": "demo",  # тесты не зависят от сети
    "SEED_DEMO": "true",
    "TRAIN_ON_SEED": "true",
    "SEED_ALGORITHMS": "lightgbm",
    "ENABLE_SCHEDULER": "false",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _token(client, username, password):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def manager(client):
    return _token(client, "manager", "manager123")


@pytest.fixture(scope="session")
def analyst(client):
    return _token(client, "analyst", "analyst123")


@pytest.fixture(scope="session")
def director(client):
    return _token(client, "director", "director123")


@pytest.fixture(scope="session")
def admin(client):
    return _token(client, "admin", "admin123")
