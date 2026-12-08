"""Tests for admin job endpoints and JobTracker.

Covers:
- GET  /admin/jobs/status
- POST /admin/jobs/process-price-requests
- POST /admin/jobs/snapshot-prices
- Non-admin rejection (403)
- JobTracker unit tests
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.deps import get_current_user, get_db
from src.api.job_tracker import JobTracker
from src.api.routers.admin import router
from src.database.repository import Repository
from src.domain.models import User


def _make_user(user_id: int = 1, is_admin: bool = False, email: str = "u@test.com") -> User:
    return User(
        id=user_id,
        email=email,
        display_name="Test User",
        auth_provider="email",
        is_active=True,
        is_admin=is_admin,
    )


@pytest.fixture()
def repo(tmp_path):
    db_path = tmp_path / "test_admin_jobs.db"
    return Repository(db_url=f"sqlite:///{db_path}")


@pytest.fixture()
def admin_user():
    return _make_user(user_id=1, is_admin=True, email="admin@test.com")


@pytest.fixture()
def regular_user():
    return _make_user(user_id=2, is_admin=False, email="user@test.com")


@pytest.fixture()
def admin_app(repo, admin_user):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: repo
    app.dependency_overrides[get_current_user] = lambda: admin_user
    user_row = repo.create_user(email=admin_user.email, display_name=admin_user.display_name)
    repo.update_user(user_row.id, is_admin=1)
    return app


@pytest.fixture()
def admin_client(admin_app):
    return TestClient(admin_app)


@pytest.fixture()
def nonadmin_app(repo, regular_user):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: repo
    app.dependency_overrides[get_current_user] = lambda: regular_user
    repo.create_user(email=regular_user.email, display_name=regular_user.display_name)
    return app


@pytest.fixture()
def nonadmin_client(nonadmin_app):
    return TestClient(nonadmin_app)


# ── Job status ───────────────────────────────────────────────────────


class TestJobStatus:
    def test_returns_scan_runs(self, admin_client):
        resp = admin_client.get("/api/v1/admin/jobs/status")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert isinstance(data, list)

    def test_nonadmin_rejected(self, nonadmin_client):
        resp = nonadmin_client.get("/api/v1/admin/jobs/status")
        assert resp.status_code == 403


# ── Process price requests ───────────────────────────────────────────


class TestProcessPriceRequests:
    def test_no_pending_returns_no_pending(self, admin_client):
        resp = admin_client.post("/api/v1/admin/jobs/process-price-requests")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["status"] == "no_pending"

    def test_nonadmin_rejected(self, nonadmin_client):
        resp = nonadmin_client.post("/api/v1/admin/jobs/process-price-requests")
        assert resp.status_code == 403


# ── Snapshot prices ──────────────────────────────────────────────────


class TestSnapshotPrices:
    def test_trigger_returns_count(self, admin_client):
        with patch("src.collectors.price_snapshot.run_daily_snapshot", return_value=0):
            resp = admin_client.post("/api/v1/admin/jobs/snapshot-prices")

        assert resp.status_code == 200
        data = resp.json()["data"]
        assert "observations_created" in data

    def test_nonadmin_rejected(self, nonadmin_client):
        resp = nonadmin_client.post("/api/v1/admin/jobs/snapshot-prices")
        assert resp.status_code == 403


# ── Job tracker unit tests ───────────────────────────────────────────


class TestJobTracker:
    def test_start_and_list(self):
        tracker = JobTracker()
        job = tracker.start("test-job", {"key": "val"})
        assert job.job_type == "test-job"
        assert job.status.value == "started"

        jobs = tracker.list_jobs()
        assert len(jobs) == 1
        assert jobs[0]["job_id"] == job.job_id

    def test_duplicate_running_raises(self):
        tracker = JobTracker()
        tracker.start("test-job")
        with pytest.raises(ValueError, match="already running"):
            tracker.start("test-job")

    def test_completed_allows_restart(self):
        tracker = JobTracker()
        job1 = tracker.start("test-job")
        tracker.mark_completed(job1.job_id)

        job2 = tracker.start("test-job")
        assert job2.job_id != job1.job_id

    def test_failed_allows_restart(self):
        tracker = JobTracker()
        job1 = tracker.start("test-job")
        tracker.mark_failed(job1.job_id, "boom")

        job2 = tracker.start("test-job")
        assert job2.job_id != job1.job_id

    def test_mark_running(self):
        tracker = JobTracker()
        job = tracker.start("test-job")
        tracker.mark_running(job.job_id)
        assert tracker.get(job.job_id).status.value == "running"

    def test_mark_completed_with_details(self):
        tracker = JobTracker()
        job = tracker.start("test-job")
        tracker.mark_completed(job.job_id, {"count": 42})
        rec = tracker.get(job.job_id)
        assert rec.status.value == "completed"
        assert rec.details["count"] == 42
        assert rec.completed_at is not None

    def test_mark_failed_with_error(self):
        tracker = JobTracker()
        job = tracker.start("test-job")
        tracker.mark_failed(job.job_id, "something broke")
        rec = tracker.get(job.job_id)
        assert rec.status.value == "failed"
        assert rec.error == "something broke"

    def test_is_running(self):
        tracker = JobTracker()
        assert not tracker.is_running("test-job")
        job = tracker.start("test-job")
        assert tracker.is_running("test-job")
        tracker.mark_completed(job.job_id)
        assert not tracker.is_running("test-job")

    def test_prune_old(self):
        """Old completed jobs are pruned when new jobs are started."""
        tracker = JobTracker(max_history=2)

        # Create and complete 5 jobs with different types
        for i in range(5):
            j = tracker.start(f"job-{i}")
            tracker.mark_completed(j.job_id)

        # Total should be less than 5 due to pruning on each start()
        listed = tracker.list_jobs(limit=20)
        assert len(listed) < 5
        # The most recent jobs should still be present
        job_types = {j["job_type"] for j in listed}
        assert "job-4" in job_types

    def test_different_job_types_concurrent(self):
        tracker = JobTracker()
        tracker.start("type-a")
        tracker.start("type-b")
        assert tracker.is_running("type-a")
        assert tracker.is_running("type-b")

    def test_to_dict(self):
        tracker = JobTracker()
        job = tracker.start("test-job", {"param": 1})
        d = tracker.get(job.job_id).to_dict()
        assert d["job_type"] == "test-job"
        assert d["status"] == "started"
        assert d["details"] == {"param": 1}
        assert d["completed_at"] is None
        assert d["error"] is None
