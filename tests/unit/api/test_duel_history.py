"""Unit tests for duel game history API endpoints and auto-save hooks (T05)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.deps import get_db, require_auth_or_api_key
from src.api.routers.duel import _duel_sessions, _replay_sessions, _summary_sessions, router
from src.database.repository import Repository

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

USER_ID = 1


@pytest.fixture(autouse=True)
def _clear_sessions():
    """Clear duel sessions between tests."""
    _duel_sessions.clear()
    _replay_sessions.clear()
    _summary_sessions.clear()
    yield
    _duel_sessions.clear()
    _replay_sessions.clear()
    _summary_sessions.clear()


@pytest.fixture()
def repo(tmp_path):
    db_path = tmp_path / "test_duel_history.db"
    db_url = f"sqlite:///{db_path}"
    r = Repository(db_url=db_url)
    # Create user to satisfy FK constraints on game_results.user_id
    r.create_user(email="test@example.com", display_name="Test User")
    return r


@pytest.fixture()
def test_app(repo):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: repo
    app.dependency_overrides[require_auth_or_api_key] = lambda: USER_ID
    return app


@pytest.fixture()
def client(test_app):
    return TestClient(test_app, raise_server_exceptions=False)


def _create_deck(repo: Repository, name: str, user_id: int = USER_ID) -> int:
    """Create a minimal deck with creatures and lands in the DB."""
    deck = repo.create_deck(user_id=user_id, name=name)
    deck_id = deck.id
    cards = [
        *[{"name_en": "Forest", "quantity": 1, "set_code": "fdn"} for _ in range(10)],
        *[{"name_en": "Grizzly Bears", "quantity": 1, "set_code": "fdn"} for _ in range(5)],
    ]
    repo.add_deck_cards(deck_id, cards)
    return deck_id


# ---------------------------------------------------------------------------
# GET /history tests
# ---------------------------------------------------------------------------


class TestGetGameHistory:
    def test_history_empty(self, client):
        resp = client.get("/api/v1/duel/history")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data == []

    def test_history_returns_saved_results(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        repo.save_game_result(
            user_id=USER_ID,
            game_type="duel",
            deck_a_id=deck_a,
            deck_b_id=None,
            deck_a_name="Deck A",
            deck_b_name="AI",
            winner_idx=0,
            kill_method="combat_damage",
            total_turns=8,
        )
        resp = client.get("/api/v1/duel/history")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 1
        assert data[0]["game_type"] == "duel"
        assert data[0]["deck_a_name"] == "Deck A"
        assert data[0]["winner_idx"] == 0
        assert data[0]["total_turns"] == 8
        assert data[0]["played_at"] != ""

    def test_history_filters_by_game_type(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        for gt in ("duel", "ai_vs_ai", "tournament"):
            repo.save_game_result(
                user_id=USER_ID,
                game_type=gt,
                deck_a_id=deck_a,
                deck_b_id=None,
                deck_a_name="Deck A",
                deck_b_name="AI",
                winner_idx=0,
                total_turns=5,
            )
        resp = client.get("/api/v1/duel/history?game_type=duel")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 1
        assert data[0]["game_type"] == "duel"

    def test_history_filters_by_deck_id(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        repo.save_game_result(
            user_id=USER_ID,
            game_type="duel",
            deck_a_id=deck_a,
            deck_b_id=None,
            deck_a_name="Deck A",
            deck_b_name="AI",
            winner_idx=0,
            total_turns=5,
        )
        repo.save_game_result(
            user_id=USER_ID,
            game_type="duel",
            deck_a_id=deck_b,
            deck_b_id=None,
            deck_a_name="Deck B",
            deck_b_name="AI",
            winner_idx=1,
            total_turns=10,
        )
        resp = client.get(f"/api/v1/duel/history?deck_id={deck_a}")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 1
        assert data[0]["deck_a_name"] == "Deck A"

    def test_history_respects_limit(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        for _ in range(5):
            repo.save_game_result(
                user_id=USER_ID,
                game_type="duel",
                deck_a_id=deck_a,
                deck_b_id=None,
                deck_a_name="Deck A",
                deck_b_name="AI",
                winner_idx=0,
                total_turns=5,
            )
        resp = client.get("/api/v1/duel/history?limit=2")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 2


# ---------------------------------------------------------------------------
# GET /leaderboard tests
# ---------------------------------------------------------------------------


class TestGetLeaderboard:
    def test_leaderboard_empty(self, client):
        resp = client.get("/api/v1/duel/leaderboard")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data == []

    def test_leaderboard_sorted_by_win_rate(self, client, repo):
        deck_a = _create_deck(repo, "Winner Deck")
        deck_b = _create_deck(repo, "Loser Deck")
        # Winner wins 3 games
        for _ in range(3):
            repo.save_game_result(
                user_id=USER_ID,
                game_type="duel",
                deck_a_id=deck_a,
                deck_b_id=deck_b,
                deck_a_name="Winner Deck",
                deck_b_name="Loser Deck",
                winner_idx=0,
                total_turns=5,
            )
        # Loser wins 1 game
        repo.save_game_result(
            user_id=USER_ID,
            game_type="duel",
            deck_a_id=deck_a,
            deck_b_id=deck_b,
            deck_a_name="Winner Deck",
            deck_b_name="Loser Deck",
            winner_idx=1,
            total_turns=5,
        )
        resp = client.get("/api/v1/duel/leaderboard")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 2
        # First entry has rank=1 and higher win_rate
        assert data[0]["rank"] == 1
        assert data[0]["win_rate"] >= data[1]["win_rate"]


# ---------------------------------------------------------------------------
# GET /deck/{deck_id}/stats tests
# ---------------------------------------------------------------------------


class TestGetDeckStats:
    def test_deck_stats_no_games(self, client):
        resp = client.get("/api/v1/duel/deck/999/stats")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["wins"] == 0
        assert data["losses"] == 0
        assert data["win_rate"] == 0.0
        assert data["games_played"] == 0

    def test_deck_stats_with_games(self, client, repo):
        deck_a = _create_deck(repo, "Test Deck")
        deck_b = _create_deck(repo, "Opponent")
        # 2 wins, 1 loss
        for _ in range(2):
            repo.save_game_result(
                user_id=USER_ID,
                game_type="duel",
                deck_a_id=deck_a,
                deck_b_id=deck_b,
                deck_a_name="Test Deck",
                deck_b_name="Opponent",
                winner_idx=0,
                total_turns=5,
            )
        repo.save_game_result(
            user_id=USER_ID,
            game_type="duel",
            deck_a_id=deck_a,
            deck_b_id=deck_b,
            deck_a_name="Test Deck",
            deck_b_name="Opponent",
            winner_idx=1,
            total_turns=10,
        )
        resp = client.get(f"/api/v1/duel/deck/{deck_a}/stats")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["deck_id"] == deck_a
        assert data["wins"] == 2
        assert data["losses"] == 1
        assert data["games_played"] == 3
        assert 0.66 <= data["win_rate"] <= 0.67


# ---------------------------------------------------------------------------
# Auto-save hooks tests
# ---------------------------------------------------------------------------


class TestConcedeAutoSave:
    def test_concede_saves_game_result(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]

        # Concede
        resp = client.post(f"/api/v1/duel/{sid}/concede")
        assert resp.status_code == 200

        # Verify game result was saved
        results = repo.get_game_results(user_id=USER_ID)
        assert len(results) == 1
        r = results[0]
        assert r.game_type == "duel"
        assert r.winner_idx == 1  # AI wins
        assert r.kill_method == "concede"
        assert r.deck_a_name == "Deck A"
        assert r.deck_b_name == "Deck B"


class TestAIvsAIAutoSave:
    def test_ai_vs_ai_saves_game_result(self, client, repo):
        deck_a = _create_deck(repo, "Aggro")
        deck_b = _create_deck(repo, "Control")

        resp = client.post(
            "/api/v1/duel/ai-vs-ai",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b, "max_turns": 5},
        )
        assert resp.status_code == 200

        results = repo.get_game_results(user_id=USER_ID)
        assert len(results) == 1
        r = results[0]
        assert r.game_type == "ai_vs_ai"
        assert r.deck_a_name == "Aggro"
        assert r.deck_b_name == "Control"
        assert r.winner_idx in (0, 1)
        assert r.total_turns >= 1


class TestTournamentAutoSave:
    def test_tournament_saves_per_game_results(self, client, repo):
        deck_a = _create_deck(repo, "Alpha")
        deck_b = _create_deck(repo, "Beta")

        resp = client.post(
            "/api/v1/duel/tournament",
            json={
                "deck_ids": [deck_a, deck_b],
                "games_per_matchup": 3,
                "max_turns": 5,
            },
        )
        assert resp.status_code == 200

        results = repo.get_game_results(user_id=USER_ID)
        # Should have saved exactly 3 results (one per game in the matchup)
        assert len(results) == 3
        for r in results:
            assert r.game_type == "tournament"
            assert r.deck_a_name == "Alpha"
            assert r.deck_b_name == "Beta"


class TestAPIErrorScenarios:
    def test_concede_invalid_session_returns_404(self, client):
        resp = client.post("/api/v1/duel/fake-session-id/concede")
        assert resp.status_code == 404

    def test_history_invalid_game_type_returns_all(self, client, repo):
        """Unknown game_type filter returns empty (no matches)."""
        deck_a = _create_deck(repo, "Deck A")
        repo.save_game_result(
            user_id=USER_ID,
            game_type="duel",
            deck_a_id=deck_a,
            deck_b_id=None,
            deck_a_name="Deck A",
            deck_b_name="AI",
            winner_idx=0,
            total_turns=5,
        )
        resp = client.get("/api/v1/duel/history?game_type=nonexistent")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 0

    def test_deck_stats_nonexistent_deck(self, client):
        """Stats for a deck with no games returns zeroes."""
        resp = client.get("/api/v1/duel/deck/99999/stats")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["wins"] == 0
        assert data["losses"] == 0
        assert data["games_played"] == 0
        assert data["win_rate"] == 0.0


class TestDeckIdsStoredInSession:
    def test_start_stores_deck_ids(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]
        entry = _duel_sessions[sid]
        assert entry["deck_ids"] == [deck_a, deck_b]

    def test_start_with_text_b_stores_none_deck_id(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_text_b": "10 Forest\n5 Grizzly Bears"},
        )
        sid = resp.json()["data"]["session_id"]
        entry = _duel_sessions[sid]
        assert entry["deck_ids"][0] == deck_a
        assert entry["deck_ids"][1] is None
