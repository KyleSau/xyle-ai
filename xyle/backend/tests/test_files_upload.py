from __future__ import annotations

from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_upload_txt_file(client):
    res = client.post(
        "/api/files/upload",
        files={"file": ("notes.txt", BytesIO(b"Quarterly report draft"), "text/plain")},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["file_id"]
    assert data["filename"] == "notes.txt"
    assert data["kind"] == "document"
    assert data["status"] == "indexed"
