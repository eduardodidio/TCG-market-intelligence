"""Tests for the db_sync API router (BH-010)."""

from __future__ import annotations

import io
import sqlite3
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.deps import require_auth_or_api_key
from src.api.routers.db_sync import bump_db_version, get_db_version, router
from src.domain.models import User


def _make_user(user_id: int = 1) -> User:
    return User(
        id=user_id,
        email="test@example.com",
        display_name="Test User",
        auth_provider="email",
        is_active=True,
        is_admin=True,
    )


@pytest.fixture()
def user():
    return _make_user()


@pytest.fixture()
def sqlite_db(tmp_path):
    """Create a real SQLite database file and return its path."""
    db_path = tmp_path / "test_sync.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE cards (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO cards (name) VALUES ('Lightning Bolt')")
    conn.commit()
    conn.close()
    return db_path


@pytest.fixture()
def sqlite_db_url(sqlite_db):
    return f"sqlite:///{sqlite_db}"


@pytest.fixture()
def test_app(user, sqlite_db_url):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[require_auth_or_api_key] = lambda: str(user.id)
    return app


@pytest.fixture()
def client(test_app, sqlite_db_url):
    with patch("src.api.routers.db_sync.get_db_url", return_value=sqlite_db_url):
        yield TestClient(test_app)


def _make_sqlite_bytes(tmp_path, name="upload.db"):
    """Create a valid SQLite file and return its bytes."""
    path = tmp_path / name
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT)")
    conn.execute("INSERT INTO users (email) VALUES ('admin@test.com')")
    conn.commit()
    conn.close()
    return path.read_bytes()


class TestBackup:
    def test_backup_returns_file(self, client):
        resp = client.get("/api/v1/db/backup")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/octet-stream"
        # Should start with SQLite magic bytes
        assert resp.content[:15] == b"SQLite format 3"

    def test_backup_returns_400_for_postgres(self, test_app):
        """Backup endpoint rejects non-SQLite databases."""
        pg_url = "postgresql://user:pass@localhost/testdb"
        with patch("src.api.routers.db_sync.get_db_url", return_value=pg_url):
            client = TestClient(test_app)
            resp = client.get("/api/v1/db/backup")
            assert resp.status_code == 400


class TestRestore:
    def test_restore_valid_sqlite(self, client, tmp_path):
        content = _make_sqlite_bytes(tmp_path)
        resp = client.post(
            "/api/v1/db/restore",
            files={"file": ("upload.db", io.BytesIO(content), "application/octet-stream")},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["status"] == "restored"
        assert data["size_bytes"] == len(content)

    def test_restore_invalid_file(self, client):
        """Uploading a non-SQLite file is rejected."""
        fake_content = b"this is not a sqlite database at all"
        resp = client.post(
            "/api/v1/db/restore",
            files={"file": ("bad.db", io.BytesIO(fake_content), "application/octet-stream")},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["status"] == "rejected"
        assert "Not a valid SQLite" in data["reason"]

    def test_restore_returns_400_for_postgres(self, test_app, tmp_path):
        """Restore endpoint rejects non-SQLite databases."""
        pg_url = "postgresql://user:pass@localhost/testdb"
        content = _make_sqlite_bytes(tmp_path, name="pg_test.db")
        with patch("src.api.routers.db_sync.get_db_url", return_value=pg_url):
            client = TestClient(test_app)
            resp = client.post(
                "/api/v1/db/restore",
                files={"file": ("upload.db", io.BytesIO(content), "application/octet-stream")},
            )
            assert resp.status_code == 400

    def test_restore_creates_backup(self, client, sqlite_db, tmp_path):
        """Restoring creates a .bak backup of the original."""
        content = _make_sqlite_bytes(tmp_path)
        client.post(
            "/api/v1/db/restore",
            files={"file": ("upload.db", io.BytesIO(content), "application/octet-stream")},
        )
        backup_path = sqlite_db.with_suffix(".db.bak")
        assert backup_path.exists()


class TestDbVersion:
    def test_version_bumps_after_restore(self, client, tmp_path):
        """DB version counter increments after a successful restore."""
        import src.api.routers.db_sync as mod

        # Reset version for isolation
        mod._db_version = 1
        assert get_db_version() == 1

        content = _make_sqlite_bytes(tmp_path)
        client.post(
            "/api/v1/db/restore",
            files={"file": ("upload.db", io.BytesIO(content), "application/octet-stream")},
        )
        assert get_db_version() == 2

    def test_bump_db_version_increments(self):
        """Direct bump_db_version call increments the counter."""
        import src.api.routers.db_sync as mod

        mod._db_version = 5
        result = bump_db_version()
        assert result == 6
        assert get_db_version() == 6


class TestNoAuth:
    def test_endpoints_require_auth(self, sqlite_db_url):
        """Endpoints fail without auth dependency override when API key is configured."""
        import os

        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        # No auth override — set TCG_API_KEY so dev-mode bypass is disabled
        with (
            patch.dict(os.environ, {"TCG_API_KEY": "secret123"}),
            patch("src.api.routers.db_sync.get_db_url", return_value=sqlite_db_url),
        ):
            client = TestClient(app, raise_server_exceptions=False)
            for method, path in [
                ("GET", "/api/v1/db/backup"),
                ("POST", "/api/v1/db/restore"),
            ]:
                if method == "POST":
                    resp = client.post(
                        path,
                        files={"file": ("f.db", io.BytesIO(b"x"), "application/octet-stream")},
                    )
                else:
                    resp = client.get(path)
                assert resp.status_code in (
                    401,
                    422,
                    500,
                ), f"{method} {path} returned {resp.status_code}"
