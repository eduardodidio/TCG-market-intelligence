"""Tests for the replay system (T08)."""

from __future__ import annotations

from src.decks.ai_player import AIDecision
from src.decks.game_state import ActionRecord, CardInstance, GameState, Phase, PlayerState
from src.decks.replay import ReplayData, ReplayRecorder


def _make_state(turn: int = 1, phase: Phase = Phase.MAIN1) -> GameState:
    """Create a minimal GameState for testing."""
    state = GameState(
        players=[PlayerState(life=40)],
        turn=turn,
        phase=phase,
    )
    return state


def _make_action(action_type: str = "play_land", card_name: str = "Forest") -> ActionRecord:
    return ActionRecord(
        action_type=action_type,
        player=0,
        card_name=card_name,
        details=f"{action_type}: {card_name}",
        turn=1,
        phase="main1",
    )


def _make_ai_decision() -> AIDecision:
    return AIDecision(
        action="play_land",
        card_name="Forest",
        reasoning="Playing basic land for mana",
        priority=100,
    )


class TestReplayRecorder:
    """Core recorder tests."""

    def test_initial_frame_captured(self):
        """Constructor captures frame 0 (initial state)."""
        state = _make_state()
        recorder = ReplayRecorder(state, deck_names=["Deck A"])

        assert len(recorder.frames) == 1
        frame = recorder.frames[0]
        assert frame.frame_id == 0
        assert frame.turn == 1
        assert frame.phase == "main1"
        assert frame.action is None
        assert frame.ai_decision is None
        assert isinstance(frame.state_snapshot, bytes)

    def test_record_action_adds_frame(self):
        """record_action() appends a new frame with action data."""
        state = _make_state()
        recorder = ReplayRecorder(state, deck_names=["Deck A"])

        action = _make_action()
        recorder.record_action(state, action)

        assert len(recorder.frames) == 2
        frame = recorder.frames[1]
        assert frame.frame_id == 1
        assert frame.action is not None
        assert frame.action["action_type"] == "play_land"
        assert frame.action["card_name"] == "Forest"

    def test_record_action_with_ai_decision(self):
        """AI decision is serialized into the frame."""
        state = _make_state()
        recorder = ReplayRecorder(state, deck_names=["Deck A"])

        action = _make_action()
        ai = _make_ai_decision()
        recorder.record_action(state, action, ai_decision=ai)

        frame = recorder.frames[1]
        assert frame.ai_decision is not None
        assert frame.ai_decision["action"] == "play_land"
        assert frame.ai_decision["reasoning"] == "Playing basic land for mana"

    def test_max_frames_enforced(self):
        """Recorder stops at 500 frames."""
        state = _make_state()
        recorder = ReplayRecorder(state, deck_names=["Deck A"])
        recorder._max_frames = 5  # Lower limit for test speed

        action = _make_action()
        for _ in range(10):
            recorder.record_action(state, action)

        # 1 initial + 4 action frames = 5 total (max)
        assert len(recorder.frames) == 5

    def test_to_replay_data(self):
        """to_replay_data() aggregates correctly."""
        state = _make_state(turn=1)
        recorder = ReplayRecorder(state, deck_names=["Deck A", "Deck B"])

        # Simulate turn progression
        state.turn = 2
        state.phase = Phase.COMBAT_BEGIN
        recorder.record_action(state, _make_action())

        state.turn = 3
        recorder.record_action(state, _make_action())

        data = recorder.to_replay_data(winner=0)

        assert isinstance(data, ReplayData)
        assert data.session_id == state.session_id
        assert data.deck_names == ["Deck A", "Deck B"]
        assert data.total_frames == 3
        assert data.total_turns == 3
        assert data.winner == 0

    def test_get_frame(self):
        """get_frame() returns correct frame or None."""
        state = _make_state()
        recorder = ReplayRecorder(state, deck_names=["Deck A"])

        assert recorder.get_frame(0) is not None
        assert recorder.get_frame(0).frame_id == 0
        assert recorder.get_frame(1) is None
        assert recorder.get_frame(-1) is None

    def test_restore_frame_returns_state_dict(self):
        """restore_frame() decompresses snapshot to dict."""
        state = _make_state(turn=5)
        state.players[0].life = 35
        recorder = ReplayRecorder(state, deck_names=["Deck A"])

        result = recorder.restore_frame(0)
        assert result is not None
        assert result["turn"] == 5
        assert result["players"][0]["life"] == 35

    def test_snapshot_roundtrip_integrity(self):
        """Frame snapshot correctly captures and restores game state changes."""
        state = _make_state(turn=1)
        state.players[0].life = 40

        # Add a card to hand
        card = CardInstance(name="Sol Ring", cmc=1)
        state.players[0].hand.append(card)

        recorder = ReplayRecorder(state, deck_names=["Test"])

        # Mutate state
        state.turn = 2
        state.players[0].life = 37
        state.players[0].hand.clear()
        state.players[0].battlefield.append(card)
        recorder.record_action(state, _make_action("cast", "Sol Ring"))

        # Frame 0 should have old state
        frame0_state = recorder.restore_frame(0)
        assert frame0_state["turn"] == 1
        assert frame0_state["players"][0]["life"] == 40
        assert len(frame0_state["players"][0]["hand"]) == 1

        # Frame 1 should have new state
        frame1_state = recorder.restore_frame(1)
        assert frame1_state["turn"] == 2
        assert frame1_state["players"][0]["life"] == 37
        assert len(frame1_state["players"][0]["hand"]) == 0
