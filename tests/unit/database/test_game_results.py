"""Tests for game result persistence — F215-T02."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from src.database.models import DeckRow, GameResultRow, UserRow
from src.database.repository import Repository


def _seed_user(repo: Repository, user_id: int = 1) -> UserRow:
    """Create a UserRow for FK satisfaction."""
    with Session(repo.engine) as session:
        existing = session.get(UserRow, user_id)
        if existing:
            session.expunge(existing)
            return existing
        user = UserRow(
            id=user_id,
            email=f"test{user_id}@example.com",
            auth_provider="local",
            display_name=f"User {user_id}",
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        session.expunge(user)
        return user


def _seed_deck(
    repo: Repository,
    user_id: str = "1",
    name: str = "Test Deck",
) -> DeckRow:
    """Create a DeckRow for FK satisfaction."""
    with Session(repo.engine) as session:
        deck = DeckRow(user_id=user_id, name=name)
        session.add(deck)
        session.commit()
        session.refresh(deck)
        session.expunge(deck)
        return deck


def _save(repo, **kw):
    """Short helper to call save_game_result with defaults."""
    kw.setdefault("game_type", "duel")
    kw.setdefault("user_id", 1)
    kw.setdefault("deck_a_name", "A")
    return repo.save_game_result(**kw)


@pytest.fixture
def repo(tmp_path):
    db_path = tmp_path / "test.db"
    r = Repository(f"sqlite:///{db_path}")
    _seed_user(r, 1)
    _seed_user(r, 2)
    return r


class TestSaveGameResult:
    def test_creates_row_and_returns_it(self, repo):
        result = repo.save_game_result(
            user_id=1,
            game_type="duel",
            deck_a_name="Burn",
            deck_b_name="Control",
            winner_idx=0,
            total_turns=8,
        )
        assert result.id is not None
        assert result.user_id == 1
        assert result.game_type == "duel"
        assert result.deck_a_name == "Burn"
        assert result.deck_b_name == "Control"
        assert result.winner_idx == 0
        assert result.total_turns == 8

    def test_goldfish_no_winner(self, repo):
        result = repo.save_game_result(
            user_id=1,
            game_type="goldfish",
            deck_a_name="Combo",
            winner_idx=None,
            total_turns=5,
        )
        assert result.winner_idx is None
        assert result.deck_b_name is None

    def test_with_deck_fk(self, repo):
        deck = _seed_deck(repo, "1", "My Deck")
        result = repo.save_game_result(
            user_id=1,
            game_type="goldfish",
            deck_a_id=deck.id,
            deck_a_name="My Deck",
            total_turns=6,
        )
        assert result.deck_a_id == deck.id

    def test_defaults_applied(self, repo):
        result = repo.save_game_result(
            user_id=1,
            game_type="duel",
            deck_a_name="Aggro",
        )
        assert result.difficulty == "basic"
        assert result.total_turns == 0
        assert result.played_at is not None

    def test_kill_method_stored(self, repo):
        result = repo.save_game_result(
            user_id=1,
            game_type="duel",
            deck_a_name="Burn",
            deck_b_name="Mill",
            winner_idx=1,
            kill_method="decked",
        )
        assert result.kill_method == "decked"


class TestGetGameResults:
    def _seed_games(self, repo):
        _save(
            repo,
            user_id=1,
            game_type="duel",
            deck_a_name="A",
            deck_b_name="B",
            winner_idx=0,
        )
        _save(
            repo,
            user_id=1,
            game_type="goldfish",
            deck_a_name="C",
            total_turns=5,
        )
        _save(
            repo,
            user_id=1,
            game_type="duel",
            deck_a_name="D",
            deck_b_name="E",
            winner_idx=1,
        )
        _save(
            repo,
            user_id=2,
            game_type="duel",
            deck_a_name="X",
            deck_b_name="Y",
            winner_idx=0,
        )

    def test_returns_saved_results(self, repo):
        self._seed_games(repo)
        results = repo.get_game_results(user_id=1)
        assert len(results) == 3

    def test_filters_by_user(self, repo):
        self._seed_games(repo)
        results = repo.get_game_results(user_id=2)
        assert len(results) == 1
        assert results[0].deck_a_name == "X"

    def test_filters_by_game_type(self, repo):
        self._seed_games(repo)
        results = repo.get_game_results(
            user_id=1,
            game_type="goldfish",
        )
        assert len(results) == 1
        assert results[0].deck_a_name == "C"

    def test_filters_by_deck_id_deck_a(self, repo):
        deck = _seed_deck(repo, "1", "Linked")
        _save(
            repo,
            deck_a_id=deck.id,
            deck_a_name="Linked",
            deck_b_name="Foe",
            winner_idx=0,
        )
        _save(
            repo,
            deck_a_name="Other",
            deck_b_name="Foe2",
            winner_idx=1,
        )
        results = repo.get_game_results(
            user_id=1,
            deck_id=deck.id,
        )
        assert len(results) == 1
        assert results[0].deck_a_name == "Linked"

    def test_filters_by_deck_id_deck_b(self, repo):
        deck = _seed_deck(repo, "1", "Opponent")
        _save(
            repo,
            deck_a_name="Me",
            deck_b_id=deck.id,
            deck_b_name="Opponent",
            winner_idx=0,
        )
        _save(
            repo,
            deck_a_name="Other",
            deck_b_name="Foe2",
            winner_idx=1,
        )
        results = repo.get_game_results(
            user_id=1,
            deck_id=deck.id,
        )
        assert len(results) == 1
        assert results[0].deck_b_name == "Opponent"

    def test_limit_parameter(self, repo):
        for i in range(10):
            _save(
                repo,
                deck_a_name=f"D{i}",
                deck_b_name="Foe",
                winner_idx=0,
            )
        results = repo.get_game_results(user_id=1, limit=3)
        assert len(results) == 3

    def test_ordered_by_played_at_desc(self, repo):
        # Insert with explicit played_at to guarantee ordering
        with Session(repo.engine) as session:
            old = GameResultRow(
                user_id=1,
                game_type="duel",
                deck_a_name="Old",
                deck_b_name="Foe",
                winner_idx=0,
                played_at=datetime(2026, 1, 1),
            )
            new = GameResultRow(
                user_id=1,
                game_type="duel",
                deck_a_name="New",
                deck_b_name="Foe",
                winner_idx=1,
                played_at=datetime(2026, 6, 1),
            )
            session.add_all([old, new])
            session.commit()
        results = repo.get_game_results(user_id=1)
        assert results[0].deck_a_name == "New"
        assert results[1].deck_a_name == "Old"

    def test_empty_results(self, repo):
        results = repo.get_game_results(user_id=999)
        assert results == []


class TestGetDeckWinRates:
    def test_correct_aggregation(self, repo):
        da = _seed_deck(repo, "1", "Aggro")
        db = _seed_deck(repo, "1", "Control")

        # Aggro wins 2 games as deck_a
        for _ in range(2):
            _save(
                repo,
                deck_a_id=da.id,
                deck_a_name="Aggro",
                deck_b_id=db.id,
                deck_b_name="Control",
                winner_idx=0,
            )
        # Control wins 1 game (winner_idx=1 means deck_b)
        _save(
            repo,
            deck_a_id=da.id,
            deck_a_name="Aggro",
            deck_b_id=db.id,
            deck_b_name="Control",
            winner_idx=1,
        )

        rates = repo.get_deck_win_rates(user_id=1)
        rm = {r["deck_name"]: r for r in rates}

        # Aggro: 3 as deck_a (pos=0), won 2 (winner_idx=0)
        assert rm["Aggro"]["wins"] == 2
        assert rm["Aggro"]["losses"] == 1
        assert rm["Aggro"]["total"] == 3

        # Control: 3 as deck_b (pos=1), won 1 (winner_idx=1)
        assert rm["Control"]["wins"] == 1
        assert rm["Control"]["losses"] == 2
        assert rm["Control"]["total"] == 3

    def test_win_rate_calculation(self, repo):
        deck = _seed_deck(repo, "1", "Solo")
        # 1 win, 1 loss
        _save(
            repo,
            deck_a_id=deck.id,
            deck_a_name="Solo",
            deck_b_name="Foe",
            winner_idx=0,
        )
        _save(
            repo,
            deck_a_id=deck.id,
            deck_a_name="Solo",
            deck_b_name="Foe",
            winner_idx=1,
        )

        rates = repo.get_deck_win_rates(user_id=1)
        solo = [r for r in rates if r["deck_name"] == "Solo"][0]
        assert solo["win_rate"] == 0.5

    def test_empty_for_unknown_user(self, repo):
        rates = repo.get_deck_win_rates(user_id=999)
        assert rates == []

    def test_goldfish_no_winner(self, repo):
        """Goldfish games (winner_idx=None) count as 0 wins, 0 losses."""
        deck = _seed_deck(repo, "1", "Goldfish Deck")
        _save(
            repo,
            game_type="goldfish",
            deck_a_id=deck.id,
            deck_a_name="Goldfish Deck",
            winner_idx=None,
            total_turns=6,
        )

        rates = repo.get_deck_win_rates(user_id=1)
        gf = [r for r in rates if r["deck_name"] == "Goldfish Deck"]
        assert len(gf) == 1
        assert gf[0]["wins"] == 0
        assert gf[0]["losses"] == 0
        assert gf[0]["total"] == 1


class TestGetDeckLeaderboard:
    def test_sorted_by_win_rate_desc(self, repo):
        dk_good = _seed_deck(repo, "1", "Winner")
        dk_bad = _seed_deck(repo, "1", "Loser")

        # Winner: 2 wins
        for _ in range(2):
            _save(
                repo,
                deck_a_id=dk_good.id,
                deck_a_name="Winner",
                deck_b_name="Foe",
                winner_idx=0,
            )
        # Loser: 0 wins, 2 losses
        for _ in range(2):
            _save(
                repo,
                deck_a_id=dk_bad.id,
                deck_a_name="Loser",
                deck_b_name="Foe",
                winner_idx=1,
            )

        lb = repo.get_deck_leaderboard(user_id=1)
        assert len(lb) >= 2
        assert lb[0]["deck_name"] == "Winner"
        assert lb[0]["win_rate"] == 1.0
        assert lb[-1]["deck_name"] == "Loser"
        assert lb[-1]["win_rate"] == 0.0

    def test_limit_parameter(self, repo):
        for i in range(5):
            deck = _seed_deck(repo, "1", f"Deck{i}")
            _save(
                repo,
                deck_a_id=deck.id,
                deck_a_name=f"Deck{i}",
                deck_b_name="Foe",
                winner_idx=0,
            )

        lb = repo.get_deck_leaderboard(user_id=1, limit=3)
        assert len(lb) == 3

    def test_empty_for_unknown_user(self, repo):
        lb = repo.get_deck_leaderboard(user_id=999)
        assert lb == []


class TestGameResultFKConstraints:
    def test_deck_deletion_sets_null(self, repo):
        """Deleting a deck sets game_result FK columns to NULL."""
        deck = _seed_deck(repo, "1", "Ephemeral")
        repo.save_game_result(
            user_id=1,
            game_type="duel",
            deck_a_id=deck.id,
            deck_a_name="Ephemeral",
            deck_b_name="Foe",
            winner_idx=0,
        )

        # Delete the deck
        with Session(repo.engine) as session:
            d = session.get(DeckRow, deck.id)
            session.delete(d)
            session.commit()

        # game result persists with deck_a_id = NULL
        results = repo.get_game_results(user_id=1)
        assert len(results) == 1
        assert results[0].deck_a_id is None
        assert results[0].deck_a_name == "Ephemeral"
