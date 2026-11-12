import sys

sys.dont_write_bytecode = True  # no __pycache__ outside backend/ (assets.* is imported)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.config import Settings  # noqa: E402
from backend.loaders import ReaderContext, build_store, load_optional  # noqa: E402
from backend.main import create_app  # noqa: E402
from backend.tests.fake_data import (default_rows, fake_metadata, fake_quality, fake_traffic,  # noqa: E402
                                     write_fake_root)


@pytest.fixture
def traffic_frame():
    return fake_traffic(default_rows())


@pytest.fixture
def missing_root(tmp_path):
    """A repository root without any artifact (tmp_path is outside the repository)."""
    return tmp_path / "no_artifacts"


@pytest.fixture
def fake_store(traffic_frame, missing_root):
    """Store built from fake data; optional artifacts are absent, as in a fresh clone without outputs."""
    store = build_store(traffic_frame, fake_quality(), fake_metadata(), data_fingerprint="fake00000000")
    store.artifacts, store.missing_artifacts, store.capabilities = load_optional(
        Settings(root=missing_root), ReaderContext(data_fingerprint="fake00000000"))
    return store


@pytest.fixture
def client(fake_store, missing_root):
    app = create_app(Settings(root=missing_root, cors_origins=("http://localhost:8501",)), load_data=False)
    app.state.store = fake_store
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def fake_root(tmp_path):
    """A repository root (in tmp_path, outside the repository) holding the three fake Team 1 files."""
    root = tmp_path / "fake_repo"
    write_fake_root(root)
    return root
