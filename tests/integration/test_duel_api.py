"""Integration tests for the duel (arena) API endpoints."""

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
    db_path = tmp_path / "test_duel.db"
    db_url = f"sqlite:///{db_path}"
    return Repository(db_url=db_url)


@pytest.fixture()
def test_app(repo):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: repo
    app.dependency_overrides[require_auth_or_api_key] = lambda: "1"
    return app


@pytest.fixture()
def client(test_app):
    return TestClient(test_app, raise_server_exceptions=False)


def _create_deck(repo: Repository, name: str, user_id: str = "1") -> int:
    """Create a minimal deck with creatures and lands in the DB."""
    deck = repo.create_deck(user_id=user_id, name=name)
    deck_id = deck.id

    # Add a mix of lands and creatures (need enough for 7-card opening hand)
    cards = [
        *[{"name_en": "Forest", "quantity": 1, "set_code": "fdn"} for _ in range(10)],
        *[{"name_en": "Grizzly Bears", "quantity": 1, "set_code": "fdn"} for _ in range(5)],
    ]
    repo.add_deck_cards(deck_id, cards)
    return deck_id


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestDuelStart:
    def test_start_creates_session(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")

        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["session_id"]
        assert len(data["player_names"]) == 2
        assert data["state"]["turn"] == 1
        assert data["state"]["active_player"] == 0
        assert len(data["state"]["players"]) == 2

    def test_start_with_deck_text_b(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_text = "10 Forest\n5 Grizzly Bears"

        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_text_b": deck_text},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["session_id"]
        assert data["player_names"][1] == "AI"

    def test_start_missing_deck_b_returns_error(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")

        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a},
        )
        assert resp.status_code == 400

    def test_start_nonexistent_deck_returns_404(self, client, repo):
        deck_b = _create_deck(repo, "Deck B")

        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": 9999, "deck_id_b": deck_b},
        )
        assert resp.status_code == 404

    def test_players_draw_seven_cards(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")

        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        data = resp.json()["data"]
        state = data["state"]

        # Player 0 (human): full hand visible
        p0 = state["players"][0]
        assert p0["hand_count"] == 7
        assert p0["hand"] is not None
        assert len(p0["hand"]) == 7

        # Player 1 (AI): hand hidden
        p1 = state["players"][1]
        assert p1["hand_count"] == 7
        assert p1["hand"] is None


class TestDuelState:
    def test_get_state(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")

        start_resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = start_resp.json()["data"]["session_id"]

        resp = client.get(f"/api/v1/duel/{sid}/state")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["session_id"] == sid
        assert data["players"][1]["hand"] is None  # opponent hidden

    def test_get_state_not_found(self, client):
        resp = client.get("/api/v1/duel/nonexistent/state")
        assert resp.status_code == 404


class TestDuelAction:
    def _start_duel(self, client, repo) -> str:
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        return resp.json()["data"]["session_id"]

    def test_play_land_on_human_turn(self, client, repo):
        from src.decks.game_state import CardInstance

        sid = self._start_duel(client, repo)

        # Inject a land into human's hand to avoid randomness
        duel = _duel_sessions[sid]["duel"]
        land = CardInstance(name="Injected Forest", is_land=True, type_line="Basic Land - Forest")
        duel.game.players[0].hand.append(land)
        land_id = land.instance_id

        resp = client.post(
            f"/api/v1/duel/{sid}/action",
            json={"action": "play_land", "card_id": land_id},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        # Card moved to battlefield
        bf = data["players"][0]["battlefield"]
        assert any(c["instance_id"] == land_id for c in bf)

    def test_action_blocked_on_ai_turn(self, client, repo):
        """Actions should fail when it's not the human's turn."""
        sid = self._start_duel(client, repo)

        # Manipulate duel state to make it AI's turn
        duel = _duel_sessions[sid]["duel"]
        duel.game.active_player = 1

        resp = client.post(
            f"/api/v1/duel/{sid}/action",
            json={"action": "play_land", "card_id": "fake"},
        )
        assert resp.status_code == 400
        body = resp.json()
        # Detail contains the error message (HTTPException format)
        detail = body.get("detail", {})
        assert "Not your turn" in detail.get("message", "")


class TestDuelCombat:
    def _start_duel_with_creature(self, client, repo):
        """Start a duel and place a creature on human's battlefield."""
        from src.decks.game_state import CardInstance

        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]

        # Inject an untapped creature on human's battlefield
        duel = _duel_sessions[sid]["duel"]
        creature = CardInstance(
            name="Test Creature",
            type_line="Creature - Bear",
            power="2",
            toughness="2",
            cmc=2,
        )
        duel.game.players[0].battlefield.append(creature)

        return sid, creature.instance_id

    def test_declare_attackers(self, client, repo):
        sid, creature_id = self._start_duel_with_creature(client, repo)

        resp = client.post(
            f"/api/v1/duel/{sid}/declare-attackers",
            json={"attacker_ids": [creature_id]},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        # Creature should be tapped after attacking
        bf = data["players"][0]["battlefield"]
        attacker = next(c for c in bf if c["instance_id"] == creature_id)
        assert attacker["tapped"] is True

    def test_resolve_combat_deals_damage(self, client, repo):
        sid, creature_id = self._start_duel_with_creature(client, repo)

        # Declare attackers
        client.post(
            f"/api/v1/duel/{sid}/declare-attackers",
            json={"attacker_ids": [creature_id]},
        )

        # Resolve combat
        resp = client.post(f"/api/v1/duel/{sid}/resolve-combat")
        assert resp.status_code == 200
        data = resp.json()["data"]

        # AI (player 1) should have taken 2 damage (creature power)
        ai_life = data["players"][1]["life"]
        assert ai_life == 38  # 40 - 2

    def test_resolve_combat_no_combat_returns_error(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]

        resp = client.post(f"/api/v1/duel/{sid}/resolve-combat")
        assert resp.status_code == 400


class TestDuelEndTurn:
    def test_end_turn_runs_ai_and_returns_to_human(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]

        resp = client.post(f"/api/v1/duel/{sid}/end-turn")
        assert resp.status_code == 200
        data = resp.json()["data"]

        # Should return to human's turn (active_player = 0)
        assert data["state"]["active_player"] == 0
        # AI decisions should be returned
        assert isinstance(data["ai_decisions"], list)
        # Turn should have advanced (at least +2: once for AI, once back)
        assert data["state"]["turn"] >= 3


class TestDuelConcede:
    def test_concede_sets_winner(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]

        resp = client.post(f"/api/v1/duel/{sid}/concede")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["game_over"] is True
        assert data["winner"] == 1  # AI wins

    def test_concede_already_over(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]

        # Concede once
        client.post(f"/api/v1/duel/{sid}/concede")

        # Try again
        resp = client.post(f"/api/v1/duel/{sid}/concede")
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# AI vs AI endpoint tests
# ---------------------------------------------------------------------------


class TestAIvsAI:
    def test_ai_vs_ai_returns_result(self, client, repo):
        deck_a = _create_deck(repo, "Aggro Deck")
        deck_b = _create_deck(repo, "Control Deck")

        resp = client.post(
            "/api/v1/duel/ai-vs-ai",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b, "max_turns": 5},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["winner"] in (0, 1)
        assert data["turns"] >= 1
        assert len(data["final_life"]) == 2
        assert data["kill_method"] in ("combat_damage", "commander_damage", "decked", "timeout")
        assert isinstance(data["play_by_play"], list)

    def test_ai_vs_ai_nonexistent_deck_a(self, client, repo):
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/ai-vs-ai",
            json={"deck_id_a": 9999, "deck_id_b": deck_b},
        )
        assert resp.status_code == 404

    def test_ai_vs_ai_nonexistent_deck_b(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        resp = client.post(
            "/api/v1/duel/ai-vs-ai",
            json={"deck_id_a": deck_a, "deck_id_b": 9999},
        )
        assert resp.status_code == 404

    def test_ai_vs_ai_play_by_play_has_entries(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")

        resp = client.post(
            "/api/v1/duel/ai-vs-ai",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b, "max_turns": 5},
        )
        data = resp.json()["data"]
        assert len(data["play_by_play"]) > 0
        entry = data["play_by_play"][0]
        assert "turn" in entry
        assert "player" in entry
        assert "player_name" in entry
        assert "description" in entry


# ---------------------------------------------------------------------------
# Tournament endpoint tests
# ---------------------------------------------------------------------------


class TestTournamentEndpoint:
    def test_tournament_returns_standings(self, client, repo):
        deck_a = _create_deck(repo, "Alpha")
        deck_b = _create_deck(repo, "Beta")

        resp = client.post(
            "/api/v1/duel/tournament",
            json={
                "deck_ids": [deck_a, deck_b],
                "games_per_matchup": 1,
                "max_turns": 5,
            },
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["deck_names"] == ["Alpha", "Beta"]
        assert len(data["matchups"]) == 1
        assert len(data["standings"]) == 2
        assert data["total_games"] == 1

    def test_tournament_nonexistent_deck(self, client, repo):
        deck_a = _create_deck(repo, "Alpha")
        resp = client.post(
            "/api/v1/duel/tournament",
            json={"deck_ids": [deck_a, 9999], "games_per_matchup": 1},
        )
        assert resp.status_code == 404

    def test_tournament_standings_have_win_rate(self, client, repo):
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
        data = resp.json()["data"]
        for standing in data["standings"]:
            assert "win_rate" in standing
            assert "wins" in standing
            assert "losses" in standing
            assert standing["win_rate"] >= 0.0
            assert standing["win_rate"] <= 1.0


# ---------------------------------------------------------------------------
# Replay endpoint tests
# ---------------------------------------------------------------------------


class TestReplayEndpoints:
    def _start_and_concede(self, client, repo) -> str:
        """Start a duel (creates replay recorder) and concede it."""
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]
        return sid

    def test_get_replay_meta(self, client, repo):
        sid = self._start_and_concede(client, repo)

        resp = client.get(f"/api/v1/duel/{sid}/replay")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["session_id"] == sid
        assert data["total_frames"] >= 1
        assert data["total_turns"] >= 1
        assert isinstance(data["deck_names"], list)

    def test_get_replay_meta_not_found(self, client):
        resp = client.get("/api/v1/duel/nonexistent/replay")
        assert resp.status_code == 404

    def test_get_replay_frame_0(self, client, repo):
        sid = self._start_and_concede(client, repo)

        resp = client.get(f"/api/v1/duel/{sid}/replay/0")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["frame_id"] == 0
        assert data["turn"] >= 1
        assert data["phase"] is not None
        assert data["state"] is not None

    def test_get_replay_frame_not_found(self, client, repo):
        sid = self._start_and_concede(client, repo)

        resp = client.get(f"/api/v1/duel/{sid}/replay/999")
        assert resp.status_code == 404

    def test_get_replay_summary(self, client, repo):
        sid = self._start_and_concede(client, repo)

        resp = client.get(f"/api/v1/duel/{sid}/replay/summary")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert isinstance(data, list)
        assert len(data) >= 1
        assert data[0]["frame_id"] == 0

    def test_get_replay_summary_not_found(self, client):
        resp = client.get("/api/v1/duel/nonexistent/replay/summary")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Game summary endpoint tests
# ---------------------------------------------------------------------------


class TestGameSummaryEndpoint:
    def test_summary_after_concede(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]

        # Concede to end the game
        client.post(f"/api/v1/duel/{sid}/concede")

        resp = client.get(f"/api/v1/duel/{sid}/summary")
        assert resp.status_code == 200
        data = resp.json()["data"]
        summary = data["summary"]
        assert summary["winner"] == 1  # AI wins via concede
        assert summary["total_turns"] >= 1
        assert len(summary["player_stats"]) == 2
        assert isinstance(summary["key_turns"], list)

    def test_summary_game_not_over_returns_400(self, client, repo):
        deck_a = _create_deck(repo, "Deck A")
        deck_b = _create_deck(repo, "Deck B")
        resp = client.post(
            "/api/v1/duel/start",
            json={"deck_id_a": deck_a, "deck_id_b": deck_b},
        )
        sid = resp.json()["data"]["session_id"]

        resp = client.get(f"/api/v1/duel/{sid}/summary")
        assert resp.status_code == 400

    def test_summary_not_found(self, client):
        resp = client.get("/api/v1/duel/nonexistent/summary")
        assert resp.status_code == 404
