"""Tests for the schedules API router (BH-010)."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.deps import get_current_user, get_current_user_id
from src.api.routers.schedules import router
from src.database.repository import Repository
from src.domain.models import User


def _make_user(user_id: int = 1) -> User:
    return User(
        id=user_id,
        email="test@example.com",
        display_name="Test User",
        auth_provider="email",
        is_active=True,
        is_admin=False,
    )


@pytest.fixture()
def repo(tmp_path):
    db_path = tmp_path / "test_schedules.db"
    db_url = f"sqlite:///{db_path}"
    return Repository(db_url=db_url)


@pytest.fixture()
def user():
    return _make_user()


@pytest.fixture()
def test_app(repo, user):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_id] = lambda: str(user.id)

    # Patch _get_db_url so the router creates a Repository pointing at our test DB
    db_url = str(repo.engine.url)
    with patch("src.api.routers.schedules._get_db_url", return_value=db_url):
        yield app


@pytest.fixture()
def client(test_app):
    # The patch context is active during the yield of test_app
    with patch(
        "src.api.routers.schedules._get_db_url",
        return_value=str(test_app.dependency_overrides[get_current_user]().id),
    ):
        pass
    # We need the patch active during requests too — re-approach via a simpler fixture
    return TestClient(test_app)


# Actually, the patch needs to be active during client requests.
# Let's restructure: keep the patch in a broader scope.


@pytest.fixture()
def _db_url(repo):
    """Return the SQLite URL for the test repo."""
    return str(repo.engine.url)


@pytest.fixture()
def app_and_client(repo, user, _db_url):
    """Create app + client with _get_db_url patched throughout."""
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_id] = lambda: str(user.id)

    with patch("src.api.routers.schedules._get_db_url", return_value=_db_url):
        yield app, TestClient(app)


def _valid_schedule_body(**overrides):
    body = {
        "name": "Daily scan",
        "cron_expression": "0 8 * * *",
        "scan_type": "collection",
        "filters_json": "{}",
    }
    body.update(overrides)
    return body


class TestListSchedules:
    def test_list_empty(self, app_and_client):
        _, client = app_and_client
        resp = client.get("/api/v1/schedules")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["schedules"] == []
        assert data["total"] == 0

    def test_list_with_data(self, app_and_client):
        _, client = app_and_client
        client.post("/api/v1/schedules", json=_valid_schedule_body(name="Scan A"))
        client.post("/api/v1/schedules", json=_valid_schedule_body(name="Scan B"))

        resp = client.get("/api/v1/schedules")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["total"] == 2
        assert len(data["schedules"]) == 2
        names = {s["name"] for s in data["schedules"]}
        assert names == {"Scan A", "Scan B"}

    def test_list_filter_by_status(self, app_and_client):
        _, client = app_and_client
        resp = client.post("/api/v1/schedules", json=_valid_schedule_body())
        assert resp.status_code == 201

        # Active by default
        resp = client.get("/api/v1/schedules?status=active")
        assert resp.status_code == 200
        assert resp.json()["data"]["total"] == 1

        resp = client.get("/api/v1/schedules?status=paused")
        assert resp.status_code == 200
        assert resp.json()["data"]["total"] == 0


class TestCreateSchedule:
    def test_create_valid(self, app_and_client):
        _, client = app_and_client
        resp = client.post("/api/v1/schedules", json=_valid_schedule_body())
        assert resp.status_code == 201
        data = resp.json()["data"]
        assert data["name"] == "Daily scan"
        assert data["cron_expression"] == "0 8 * * *"
        assert data["scan_type"] == "collection"
        assert data["status"] == "active"
        assert "id" in data

    def test_create_invalid_cron(self, app_and_client):
        _, client = app_and_client
        resp = client.post(
            "/api/v1/schedules",
            json=_valid_schedule_body(cron_expression="not a cron"),
        )
        assert resp.status_code == 422

    def test_create_sub_hour_cron_rejected(self, app_and_client):
        _, client = app_and_client
        resp = client.post(
            "/api/v1/schedules",
            json=_valid_schedule_body(cron_expression="*/5 * * * *"),
        )
        assert resp.status_code == 422

    def test_create_with_description(self, app_and_client):
        _, client = app_and_client
        resp = client.post(
            "/api/v1/schedules",
            json=_valid_schedule_body(description="My daily morning scan"),
        )
        assert resp.status_code == 201
        assert resp.json()["data"]["description"] == "My daily morning scan"

    def test_create_max_limit(self, app_and_client):
        """Exceeding per-user schedule limit returns 400."""
        from src.api.routers.schedules import MAX_SCHEDULES_PER_USER

        _, client = app_and_client
        for i in range(MAX_SCHEDULES_PER_USER):
            resp = client.post(
                "/api/v1/schedules",
                json=_valid_schedule_body(name=f"Schedule {i}"),
            )
            assert resp.status_code == 201, f"Schedule {i} failed: {resp.json()}"

        resp = client.post(
            "/api/v1/schedules",
            json=_valid_schedule_body(name="One too many"),
        )
        assert resp.status_code == 400


class TestGetSchedule:
    def test_get_existing(self, app_and_client):
        _, client = app_and_client
        create_resp = client.post("/api/v1/schedules", json=_valid_schedule_body())
        schedule_id = create_resp.json()["data"]["id"]

        resp = client.get(f"/api/v1/schedules/{schedule_id}")
        assert resp.status_code == 200
        assert resp.json()["data"]["id"] == schedule_id

    def test_get_not_found(self, app_and_client):
        _, client = app_and_client
        resp = client.get("/api/v1/schedules/99999")
        assert resp.status_code == 404


class TestUpdateSchedule:
    def test_update_name(self, app_and_client):
        _, client = app_and_client
        create_resp = client.post("/api/v1/schedules", json=_valid_schedule_body())
        schedule_id = create_resp.json()["data"]["id"]

        resp = client.patch(
            f"/api/v1/schedules/{schedule_id}",
            json={"name": "Updated name"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["name"] == "Updated name"

    def test_update_invalid_cron(self, app_and_client):
        _, client = app_and_client
        create_resp = client.post("/api/v1/schedules", json=_valid_schedule_body())
        schedule_id = create_resp.json()["data"]["id"]

        resp = client.patch(
            f"/api/v1/schedules/{schedule_id}",
            json={"cron_expression": "bad cron"},
        )
        assert resp.status_code == 422

    def test_update_empty_body_noop(self, app_and_client):
        _, client = app_and_client
        create_resp = client.post("/api/v1/schedules", json=_valid_schedule_body())
        schedule_id = create_resp.json()["data"]["id"]

        resp = client.patch(f"/api/v1/schedules/{schedule_id}", json={})
        assert resp.status_code == 200
        assert resp.json()["data"]["name"] == "Daily scan"

    def test_update_not_found(self, app_and_client):
        _, client = app_and_client
        resp = client.patch("/api/v1/schedules/99999", json={"name": "x"})
        assert resp.status_code == 404


class TestDeleteSchedule:
    def test_delete_existing(self, app_and_client):
        _, client = app_and_client
        create_resp = client.post("/api/v1/schedules", json=_valid_schedule_body())
        schedule_id = create_resp.json()["data"]["id"]

        resp = client.delete(f"/api/v1/schedules/{schedule_id}")
        assert resp.status_code == 200
        assert resp.json()["data"]["status"] == "deleted"

        # Verify gone
        resp = client.get(f"/api/v1/schedules/{schedule_id}")
        assert resp.status_code == 404

    def test_delete_not_found(self, app_and_client):
        _, client = app_and_client
        resp = client.delete("/api/v1/schedules/99999")
        assert resp.status_code == 404


class TestScheduleOwnership:
    def test_other_user_cannot_see_schedule(self, repo, _db_url):
        """User 2 cannot access user 1's schedule."""
        user1 = _make_user(user_id=1)
        user2 = _make_user(user_id=2)

        app1 = FastAPI()
        app1.include_router(router, prefix="/api/v1")
        app1.dependency_overrides[get_current_user] = lambda: user1
        app1.dependency_overrides[get_current_user_id] = lambda: str(user1.id)

        with patch("src.api.routers.schedules._get_db_url", return_value=_db_url):
            client1 = TestClient(app1)
            resp = client1.post("/api/v1/schedules", json=_valid_schedule_body())
            schedule_id = resp.json()["data"]["id"]

        app2 = FastAPI()
        app2.include_router(router, prefix="/api/v1")
        app2.dependency_overrides[get_current_user] = lambda: user2
        app2.dependency_overrides[get_current_user_id] = lambda: str(user2.id)

        with patch("src.api.routers.schedules._get_db_url", return_value=_db_url):
            client2 = TestClient(app2)
            resp = client2.get(f"/api/v1/schedules/{schedule_id}")
            assert resp.status_code == 404


class TestNoAuth:
    def test_endpoints_require_auth(self, repo, _db_url):
        """Endpoints fail without auth dependency override."""
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        # No auth overrides
        client = TestClient(app, raise_server_exceptions=False)

        with patch("src.api.routers.schedules._get_db_url", return_value=_db_url):
            for method, path in [
                ("POST", "/api/v1/schedules"),
                ("GET", "/api/v1/schedules"),
                ("GET", "/api/v1/schedules/1"),
                ("PATCH", "/api/v1/schedules/1"),
                ("DELETE", "/api/v1/schedules/1"),
            ]:
                resp = getattr(client, method.lower())(path)
                assert resp.status_code in (
                    401,
                    422,
                    500,
                ), f"{method} {path} returned {resp.status_code}"
