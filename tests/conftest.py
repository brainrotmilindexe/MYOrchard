"""Shared test configuration.

The storage directory is redirected to a temporary location *before* the
application is imported, so tests never touch real workspace data.
"""

from __future__ import annotations

import os
import tempfile
import uuid

import pytest

os.environ["MYORCHARD_STORAGE_DIR"] = tempfile.mkdtemp(prefix="myorchard-tests-")
os.environ["MYORCHARD_MAX_ROWS"] = "20000"

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def headers() -> dict[str, str]:
    return {"X-Workspace-Key": f"pytest-{uuid.uuid4().hex}"}


@pytest.fixture(scope="session")
def demo(client: TestClient):
    key = {"X-Workspace-Key": "pytest-shared-demo-workspace-01"}
    response = client.post("/api/datasets/demo", headers=key)
    assert response.status_code == 200, response.text
    return {"headers": key, "dataset": response.json()}
