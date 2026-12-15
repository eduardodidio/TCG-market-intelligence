"""Tests for the price ingest API router (BH-010)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.deps import get_db, require_auth_or_api_key
from src.api.routers.price_ingest import router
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
    db_path = tmp_path / "test_price_ingest.db"
    db_url = f"sqlite:///{db_path}"
    return Repository(db_url=db_url)


@pytest.fixture()
def user():
    return _make_user()


@pytest.fixture()
def test_app(repo, user):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: repo
    app.dependency_overrides[require_auth_or_api_key] = lambda: str(user.id)
    return app


@pytest.fixture()
def client(test_app):
    return TestClient(test_app)


def _valid_observation(**overrides):
    obs = {
        "source": "myp",
        "external_id": "myp_12345",
        "observed_at": "2026-12-01",
        "median_price": 25.50,
        "currency": "BRL",
    }
    obs.update(overrides)
    return obs


class TestIngestPrices:
    def test_ingest_single_observation(self, client):
        resp = client.post(
            "/api/v1/prices/ingest",
            json={"observations": [_valid_observation()]},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["received"] == 1
        assert data["inserted"] == 1

    def test_ingest_multiple_observations(self, client):
        observations = [
            _valid_observation(external_id="myp_1"),
            _valid_observation(external_id="myp_2", median_price=10.00),
            _valid_observation(external_id="myp_3", median_price=50.00),
        ]
        resp = client.post(
            "/api/v1/prices/ingest",
            json={"observations": observations},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["received"] == 3
        assert data["inserted"] == 3

    def test_ingest_duplicate_skipped(self, client):
        obs = [_valid_observation()]
        client.post("/api/v1/prices/ingest", json={"observations": obs})

        # Insert same observation again
        resp = client.post("/api/v1/prices/ingest", json={"observations": obs})
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["received"] == 1
        assert data["inserted"] == 0

    def test_ingest_null_median_price(self, client):
        """Observations with null median_price are accepted (filtered by repo)."""
        resp = client.post(
            "/api/v1/prices/ingest",
            json={"observations": [_valid_observation(median_price=None)]},
        )
        assert resp.status_code == 200
        # Null prices may be filtered by repo; just verify no error
        assert resp.json()["data"]["received"] == 1

    def test_ingest_different_sources(self, client):
        observations = [
            _valid_observation(source="myp", external_id="myp_1"),
            _valid_observation(source="liga", external_id="liga_1"),
            _valid_observation(source="manual", external_id="manual_1"),
        ]
        resp = client.post(
            "/api/v1/prices/ingest",
            json={"observations": observations},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["received"] == 3


class TestIngestValidation:
    def test_empty_observations_rejected(self, client):
        resp = client.post(
            "/api/v1/prices/ingest",
            json={"observations": []},
        )
        assert resp.status_code == 422

    def test_missing_observations_field(self, client):
        resp = client.post("/api/v1/prices/ingest", json={})
        assert resp.status_code == 422

    def test_missing_required_fields(self, client):
        resp = client.post(
            "/api/v1/prices/ingest",
            json={"observations": [{"source": "myp"}]},
        )
        assert resp.status_code == 422

    def test_invalid_date_format(self, client):
        resp = client.post(
            "/api/v1/prices/ingest",
            json={"observations": [_valid_observation(observed_at="not-a-date")]},
        )
        assert resp.status_code == 422

    def test_missing_source(self, client):
        obs = _valid_observation()
        del obs["source"]
        resp = client.post("/api/v1/prices/ingest", json={"observations": [obs]})
        assert resp.status_code == 422

    def test_missing_external_id(self, client):
        obs = _valid_observation()
        del obs["external_id"]
        resp = client.post("/api/v1/prices/ingest", json={"observations": [obs]})
        assert resp.status_code == 422


class TestNoAuth:
    def test_ingest_requires_auth(self, repo):
        """Endpoint fails without auth dependency override when API key is configured."""
        import os
        from unittest.mock import patch as _patch

        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        app.dependency_overrides[get_db] = lambda: repo
        # No auth override — set TCG_API_KEY so dev-mode bypass is disabled
        with _patch.dict(os.environ, {"TCG_API_KEY": "secret123"}):
            client = TestClient(app, raise_server_exceptions=False)
            resp = client.post(
                "/api/v1/prices/ingest",
                json={"observations": [_valid_observation()]},
            )
            assert resp.status_code in (
                401,
                422,
                500,
            ), f"Expected auth failure, got {resp.status_code}"
