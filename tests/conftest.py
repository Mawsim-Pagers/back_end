import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp()
# Tests wipe the database: never reuse HF_DB_URL. Set HF_TEST_DB_URL to run them on a throwaway Postgres.
os.environ["HF_DB_URL"] = os.getenv("HF_TEST_DB_URL", f"sqlite:///{_tmp}/test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_data():
    seed(train_model=False)


def token(client, user: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"username": user, "password": "harvest123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def manager(client):
    return token(client, "amina")


@pytest.fixture
def director(client):
    return token(client, "tariq")


@pytest.fixture
def reception(client):
    return token(client, "karim")
