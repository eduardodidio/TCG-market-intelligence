"""In-memory session manager for goldfish games.

Sessions live in a dict with TTL-based cleanup. No external dependencies.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from src.decks.game_state import GameState

# TTL for sessions (2 hours)
SESSION_TTL = 7200


class SessionManager:
    """Thread-safe in-memory session store for goldfish games."""

    def __init__(self):
        self._sessions: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def create(
        self, state: GameState, deck_cards: list[dict], commander_name: str | None = None
    ) -> str:
        """Store a new game session. Returns session_id."""
        with self._lock:
            self._sessions[state.session_id] = {
                "state": state,
                "deck_cards": deck_cards,
                "commander_name": commander_name,
                "created_at": time.time(),
                "last_access": time.time(),
            }
        return state.session_id

    def get(self, session_id: str) -> GameState | None:
        """Get a game state by session ID."""
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                return None
            entry["last_access"] = time.time()
            return entry["state"]

    def get_deck_data(self, session_id: str) -> tuple[list[dict], str | None] | None:
        """Get stored deck cards and commander name for a session."""
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                return None
            return entry["deck_cards"], entry["commander_name"]

    def delete(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def cleanup_expired(self):
        """Remove sessions older than TTL."""
        now = time.time()
        with self._lock:
            expired = [
                sid
                for sid, entry in self._sessions.items()
                if now - entry["last_access"] > SESSION_TTL
            ]
            for sid in expired:
                del self._sessions[sid]

    def active_count(self) -> int:
        with self._lock:
            return len(self._sessions)


# Singleton instance
goldfish_sessions = SessionManager()
