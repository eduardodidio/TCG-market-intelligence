"""Replay system — timeline snapshots for game review.

Records compressed game state at each action, allowing frame-by-frame
replay of completed (or in-progress) games.
"""

from __future__ import annotations

import json
import zlib
from dataclasses import dataclass, field

from src.decks.game_state import ActionRecord, GameState


@dataclass
class ReplayFrame:
    """A single point-in-time snapshot during a game."""

    frame_id: int
    turn: int
    phase: str
    active_player: int
    action: dict | None  # serialized ActionRecord
    ai_decision: dict | None  # serialized AIDecision
    state_snapshot: bytes  # zlib-compressed GameState snapshot


@dataclass
class ReplayData:
    """Complete replay of a game session."""

    session_id: str
    deck_names: list[str]
    total_frames: int
    total_turns: int
    winner: int | None
    frames: list[ReplayFrame] = field(default_factory=list)


class ReplayRecorder:
    """Records game state at each action for replay."""

    def __init__(self, state: GameState, deck_names: list[str]):
        self.session_id = state.session_id
        self.deck_names = list(deck_names)
        self.frames: list[ReplayFrame] = []
        self._max_frames = 500
        # Capture initial state as frame 0
        self._record(state, None, None)

    def record_action(
        self,
        state: GameState,
        action: ActionRecord,
        ai_decision: object | None = None,
    ):
        """Record a frame after an action is executed."""
        self._record(state, action, ai_decision)

    def _record(
        self,
        state: GameState,
        action: object | None,
        ai_decision: object | None,
    ):
        """Internal: compress snapshot, append frame, enforce max 500."""
        if len(self.frames) >= self._max_frames:
            return

        action_dict = None
        if action is not None and hasattr(action, "to_dict"):
            action_dict = action.to_dict()

        ai_dict = None
        if ai_decision is not None:
            if hasattr(ai_decision, "__dict__"):
                ai_dict = {k: v for k, v in ai_decision.__dict__.items() if not k.startswith("_")}

        self.frames.append(
            ReplayFrame(
                frame_id=len(self.frames),
                turn=state.turn,
                phase=state.phase.value,
                active_player=state.active_player,
                action=action_dict,
                ai_decision=ai_dict,
                state_snapshot=state.snapshot(),
            )
        )

    def to_replay_data(self, winner: int | None = None) -> ReplayData:
        """Build a ReplayData summary."""
        return ReplayData(
            session_id=self.session_id,
            deck_names=self.deck_names,
            total_frames=len(self.frames),
            total_turns=max((f.turn for f in self.frames), default=0),
            winner=winner,
            frames=self.frames,
        )

    def get_frame(self, frame_id: int) -> ReplayFrame | None:
        """Return a single frame by ID, or None if out of range."""
        if 0 <= frame_id < len(self.frames):
            return self.frames[frame_id]
        return None

    def restore_frame(self, frame_id: int) -> dict | None:
        """Decompress a frame's snapshot and return the state dict."""
        frame = self.get_frame(frame_id)
        if frame is None:
            return None
        return json.loads(zlib.decompress(frame.state_snapshot))
