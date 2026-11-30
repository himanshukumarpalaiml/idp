import os
import tempfile
from pathlib import Path

_root = Path(tempfile.mkdtemp(prefix="idp-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_root / 'test.db'}"
os.environ["UPLOAD_DIR"] = str(_root / "uploads")
os.environ["JWT_SECRET"] = "test-secret-at-least-thirty-two-bytes"

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
