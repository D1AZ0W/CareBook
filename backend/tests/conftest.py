import shutil
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import REPO_ROOT, Settings, get_settings
from app.db import connect, get_db, init_schema
from app.ingest.seed import ingest_documents, seed_lane2_demo
from app.main import app


@pytest.fixture(scope="session")
def template_db_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Run live PyMuPDF ingestion once per session and clone per test for isolation."""
    db_path = tmp_path_factory.mktemp("carebook_template") / "template_maya.db"
    settings = Settings(
        REFERENCE_DATE=date(2026, 12, 28),
        FOLLOWUP_DATE=date(2027, 2, 9),
        CAREBOOK_DB_PATH=db_path,
        CAREBOOK_DOCUMENTS_DIR=REPO_ROOT / "mayas-documents",
    )
    conn = connect(db_path)
    try:
        init_schema(conn)
        ingest_documents(conn, settings, force=True)
        seed_lane2_demo(conn, settings, force_reset=True)
        conn.execute("PRAGMA wal_checkpoint(FULL);")
    finally:
        conn.close()
    return db_path


@pytest.fixture
def test_settings(tmp_path: Path, template_db_path: Path) -> Settings:
    db_path = tmp_path / "test_maya.db"
    shutil.copy2(template_db_path, db_path)
    return Settings(
        REFERENCE_DATE=date(2026, 12, 28),
        FOLLOWUP_DATE=date(2027, 2, 9),
        CAREBOOK_DB_PATH=db_path,
        CAREBOOK_DOCUMENTS_DIR=REPO_ROOT / "mayas-documents",
    )


@pytest.fixture
def seeded_conn(test_settings: Settings) -> Iterator:
    conn = connect(test_settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def client(test_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Lifespan calls get_settings directly, outside FastAPI's dependency overrides.
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    def override_settings() -> Settings:
        return test_settings

    def override_db() -> Iterator:
        conn = connect(test_settings.db_path)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_settings] = override_settings
    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app, base_url="http://127.0.0.1:8000") as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
