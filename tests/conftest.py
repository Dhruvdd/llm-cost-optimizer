"""Shared test setup: isolate the DB and make the SDK + backend importable."""

import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "sdk"))

# Point the backend at a throwaway SQLite file BEFORE the app imports its DB.
# load_dotenv(override=False) in the app won't clobber this.
_TMP_DB = os.path.join(tempfile.gettempdir(), "lco_test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"


@pytest.fixture(scope="session", autouse=True)
def _clean_db_file():
    for path in (_TMP_DB,):
        if os.path.exists(path):
            os.remove(path)
    yield
    if os.path.exists(_TMP_DB):
        os.remove(_TMP_DB)


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient
    from api.app.main import app

    # Using the context manager triggers startup (table creation).
    with TestClient(app) as c:
        yield c
