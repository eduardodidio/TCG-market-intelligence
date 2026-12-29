"""Duel (arena) API endpoints — human vs AI games."""

from __future__ import annotations

import logging
import re
import threading
from typing import Any

from fastapi import APIRouter, Depends

from src.api.deps import get_db, require_auth_or_api_key
from src.api.error_codes import ErrorCode, api_error
from src.api.schemas.duel import (
    ActionLogExportSchema,
    AIvsAIRequest,
    AIvsAIResponse,
    AttachRequest,
    BugReportDetailSchema,
    BugReportRequest,
    BugReportSchema,
    CombatStateSchema,
    DeckMetaScoreSchema,
    DeckStatsSchema,
    DeclareAttackersRequest,
    DuelPlayerSchema,
    DuelStartRequest,
    DuelStartResponse,
    DuelStateSchema,
    DuelTurnResult,
    GameResultSchema,
    GameSummaryResponse,
    GameSummarySchema,
    KeyTurnSchema,
    LeaderboardEntrySchema,
    ManaPoolSchema,
    MatchupCellSchema,
    MatchupMatrixResponse,
    MatchupResultSchema,
    MetaReportResponse,
    MultiplayerResultSchema,
    MultiplayerStartRequest,
    PlayByPlayEntrySchema,
    PlayerGameStatsSchema,
    ReplayFrameResponse,
    ReplayMetaResponse,
    ReplaySummaryEntry,
    RespondOnStackRequest,
    StackItemSchema,
    StackStateSchema,
    TapForManaRequest,
    TournamentRequest,
    TournamentResponse,
    TournamentStandingSchema,
    WinRateTrendSchema,
)
from src.api.schemas.envelope import ApiResponse, success_response
from src.api.schemas.goldfish_interactive import (
    ActionRecordSchema,
    AIDecisionSchema,
    CardInstanceSchema,
    GoldfishActionRequest,
)
from src.database.repository import Repository
from src.decks.duel_engine import DuelState

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/duel", tags=["duel"])

# ---------------------------------------------------------------------------
# Duel session storage (parallel to goldfish_sessions)
# ---------------------------------------------------------------------------

_duel_sessions: dict[str, dict[str, Any]] = {}
_duel_lock = threading.Lock()

_CREATURE_RE = re.compile(r"\bCreature\b", re.IGNORECASE)

# Replay session storage (T08)
_replay_sessions: dict[str, Any] = {}  # sid -> ReplayRecorder

# Game summary storage (T09)
_summary_sessions: dict[str, Any] = {}  # sid -> GameSummary


def _store_duel(
    duel: DuelState,
    player_names: list[str] | None = None,
    deck_ids: list[int | None] | None = None,
) -> str:
    """Store a duel session, keyed by game.session_id."""
    sid = duel.game.session_id
    with _duel_lock:
        _duel_sessions[sid] = {
            "duel": duel,
            "player_names": player_names or ["Human", "AI"],
            "deck_ids": deck_ids or [None, None],
        }
    return sid


def _get_duel(sid: str) -> DuelState | None:
    with _duel_lock:
        entry = _duel_sessions.get(sid)
        return entry["duel"] if entry else None


def _get_duel_entry(sid: str) -> dict[str, Any] | None:
    with _duel_lock:
        return _duel_sessions.get(sid)


def _delete_duel(sid: str) -> bool:
    with _duel_lock:
        return _duel_sessions.pop(sid, None) is not None


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------


def _card_to_schema(card) -> CardInstanceSchema:
    return CardInstanceSchema(
        instance_id=card.instance_id,
        name=card.name,
        mana_cost=card.mana_cost,
        type_line=card.type_line,
        power=card.power,
        toughness=card.toughness,
        image_uri=card.image_uri,
        cmc=card.cmc,
        is_land=card.is_land,
        is_commander=card.is_commander,
        tapped=card.tapped,
        face_down=card.face_down,
        counters=card.counters,
        attached_to=card.attached_to,
        keywords=sorted(card.keywords) if hasattr(card, "keywords") else [],
    )


def _duel_state_schema(duel: DuelState, sid: str) -> DuelStateSchema:
    """Build DuelStateSchema — player 0 gets full hand, player 1 hand hidden."""
    game = duel.game
    players: list[DuelPlayerSchema] = []

    for idx, player in enumerate(game.players):
        if idx == 0:
            # Human — full view
            hand = [_card_to_schema(c) for c in player.hand]
            hand_count = len(player.hand)
        else:
            # Opponent — hand hidden
            hand = None
            hand_count = len(player.hand)

        players.append(
            DuelPlayerSchema(
                life=player.life,
                poison=player.poison,
                hand_count=hand_count,
                hand=hand,
                battlefield=[_card_to_schema(c) for c in player.battlefield],
                graveyard=[_card_to_schema(c) for c in player.graveyard],
                command_zone=[_card_to_schema(c) for c in player.command_zone],
                library_count=len(player.library),
            )
        )

    combat_schema = None
    if duel.combat is not None:
        combat_schema = CombatStateSchema(
            attackers=duel.combat.attackers,
            blockers=duel.combat.blockers,
            damage_dealt=duel.combat.damage_dealt,
        )

    # Last 20 action log entries
    log_entries = game.action_log[-20:]
    action_log = [
        ActionRecordSchema(
            action_type=a.action_type,
            player=a.player,
            card_name=a.card_name,
            card_id=a.card_id,
            source_zone=a.source_zone,
            target_zone=a.target_zone,
            details=a.details,
            turn=a.turn,
            phase=a.phase,
        )
        for a in log_entries
    ]

    # F217: Mana pool per player
    if duel.mana_enabled:
        for i, ps in enumerate(players):
            pool = game.players[i].mana_pool
            ps.mana_pool = ManaPoolSchema(**pool)

    # F217: Stack state
    stack_schema = None
    if duel.stack is not None:
        stack_items = [
            StackItemSchema(
                item_id=item.item_id,
                item_type=item.item_type.value,
                card_name=item.card_name,
                controller=item.controller,
                targets=item.targets,
                is_counterable=item.is_counterable,
                mana_cost_str=item.mana_cost_str,
                details=item.details,
            )
            for item in duel.stack.items
        ]
        stack_schema = StackStateSchema(
            items=stack_items,
            priority_player=duel.stack.priority_player,
            is_empty=duel.stack.is_empty(),
        )

    return DuelStateSchema(
        session_id=sid,
        turn=game.turn,
        active_player=game.active_player,
        phase=game.phase.value,
        game_over=duel.game_over,
        winner=duel.winner,
        players=players,
        combat=combat_schema,
        action_log=action_log,
        stack=stack_schema,
        mana_enabled=duel.mana_enabled,
    )


# ---------------------------------------------------------------------------
# Game history helpers (T05)
# ---------------------------------------------------------------------------


def _determine_kill_method(duel: DuelState) -> str | None:
    """Determine how the game ended based on duel state."""
    if not duel.game_over or duel.winner is None:
        return None
    loser = 1 - duel.winner
    loser_state = duel.game.players[loser]
    if loser_state.life <= 0:
        for _cmd_key, dmg in loser_state.commander_damage.items():
            if dmg >= 21:
                return "commander_damage"
        return "combat_damage"
    if not loser_state.library and not loser_state.hand:
        return "decked"
    return "concede"


def _save_game_result(sid: str, user_id: int, repo: Repository) -> None:
    """Auto-save a game result for a finished duel session.

    Errors are logged but never propagated — the save is best-effort so
    it does not break the gameplay endpoint.
    """
    entry = _get_duel_entry(sid)
    if not entry:
        return
    duel: DuelState = entry["duel"]
    if not duel.game_over:
        return
    deck_ids = entry.get("deck_ids", [None, None])
    names = entry.get("player_names", ["Player 0", "Player 1"])
    try:
        repo.save_game_result(
            user_id=user_id,
            game_type="duel",
            deck_a_id=deck_ids[0] if deck_ids else None,
            deck_b_id=deck_ids[1] if len(deck_ids) > 1 else None,
            deck_a_name=names[0],
            deck_b_name=names[1] if len(names) > 1 else None,
            winner_idx=duel.winner,
            kill_method=_determine_kill_method(duel),
            total_turns=duel.game.turn,
        )
    except Exception:
        logger.warning("Failed to save game result for session %s", sid, exc_info=True)


# ---------------------------------------------------------------------------
# Static endpoints (MUST come before /{sid}/... routes)
# ---------------------------------------------------------------------------


@router.get("/history", response_model=ApiResponse[list[GameResultSchema]])
def get_game_history(
    game_type: str | None = None,
    deck_id: int | None = None,
    limit: int = 50,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """List game results for the current user."""
    rows = repo.get_game_results(
        user_id=user_id,
        game_type=game_type,
        deck_id=deck_id,
        limit=limit,
    )
    results = [
        GameResultSchema(
            id=r.id,
            game_type=r.game_type,
            deck_a_name=r.deck_a_name,
            deck_b_name=r.deck_b_name,
            winner_idx=r.winner_idx,
            kill_method=r.kill_method,
            total_turns=r.total_turns,
            difficulty=r.difficulty,
            played_at=r.played_at.isoformat() if r.played_at else "",
        )
        for r in rows
    ]
    return success_response(results)


@router.get("/leaderboard", response_model=ApiResponse[list[LeaderboardEntrySchema]])
def get_leaderboard(
    limit: int = 20,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Deck win-rate leaderboard."""
    entries = repo.get_deck_leaderboard(user_id=user_id, limit=limit)
    result = [
        LeaderboardEntrySchema(
            rank=idx + 1,
            deck_id=e["deck_id"],
            deck_name=e["deck_name"],
            wins=e["wins"],
            losses=e["losses"],
            win_rate=e["win_rate"],
        )
        for idx, e in enumerate(entries)
    ]
    return success_response(result)


@router.get("/deck/{deck_id}/stats", response_model=ApiResponse[DeckStatsSchema])
def get_deck_stats(
    deck_id: int,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Per-deck win/loss/rate stats."""
    rates = repo.get_deck_win_rates(user_id=user_id)
    for entry in rates:
        if entry["deck_id"] == deck_id:
            return success_response(
                DeckStatsSchema(
                    deck_id=entry["deck_id"],
                    deck_name=entry["deck_name"],
                    wins=entry["wins"],
                    losses=entry["losses"],
                    win_rate=entry["win_rate"],
                    games_played=entry["total"],
                )
            )
    # No games found for this deck — return zeroes
    return success_response(
        DeckStatsSchema(
            deck_id=deck_id,
            deck_name=f"Deck {deck_id}",
            wins=0,
            losses=0,
            win_rate=0.0,
            games_played=0,
        )
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/start", response_model=ApiResponse[DuelStartResponse])
def start_duel(
    req: DuelStartRequest,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Start a new duel session (human vs AI)."""
    from src.decks.duel_engine import initialize_duel
    from src.decks.parser import parse_deck_text

    # Load deck A (human) from DB
    deck_a_row = repo.get_deck(req.deck_id_a)
    if not deck_a_row:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Deck A not found")

    cards_a = _load_deck_cards(repo, req.deck_id_a)
    if not cards_a:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Deck A is empty")

    commander_a = _detect_commander(cards_a)
    player_a_name = deck_a_row.name or "Human"

    # Load deck B (AI) from DB or text
    player_b_name = "AI"
    commander_b: str | None = None

    if req.deck_id_b is not None:
        deck_b_row = repo.get_deck(req.deck_id_b)
        if not deck_b_row:
            raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Deck B not found")
        cards_b = _load_deck_cards(repo, req.deck_id_b)
        if not cards_b:
            raise api_error(400, ErrorCode.VALIDATION_ERROR, "Deck B is empty")
        commander_b = _detect_commander(cards_b)
        player_b_name = deck_b_row.name or "AI"
    elif req.deck_text_b:
        parsed = parse_deck_text(req.deck_text_b)
        cards_b = _enrich_cards(repo, parsed)
        if not cards_b:
            raise api_error(400, ErrorCode.VALIDATION_ERROR, "Deck B text is empty")
        commander_b = _detect_commander(cards_b)
    else:
        raise api_error(
            400, ErrorCode.VALIDATION_ERROR, "Provide deck_id_b or deck_text_b for AI deck"
        )

    duel = initialize_duel(
        cards_a,
        cards_b,
        commander_a,
        commander_b,
        enable_stack=req.enable_stack,
        enable_mana=req.enable_mana,
    )
    player_names = [player_a_name, player_b_name]
    deck_ids = [req.deck_id_a, req.deck_id_b if req.deck_id_b else None]
    sid = _store_duel(duel, player_names, deck_ids=deck_ids)

    # Start replay recording (T08)
    from src.decks.replay import ReplayRecorder

    _replay_sessions[sid] = ReplayRecorder(duel.game, player_names)

    return success_response(
        DuelStartResponse(
            session_id=sid,
            state=_duel_state_schema(duel, sid),
            player_names=player_names,
        )
    )


@router.post("/{sid}/action", response_model=ApiResponse[DuelStateSchema])
def duel_action(
    sid: str,
    req: GoldfishActionRequest,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Execute a human player action (play_land, cast, tap, move)."""
    from src.decks import game_actions

    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")

    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    if duel.game.active_player != 0:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Not your turn (AI is active)")

    game = duel.game
    action = req.action
    success = True

    if action == "play_land":
        if not req.card_id:
            raise api_error(400, ErrorCode.VALIDATION_ERROR, "card_id required")
        success = game_actions.play_land(game, req.card_id, player_idx=0)
    elif action == "cast":
        if not req.card_id:
            raise api_error(400, ErrorCode.VALIDATION_ERROR, "card_id required")
        from_zone = req.target_zone if req.target_zone in ("hand", "command_zone") else "hand"
        success = game_actions.cast_spell(game, req.card_id, player_idx=0, from_zone=from_zone)
    elif action == "tap":
        if not req.card_id:
            raise api_error(400, ErrorCode.VALIDATION_ERROR, "card_id required")
        success = game_actions.tap_card(game, req.card_id, player_idx=0)
    elif action == "move":
        if not req.card_id or not req.target_zone:
            raise api_error(400, ErrorCode.VALIDATION_ERROR, "card_id and target_zone required")
        success = game_actions.move_card(game, req.card_id, req.target_zone, player_idx=0)
    else:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, f"Unknown duel action: {action}")

    if not success:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Action failed")

    # Record replay frame (T08)
    recorder = _replay_sessions.get(sid)
    if recorder and game.action_log:
        recorder.record_action(game, game.action_log[-1])

    return success_response(_duel_state_schema(duel, sid))


@router.post("/{sid}/declare-attackers", response_model=ApiResponse[DuelStateSchema])
def declare_attackers_endpoint(
    sid: str,
    req: DeclareAttackersRequest,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Declare human attackers; AI auto-blocks if defending."""
    from src.decks.ai_player import AIPlayer
    from src.decks.duel_engine import declare_attackers, declare_blockers

    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")

    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    if duel.game.active_player != 0:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Not your turn")

    try:
        declare_attackers(duel, req.attacker_ids)
    except ValueError as exc:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, str(exc))

    # AI auto-blocks if there are attackers
    if req.attacker_ids:
        ai = AIPlayer(difficulty="basic")
        blocker_assignments = ai.plan_blocks(duel.game, player_idx=1, attacker_ids=req.attacker_ids)
        if blocker_assignments:
            try:
                declare_blockers(duel, blocker_assignments)
            except ValueError:
                pass  # AI gave invalid blocks — skip

    return success_response(_duel_state_schema(duel, sid))


@router.post("/{sid}/resolve-combat", response_model=ApiResponse[DuelStateSchema])
def resolve_combat_endpoint(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Resolve combat damage."""
    from src.decks.duel_engine import resolve_combat

    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")

    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    if duel.combat is None:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "No combat to resolve")

    try:
        resolve_combat(duel)
    except ValueError as exc:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, str(exc))

    return success_response(_duel_state_schema(duel, sid))


@router.post("/{sid}/end-turn", response_model=ApiResponse[DuelTurnResult])
def end_turn_endpoint(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """End human turn, run full AI turn, return to human."""
    from src.decks.ai_player import AIPlayer
    from src.decks.duel_engine import (
        advance_turn,
        check_win_condition,
        declare_attackers,
        resolve_combat,
    )

    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")

    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    if duel.game.active_player != 0:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Not your turn")

    # --- Advance to AI turn ---
    advance_turn(duel)  # active_player becomes 1

    ai = AIPlayer(difficulty="basic")
    ai_decisions_raw = ai.execute_duel_turn(duel.game, player_idx=1)

    # Convert AI decisions to schema
    ai_decisions = [
        AIDecisionSchema(
            action=d.action,
            card_id=d.card_id,
            card_name=d.card_name,
            target_zone=d.target_zone,
            reasoning=d.reasoning,
            priority=d.priority,
        )
        for d in ai_decisions_raw
    ]

    combat_results: list[str] = []

    if not duel.game_over:
        # AI declares attackers (extract attack decisions)
        attack_ids = [d.card_id for d in ai_decisions_raw if d.action == "attack" and d.card_id]

        if attack_ids:
            try:
                declare_attackers(duel, attack_ids)

                # In v1, human doesn't block — just take the damage
                # (no blocking UI yet — auto-resolve with no blockers)
                resolve_combat(duel)

                # Collect combat log entries for this turn
                for record in duel.game.action_log[-20:]:
                    if record.action_type == "combat_damage" and record.turn == duel.game.turn:
                        combat_results.append(record.details)
            except ValueError:
                pass  # Invalid attackers — skip combat

    # Record AI turn as a single replay frame (T08)
    recorder = _replay_sessions.get(sid)
    if recorder and duel.game.action_log:
        # Record one frame for the entire AI turn with the last action as reference
        from src.decks.game_state import ActionRecord

        ai_summary = ActionRecord(
            action_type="ai_turn",
            player=1,
            turn=duel.game.turn,
            phase=duel.game.phase.value,
            details=f"AI played {len(ai_decisions_raw)} actions, "
            f"{len(combat_results)} combat results",
        )
        # Use the first AI decision as the reasoning reference
        first_decision = ai_decisions_raw[0] if ai_decisions_raw else None
        recorder.record_action(duel.game, ai_summary, first_decision)

    # Check win condition after AI turn
    check_win_condition(duel)

    if duel.game_over:
        _save_game_result(sid, user_id, repo)
    else:
        # Advance back to human turn
        advance_turn(duel)  # active_player becomes 0

    return success_response(
        DuelTurnResult(
            ai_decisions=ai_decisions,
            combat_results=combat_results,
            state=_duel_state_schema(duel, sid),
        )
    )


@router.get("/{sid}/state", response_model=ApiResponse[DuelStateSchema])
def get_duel_state(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Get current duel state (opponent hand hidden)."""
    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")

    return success_response(_duel_state_schema(duel, sid))


@router.post("/{sid}/concede", response_model=ApiResponse[DuelStateSchema])
def concede_duel(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Concede the game — opponent wins."""
    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")

    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    duel.game_over = True
    duel.winner = 1  # AI wins
    duel.game.game_over = True
    duel.game.winner = 1

    from src.decks.game_actions import _log

    _log(duel.game, "concede", player=0, details="Player 0 concedes — Player 1 wins!")

    _save_game_result(sid, user_id, repo)

    return success_response(_duel_state_schema(duel, sid))


# ---------------------------------------------------------------------------
# F217: Mana / Stack / Attach endpoints
# ---------------------------------------------------------------------------


@router.post("/{sid}/tap-mana", response_model=ApiResponse[DuelStateSchema])
def tap_mana_endpoint(
    sid: str,
    req: TapForManaRequest,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Tap a land to produce mana (mana ability - immediate)."""
    from src.decks.game_actions import tap_for_mana

    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")
    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    color = tap_for_mana(duel.game, req.card_id, duel.game.active_player, req.color_choice)
    if color is None:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Could not tap card for mana")

    return success_response(_duel_state_schema(duel, sid))


@router.post("/{sid}/respond", response_model=ApiResponse[DuelStateSchema])
def respond_on_stack_endpoint(
    sid: str,
    req: RespondOnStackRequest,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Cast an instant-speed spell in response."""
    from src.decks.duel_engine import respond_with_instant

    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")
    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    respond_with_instant(duel, req.card_id, duel.game.active_player, req.targets or None)
    return success_response(_duel_state_schema(duel, sid))


@router.post("/{sid}/pass-priority", response_model=ApiResponse[DuelStateSchema])
def pass_priority_endpoint(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Pass priority. If all pass, top stack item resolves."""
    from src.decks.duel_engine import pass_priority_action

    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")
    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    pass_priority_action(duel, duel.game.active_player)
    return success_response(_duel_state_schema(duel, sid))


@router.post("/{sid}/attach", response_model=ApiResponse[dict])
def attach_permanent_endpoint(
    sid: str,
    req: AttachRequest,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Attach equipment or aura to target."""
    from src.decks.duel_engine import attach_aura, attach_equipment

    duel = _get_duel(sid)
    if duel is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Duel session not found")
    if duel.game_over:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is already over")

    # Try equipment first, then aura
    result = attach_equipment(duel, req.source_id, req.target_id, duel.game.active_player)
    if not result:
        result = attach_aura(duel, req.source_id, req.target_id, duel.game.active_player)

    return success_response({"attached": result, "state": _duel_state_schema(duel, sid)})


# ---------------------------------------------------------------------------
# AI vs AI endpoint (T06)
# ---------------------------------------------------------------------------


@router.post("/ai-vs-ai", response_model=ApiResponse[AIvsAIResponse])
def ai_vs_ai(
    req: AIvsAIRequest,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Run a complete AI vs AI duel and return play-by-play results."""
    from src.decks.arena import generate_play_by_play, generate_summary, run_ai_duel

    # Load deck A
    deck_a_row = repo.get_deck(req.deck_id_a)
    if not deck_a_row:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Deck A not found")
    cards_a = _load_deck_cards(repo, req.deck_id_a)
    if not cards_a:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Deck A is empty")
    commander_a = _detect_commander(cards_a)
    name_a = deck_a_row.name or "Deck A"

    # Load deck B
    deck_b_row = repo.get_deck(req.deck_id_b)
    if not deck_b_row:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Deck B not found")
    cards_b = _load_deck_cards(repo, req.deck_id_b)
    if not cards_b:
        raise api_error(400, ErrorCode.VALIDATION_ERROR, "Deck B is empty")
    commander_b = _detect_commander(cards_b)
    name_b = deck_b_row.name or "Deck B"

    # Run the duel
    result = run_ai_duel(
        deck_a=cards_a,
        deck_b=cards_b,
        commander_a=commander_a,
        commander_b=commander_b,
        max_turns=req.max_turns,
        difficulty=req.difficulty,
    )

    # Generate play-by-play
    deck_names = [name_a, name_b]
    play_by_play = generate_play_by_play(result.turn_plans, deck_names)

    # Convert to schema
    pbp_schemas = [
        PlayByPlayEntrySchema(
            turn=entry.turn,
            player=entry.player,
            player_name=entry.player_name,
            phase=entry.phase,
            description=entry.description,
            decisions=[
                AIDecisionSchema(
                    action=d.action,
                    card_id=d.card_id,
                    card_name=d.card_name,
                    target_zone=d.target_zone,
                    reasoning=d.reasoning,
                    priority=d.priority,
                )
                for d in entry.decisions
            ],
        )
        for entry in play_by_play
    ]

    # Generate and store game summary (T09)
    summary = generate_summary(result, deck_names)
    # Use a synthetic session ID from the result hash for retrieval
    import hashlib
    import time

    summary_sid = hashlib.md5(
        f"{name_a}:{name_b}:{result.turns}:{time.monotonic()}".encode()
    ).hexdigest()[:12]
    _summary_sessions[summary_sid] = summary

    winner_name = name_a if result.winner == 0 else name_b

    # Auto-save game result (T05)
    try:
        repo.save_game_result(
            user_id=user_id,
            game_type="ai_vs_ai",
            deck_a_id=req.deck_id_a,
            deck_b_id=req.deck_id_b,
            deck_a_name=name_a,
            deck_b_name=name_b,
            winner_idx=result.winner,
            kill_method=result.kill_method,
            total_turns=result.turns,
            difficulty=req.difficulty,
        )
    except Exception:
        logger.warning("Failed to save AI vs AI game result", exc_info=True)

    return success_response(
        AIvsAIResponse(
            winner=result.winner,
            winner_deck=winner_name,
            turns=result.turns,
            kill_method=result.kill_method,
            final_life=result.final_life,
            play_by_play=pbp_schemas,
        )
    )


# ---------------------------------------------------------------------------
# SSE Streaming AI vs AI endpoint (F221)
# ---------------------------------------------------------------------------


@router.post("/ai-vs-ai/stream")
def run_ai_vs_ai_stream(
    req: AIvsAIRequest,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Run AI vs AI duel with SSE streaming of play-by-play."""
    import json

    from starlette.responses import StreamingResponse

    from src.decks.ai_player import AIPlayer
    from src.decks.duel_engine import (
        advance_turn,
        check_win_condition,
        declare_attackers,
        declare_blockers,
        initialize_duel,
        resolve_combat,
    )

    # Load decks
    cards_a = _load_deck_cards(repo, req.deck_id_a)
    cards_b = _load_deck_cards(repo, req.deck_id_b)
    if not cards_a or not cards_b:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Deck not found or empty")

    commander_a = _detect_commander(cards_a)
    commander_b = _detect_commander(cards_b)

    deck_a_row = repo.get_deck(req.deck_id_a)
    deck_b_row = repo.get_deck(req.deck_id_b)
    name_a = deck_a_row.name if deck_a_row else "Deck A"
    name_b = deck_b_row.name if deck_b_row else "Deck B"

    def _sse(payload: dict) -> str:
        return f"data: {json.dumps(payload)}\n\n"

    def event_stream():
        import time as _time

        duel = initialize_duel(cards_a, cards_b, commander_a, commander_b)
        ai = AIPlayer(difficulty=req.difficulty)
        player_names = [name_a, name_b]
        max_half_turns = req.max_turns * 2

        DELAY = 0.6  # seconds between events for "slow" feel

        yield _sse(
            {
                "type": "start",
                "deck_names": player_names,
                "max_turns": req.max_turns,
                "difficulty": req.difficulty,
            }
        )
        _time.sleep(DELAY)

        # Emit opening hands
        for idx in range(2):
            hand = duel.game.players[idx].hand
            hand_names = [c.name for c in hand]
            yield _sse(
                {
                    "type": "hand",
                    "player": player_names[idx],
                    "cards": hand_names,
                    "count": len(hand_names),
                }
            )
        _time.sleep(DELAY)

        for _half_turn in range(max_half_turns):
            if duel.game_over:
                break

            active_idx = duel.game.active_player
            current_turn = duel.game.turn
            active_name = player_names[active_idx]

            # Turn start marker
            yield _sse(
                {
                    "type": "turn_start",
                    "turn": current_turn,
                    "player": active_name,
                    "hand_size": len(duel.game.players[active_idx].hand),
                    "board_size": len(duel.game.players[active_idx].battlefield),
                    "library_size": len(duel.game.players[active_idx].library),
                }
            )
            _time.sleep(DELAY * 0.5)

            decisions = ai.execute_duel_turn(duel.game, active_idx)

            # Stream each decision one by one
            for d in decisions:
                if d.action in ("play_land", "cast"):
                    yield _sse(
                        {
                            "type": "action",
                            "turn": current_turn,
                            "player": active_name,
                            "action": d.action,
                            "card": d.card_name,
                            "reasoning": d.reasoning,
                        }
                    )
                    _time.sleep(DELAY)

            # Combat
            attack_ids = [d.card_id for d in decisions if d.action == "attack" and d.card_id]
            if attack_ids and not duel.game_over:
                attackers_info = []
                for aid in attack_ids:
                    card = next(
                        (
                            c
                            for c in duel.game.players[active_idx].battlefield
                            if c.instance_id == aid
                        ),
                        None,
                    )
                    if card:
                        kw = sorted(card.keywords) if card.keywords else []
                        attackers_info.append(
                            {
                                "name": card.name,
                                "power": card.power,
                                "toughness": card.toughness,
                                "keywords": kw,
                            }
                        )

                yield _sse(
                    {
                        "type": "combat",
                        "turn": current_turn,
                        "player": active_name,
                        "attackers": attackers_info,
                    }
                )
                _time.sleep(DELAY)

                try:
                    declare_attackers(duel, attack_ids)
                    defending_idx = 1 - active_idx
                    defending_name = player_names[defending_idx]
                    blocker_assignments = ai.plan_blocks(duel.game, defending_idx, attack_ids)

                    # Emit blocker info
                    if blocker_assignments:
                        blockers_info = []
                        for atk_id, blk_ids in blocker_assignments.items():
                            atk_card = next(
                                (
                                    c
                                    for c in duel.game.players[active_idx].battlefield
                                    if c.instance_id == atk_id
                                ),
                                None,
                            )
                            blk_names = []
                            for bid in blk_ids:
                                blk = next(
                                    (
                                        c
                                        for c in duel.game.players[defending_idx].battlefield
                                        if c.instance_id == bid
                                    ),
                                    None,
                                )
                                if blk:
                                    blk_names.append(f"{blk.name} ({blk.power}/{blk.toughness})")
                            if atk_card and blk_names:
                                atk_label = (
                                    f"{atk_card.name}" f" ({atk_card.power}/{atk_card.toughness})"
                                )
                                blockers_info.append(
                                    {
                                        "attacker": atk_label,
                                        "blockers": blk_names,
                                    }
                                )

                        if blockers_info:
                            yield _sse(
                                {
                                    "type": "blocks",
                                    "turn": current_turn,
                                    "player": defending_name,
                                    "assignments": blockers_info,
                                }
                            )
                            _time.sleep(DELAY)

                        try:
                            declare_blockers(duel, blocker_assignments)
                        except ValueError:
                            pass

                    # Life before combat
                    life_before = [p.life for p in duel.game.players]
                    resolve_combat(duel)
                    life_after = [p.life for p in duel.game.players]

                    # Only emit life_update if life actually changed
                    if life_before != life_after:
                        dmg_a = life_before[0] - life_after[0]
                        dmg_b = life_before[1] - life_after[1]
                        yield _sse(
                            {
                                "type": "life_update",
                                "turn": current_turn,
                                "life": {
                                    player_names[0]: life_after[0],
                                    player_names[1]: life_after[1],
                                },
                                "damage": {
                                    player_names[0]: dmg_a,
                                    player_names[1]: dmg_b,
                                },
                            }
                        )
                        _time.sleep(DELAY)
                except ValueError:
                    pass

            check_win_condition(duel)
            if duel.game_over:
                break

            active_player = duel.game.players[active_idx]
            if not active_player.library and not active_player.hand:
                duel.game_over = True
                duel.winner = 1 - active_idx
                break

            advance_turn(duel)

        # Final result
        winner_idx = duel.winner if duel.winner is not None else 0
        winner_name = player_names[winner_idx]
        final_life = [p.life for p in duel.game.players]

        yield _sse(
            {
                "type": "end",
                "winner": winner_name,
                "winner_idx": winner_idx,
                "turns": duel.game.turn,
                "final_life": final_life,
                "kill_method": "combat_damage",
            }
        )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# Tournament endpoint (T07)
# ---------------------------------------------------------------------------


@router.post("/tournament", response_model=ApiResponse[TournamentResponse])
def run_tournament_endpoint(
    req: TournamentRequest,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Run a round-robin tournament between 2-4 decks."""
    from src.decks.tournament import run_tournament

    # Load all decks
    deck_dicts: list[dict] = []
    for deck_id in req.deck_ids:
        deck_row = repo.get_deck(deck_id)
        if not deck_row:
            raise api_error(
                404,
                ErrorCode.RESOURCE_NOT_FOUND,
                f"Deck {deck_id} not found",
            )
        cards = _load_deck_cards(repo, deck_id)
        if not cards:
            raise api_error(
                400,
                ErrorCode.VALIDATION_ERROR,
                f"Deck {deck_id} is empty",
            )
        commander = _detect_commander(cards)
        deck_dicts.append(
            {
                "cards": cards,
                "commander_name": commander,
                "deck_name": deck_row.name or f"Deck {deck_id}",
            }
        )

    result = run_tournament(
        decks=deck_dicts,
        games_per_matchup=req.games_per_matchup,
        max_turns=req.max_turns,
    )

    # Auto-save per-matchup results (T05)
    try:
        for m in result.matchups:
            deck_a_id = req.deck_ids[m.deck_a_idx]
            deck_b_id = req.deck_ids[m.deck_b_idx]
            name_a = result.deck_names[m.deck_a_idx]
            name_b = result.deck_names[m.deck_b_idx]
            # Save one result per game in the matchup
            for _g in range(m.wins_a):
                repo.save_game_result(
                    user_id=user_id,
                    game_type="tournament",
                    deck_a_id=deck_a_id,
                    deck_b_id=deck_b_id,
                    deck_a_name=name_a,
                    deck_b_name=name_b,
                    winner_idx=0,
                    kill_method=None,
                    total_turns=round(m.avg_turns),
                )
            for _g in range(m.wins_b):
                repo.save_game_result(
                    user_id=user_id,
                    game_type="tournament",
                    deck_a_id=deck_a_id,
                    deck_b_id=deck_b_id,
                    deck_a_name=name_a,
                    deck_b_name=name_b,
                    winner_idx=1,
                    kill_method=None,
                    total_turns=round(m.avg_turns),
                )
            # Draws (games with no winner)
            draws = m.games_played - m.wins_a - m.wins_b
            for _g in range(draws):
                repo.save_game_result(
                    user_id=user_id,
                    game_type="tournament",
                    deck_a_id=deck_a_id,
                    deck_b_id=deck_b_id,
                    deck_a_name=name_a,
                    deck_b_name=name_b,
                    winner_idx=None,
                    kill_method=None,
                    total_turns=round(m.avg_turns),
                )
    except Exception:
        logger.warning("Failed to save tournament game results", exc_info=True)

    return success_response(
        TournamentResponse(
            deck_names=result.deck_names,
            matchups=[
                MatchupResultSchema(
                    deck_a_idx=m.deck_a_idx,
                    deck_b_idx=m.deck_b_idx,
                    wins_a=m.wins_a,
                    wins_b=m.wins_b,
                    games_played=m.games_played,
                    avg_turns=m.avg_turns,
                )
                for m in result.matchups
            ],
            standings=[
                TournamentStandingSchema(
                    deck_idx=s.deck_idx,
                    deck_name=s.deck_name,
                    wins=s.wins,
                    losses=s.losses,
                    win_rate=s.win_rate,
                    avg_kill_turn=s.avg_kill_turn,
                )
                for s in result.standings
            ],
            total_games=result.total_games,
        )
    )


# ---------------------------------------------------------------------------
# Replay endpoints (T08)
# ---------------------------------------------------------------------------


@router.get("/{sid}/replay", response_model=ApiResponse[ReplayMetaResponse])
def get_replay_meta(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Replay metadata — total frames, turns, deck names, winner."""
    from src.decks.replay import ReplayRecorder

    recorder: ReplayRecorder | None = _replay_sessions.get(sid)
    if recorder is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Replay not found for this session")

    duel = _get_duel(sid)
    winner = duel.winner if duel else None

    data = recorder.to_replay_data(winner=winner)
    return success_response(
        ReplayMetaResponse(
            session_id=data.session_id,
            total_frames=data.total_frames,
            total_turns=data.total_turns,
            deck_names=data.deck_names,
            winner=data.winner,
        )
    )


@router.get("/{sid}/replay/summary", response_model=ApiResponse[list[ReplaySummaryEntry]])
def get_replay_summary(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Turn-by-turn summary (actions only, no full state)."""
    from src.decks.replay import ReplayRecorder

    recorder: ReplayRecorder | None = _replay_sessions.get(sid)
    if recorder is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Replay not found for this session")

    entries = []
    for frame in recorder.frames:
        action = frame.action
        entries.append(
            ReplaySummaryEntry(
                frame_id=frame.frame_id,
                turn=frame.turn,
                phase=frame.phase,
                action_type=action.get("action_type") if action else None,
                card_name=action.get("card_name") if action else None,
                description=action.get("details") if action else None,
            )
        )
    return success_response(entries)


@router.get("/{sid}/replay/{frame_id}", response_model=ApiResponse[ReplayFrameResponse])
def get_replay_frame(
    sid: str,
    frame_id: int,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Single replay frame — decompressed state + action + AI reasoning."""
    from src.decks.replay import ReplayRecorder

    recorder: ReplayRecorder | None = _replay_sessions.get(sid)
    if recorder is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Replay not found for this session")

    frame = recorder.get_frame(frame_id)
    if frame is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, f"Frame {frame_id} not found")

    state_dict = recorder.restore_frame(frame_id)

    return success_response(
        ReplayFrameResponse(
            frame_id=frame.frame_id,
            turn=frame.turn,
            phase=frame.phase,
            active_player=frame.active_player,
            action=frame.action,
            ai_decision=frame.ai_decision,
            state=state_dict,
        )
    )


# ---------------------------------------------------------------------------
# Game summary endpoint (T09)
# ---------------------------------------------------------------------------


@router.get("/{sid}/summary", response_model=ApiResponse[GameSummaryResponse])
def get_game_summary(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Get post-game summary with stats, key turns, and tempo analysis."""
    from src.decks.arena import GameSummary

    # Check pre-computed summary first (ai-vs-ai stores them)
    summary: GameSummary | None = _summary_sessions.get(sid)

    if summary is None:
        # Try to generate from duel session
        entry = _get_duel_entry(sid)
        if entry is None:
            raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Session not found")

        duel: DuelState = entry["duel"]
        if not duel.game_over:
            raise api_error(400, ErrorCode.VALIDATION_ERROR, "Game is not over yet")

        from src.decks.arena import DuelResult, generate_summary

        player_names = entry.get("player_names", ["Player 0", "Player 1"])
        action_log = [rec.to_dict() for rec in duel.game.action_log]

        # Build a DuelResult from the duel state
        winner = duel.winner if duel.winner is not None else 0
        loser = 1 - winner
        loser_state = duel.game.players[loser]
        if loser_state.life <= 0:
            for _cmd_key, dmg in loser_state.commander_damage.items():
                if dmg >= 21:
                    kill_method = "commander_damage"
                    break
            else:
                kill_method = "combat_damage"
        elif not loser_state.library and not loser_state.hand:
            kill_method = "decked"
        else:
            kill_method = "combat_damage"

        duel_result = DuelResult(
            winner=winner,
            turns=duel.game.turn,
            final_life=[p.life for p in duel.game.players],
            kill_method=kill_method,
            action_log=action_log,
            turn_plans=[],  # turn plans not tracked for interactive duels
        )

        summary = generate_summary(duel_result, player_names)
        _summary_sessions[sid] = summary

    # Serialize
    schema = GameSummarySchema(
        winner=summary.winner,
        winner_deck=summary.winner_deck,
        total_turns=summary.total_turns,
        kill_method=summary.kill_method,
        player_stats=[
            PlayerGameStatsSchema(
                deck_name=ps.deck_name,
                total_spells_cast=ps.total_spells_cast,
                total_lands_played=ps.total_lands_played,
                total_damage_dealt=ps.total_damage_dealt,
                total_damage_taken=ps.total_damage_taken,
                creatures_played=ps.creatures_played,
                creatures_lost=ps.creatures_lost,
                removal_used=ps.removal_used,
                ramp_played=ps.ramp_played,
                commander_casts=ps.commander_casts,
                mana_efficiency=ps.mana_efficiency,
            )
            for ps in summary.player_stats
        ],
        key_turns=[
            KeyTurnSchema(
                turn=kt.turn,
                player=kt.player,
                description=kt.description,
                impact=kt.impact,
                board_shift=kt.board_shift,
            )
            for kt in summary.key_turns
        ],
        tempo_advantage=summary.tempo_advantage,
    )

    return success_response(GameSummaryResponse(summary=schema))


# ---------------------------------------------------------------------------
# Multiplayer endpoint (F216 T09)
# ---------------------------------------------------------------------------


@router.post(
    "/multiplayer",
    response_model=ApiResponse[MultiplayerResultSchema],
)
def run_multiplayer(
    req: MultiplayerStartRequest,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Run a 3-4 player AI FFA game."""
    from src.decks.arena import generate_play_by_play
    from src.decks.multiplayer_engine import run_ai_multiplayer

    decks_data: list[list[dict]] = []
    commanders: list[str | None] = []
    deck_names: list[str] = []

    for deck_id in req.deck_ids:
        deck_row = repo.get_deck(deck_id)
        if not deck_row:
            raise api_error(
                404,
                ErrorCode.RESOURCE_NOT_FOUND,
                f"Deck {deck_id} not found",
            )
        cards = _load_deck_cards(repo, deck_id)
        if not cards:
            raise api_error(
                400,
                ErrorCode.VALIDATION_ERROR,
                f"Deck {deck_id} is empty",
            )
        decks_data.append(cards)
        commanders.append(_detect_commander(cards))
        deck_names.append(deck_row.name or f"Deck {deck_id}")

    result = run_ai_multiplayer(
        decks=decks_data,
        commanders=commanders,
        max_turns=req.max_turns,
        difficulty=req.difficulty,
    )

    # Generate play-by-play from turn plans
    pbp = generate_play_by_play(result.turn_plans, deck_names)
    pbp_schemas = [
        PlayByPlayEntrySchema(
            turn=e.turn,
            player=e.player,
            player_name=e.player_name,
            phase=e.phase,
            description=e.description,
            decisions=[
                AIDecisionSchema(
                    action=d.action,
                    card_id=d.card_id,
                    card_name=d.card_name,
                    target_zone=d.target_zone,
                    reasoning=d.reasoning,
                    priority=d.priority,
                )
                for d in e.decisions
            ],
        )
        for e in pbp
    ]

    winner_name = deck_names[result.winner] if 0 <= result.winner < len(deck_names) else "Unknown"

    # Auto-save game result
    try:
        for i in range(len(deck_names)):
            if i == result.winner:
                continue
            repo.save_game_result(
                user_id=user_id,
                game_type="multiplayer",
                deck_a_id=req.deck_ids[result.winner],
                deck_b_id=req.deck_ids[i],
                deck_a_name=deck_names[result.winner],
                deck_b_name=deck_names[i],
                winner_idx=0,
                kill_method=result.kill_methods[i],
                total_turns=result.total_turns,
                difficulty=req.difficulty,
            )
    except Exception:
        logger.warning(
            "Failed to save multiplayer results",
            exc_info=True,
        )

    return success_response(
        MultiplayerResultSchema(
            winner=result.winner,
            winner_deck=winner_name,
            num_players=result.num_players,
            total_turns=result.total_turns,
            elimination_order=result.elimination_order,
            final_life=result.final_life,
            kill_methods=result.kill_methods,
            play_by_play=pbp_schemas,
        )
    )


# ---------------------------------------------------------------------------
# Matchup analytics endpoints (F216 T09)
# ---------------------------------------------------------------------------


@router.get(
    "/matchups",
    response_model=ApiResponse[MatchupMatrixResponse],
)
def get_matchup_matrix(
    min_games: int = 2,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Deck-vs-deck matchup matrix with meta scores."""
    from src.decks.matchup_analyzer import build_matchup_matrix

    rows = repo.get_game_results(user_id=user_id, limit=5000)
    matrix = build_matchup_matrix(rows, min_games=min_games)

    return success_response(
        MatchupMatrixResponse(
            deck_names=matrix.deck_names,
            cells=[
                MatchupCellSchema(
                    deck_a_name=c.deck_a_name,
                    deck_b_name=c.deck_b_name,
                    wins_a=c.wins_a,
                    wins_b=c.wins_b,
                    games=c.games,
                    win_rate_a=c.win_rate_a,
                )
                for c in matrix.cells
            ],
            meta_scores=[
                DeckMetaScoreSchema(
                    deck_name=s.deck_name,
                    deck_id=s.deck_id,
                    total_wins=s.total_wins,
                    total_losses=s.total_losses,
                    total_games=s.total_games,
                    win_rate=s.win_rate,
                    unique_opponents_beaten=s.unique_opponents_beaten,
                    meta_score=s.meta_score,
                )
                for s in matrix.meta_scores
            ],
        )
    )


@router.get(
    "/meta-report",
    response_model=ApiResponse[MetaReportResponse],
)
def get_meta_report_endpoint(
    min_games: int = 3,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Meta positioning report — decks ranked by meta_score."""
    from src.decks.matchup_analyzer import get_meta_report

    rows = repo.get_game_results(user_id=user_id, limit=5000)
    scores = get_meta_report(rows, min_games=min_games)

    return success_response(
        MetaReportResponse(
            meta_scores=[
                DeckMetaScoreSchema(
                    deck_name=s.deck_name,
                    deck_id=s.deck_id,
                    total_wins=s.total_wins,
                    total_losses=s.total_losses,
                    total_games=s.total_games,
                    win_rate=s.win_rate,
                    unique_opponents_beaten=s.unique_opponents_beaten,
                    meta_score=s.meta_score,
                )
                for s in scores
            ],
        )
    )


@router.get(
    "/matchups/{deck_name}/trend",
    response_model=ApiResponse[WinRateTrendSchema],
)
def get_matchup_trend(
    deck_name: str,
    period_days: int = 7,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Win rate trend over time for a specific deck."""
    from src.decks.matchup_analyzer import calculate_win_rate_trends

    rows = repo.get_game_results(user_id=user_id, limit=5000)
    trend = calculate_win_rate_trends(
        rows,
        deck_name=deck_name,
        period_days=period_days,
    )

    return success_response(
        WinRateTrendSchema(
            deck_name=trend.deck_name,
            periods=trend.periods,
            win_rates=trend.win_rates,
            game_counts=trend.game_counts,
        )
    )


# ---------------------------------------------------------------------------
# F219: Action Log Export + Bug Reporting
# ---------------------------------------------------------------------------


@router.get("/{sid}/action-log", response_model=ApiResponse[ActionLogExportSchema])
def get_full_action_log(
    sid: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Get the FULL action log for a session (not truncated to 20)."""
    entry = _get_duel_entry(sid)
    if entry is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Session not found")

    duel: DuelState = entry["duel"]
    player_names = entry.get("player_names", ["Player 0", "Player 1"])

    actions = []
    for rec in duel.game.action_log:
        actions.append(
            ActionRecordSchema(
                action_type=rec.action_type,
                player=rec.player,
                card_name=rec.card_name,
                card_id=rec.card_id,
                source_zone=rec.source_zone,
                target_zone=rec.target_zone,
                details=rec.details,
                turn=rec.turn,
                phase=rec.phase,
            )
        )

    return success_response(
        ActionLogExportSchema(
            session_id=sid,
            game_type="duel",
            deck_names=player_names,
            total_actions=len(actions),
            actions=actions,
        )
    )


@router.post("/{sid}/bug-report", response_model=ApiResponse[BugReportSchema])
def submit_bug_report(
    sid: str,
    req: BugReportRequest,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Submit a bug report for a game session. Persists the action log snapshot."""
    import json

    entry = _get_duel_entry(sid)
    if entry is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Session not found")

    duel: DuelState = entry["duel"]
    player_names = entry.get("player_names", ["Player 0", "Player 1"])

    action_log_data = [rec.to_dict() for rec in duel.game.action_log]

    row = repo.save_bug_report(
        user_id=user_id,
        session_id=sid,
        game_type="duel",
        description=req.description,
        step_index=req.step_index,
        step_description=req.step_description,
        action_log_snapshot=json.dumps(action_log_data),
        deck_a_name=player_names[0] if len(player_names) > 0 else None,
        deck_b_name=player_names[1] if len(player_names) > 1 else None,
    )

    return success_response(
        BugReportSchema(
            id=row.id,
            session_id=row.session_id,
            game_type=row.game_type,
            description=row.description,
            step_index=row.step_index,
            step_description=row.step_description,
            deck_a_name=row.deck_a_name,
            deck_b_name=row.deck_b_name,
            status=row.status,
            created_at=row.created_at.isoformat(),
            action_count=len(action_log_data),
        )
    )


@router.get("/admin/bug-reports", response_model=ApiResponse[list[BugReportSchema]])
def list_bug_reports(
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """List bug reports (admin). Filter by status: open, investigating, resolved, wont_fix."""
    import json

    rows = repo.get_bug_reports(status=status, limit=limit, offset=offset)
    result = []
    for row in rows:
        log_data = json.loads(row.action_log_snapshot) if row.action_log_snapshot else []
        result.append(
            BugReportSchema(
                id=row.id,
                session_id=row.session_id,
                game_type=row.game_type,
                description=row.description,
                step_index=row.step_index,
                step_description=row.step_description,
                deck_a_name=row.deck_a_name,
                deck_b_name=row.deck_b_name,
                status=row.status,
                created_at=row.created_at.isoformat(),
                action_count=len(log_data),
            )
        )
    return success_response(result)


@router.get("/admin/bug-reports/{report_id}", response_model=ApiResponse[BugReportDetailSchema])
def get_bug_report_detail(
    report_id: int,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Get bug report detail including full action log."""
    import json

    row = repo.get_bug_report_by_id(report_id)
    if row is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Bug report not found")

    log_data = json.loads(row.action_log_snapshot) if row.action_log_snapshot else []

    return success_response(
        BugReportDetailSchema(
            id=row.id,
            session_id=row.session_id,
            game_type=row.game_type,
            description=row.description,
            step_index=row.step_index,
            step_description=row.step_description,
            deck_a_name=row.deck_a_name,
            deck_b_name=row.deck_b_name,
            status=row.status,
            created_at=row.created_at.isoformat(),
            action_count=len(log_data),
            action_log=log_data,
        )
    )


@router.patch(
    "/admin/bug-reports/{report_id}/status",
    response_model=ApiResponse[BugReportSchema],
)
def update_bug_report_status_endpoint(
    report_id: int,
    status: str,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Update bug report status (admin)."""
    import json

    valid_statuses = {"open", "investigating", "resolved", "wont_fix"}
    if status not in valid_statuses:
        raise api_error(
            400,
            ErrorCode.VALIDATION_ERROR,
            f"Invalid status. Must be one of: {', '.join(sorted(valid_statuses))}",
        )

    row = repo.update_bug_report_status(report_id, status)
    if row is None:
        raise api_error(404, ErrorCode.RESOURCE_NOT_FOUND, "Bug report not found")

    log_data = json.loads(row.action_log_snapshot) if row.action_log_snapshot else []

    return success_response(
        BugReportSchema(
            id=row.id,
            session_id=row.session_id,
            game_type=row.game_type,
            description=row.description,
            step_index=row.step_index,
            step_description=row.step_description,
            deck_a_name=row.deck_a_name,
            deck_b_name=row.deck_b_name,
            status=row.status,
            created_at=row.created_at.isoformat(),
            action_count=len(log_data),
        )
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_deck_cards(repo: Repository, deck_id: int) -> list[dict]:
    """Load deck cards from DB and enrich with card data (batch query)."""
    deck_cards = repo.get_deck_cards(deck_id)

    # Batch load all card data in one query (avoid N+1)
    card_ids = [dc.card_id for dc in deck_cards if dc.card_id]
    card_map = repo.get_cards_by_ids(card_ids) if card_ids else {}

    cards: list[dict] = []
    for dc in deck_cards:
        entry: dict[str, Any] = {
            "name_en": dc.name_en,
            "quantity": dc.quantity,
            "set_code": dc.set_code,
            "collector_number": dc.collector_number,
        }
        card_row = card_map.get(dc.card_id) if dc.card_id else None
        if card_row:
            entry["type_line"] = getattr(card_row, "type_line", None)
            entry["mana_cost"] = getattr(card_row, "mana_cost", None)
            entry["image_uri"] = getattr(card_row, "image_uri", None)
            entry["power"] = getattr(card_row, "power", None)
            entry["toughness"] = getattr(card_row, "toughness", None)
            entry["oracle_text"] = getattr(card_row, "oracle_text", None)
        cards.append(entry)
    return cards


def _enrich_cards(repo: Repository, cards: list[dict]) -> list[dict]:
    """Enrich parsed card dicts with DB data (batch query)."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from src.database.models import CardRow

    names = [c.get("name_en", "") for c in cards if c.get("name_en")]
    card_map: dict[str, CardRow] = {}
    if names:
        with Session(repo.engine) as session:
            rows = (
                session.execute(select(CardRow).where(CardRow.name_en.in_(names))).scalars().all()
            )
            for row in rows:
                card_map[row.name_en] = row

    enriched = []
    for card in cards:
        name = card.get("name_en", "")
        entry = dict(card)
        db_card = card_map.get(name)
        if db_card:
            entry["type_line"] = entry.get("type_line") or db_card.type_line
            entry["mana_cost"] = entry.get("mana_cost") or db_card.mana_cost
            entry["image_uri"] = entry.get("image_uri") or db_card.image_uri
            entry["power"] = entry.get("power") or getattr(db_card, "power", None)
            entry["toughness"] = entry.get("toughness") or getattr(db_card, "toughness", None)
            entry["oracle_text"] = entry.get("oracle_text") or getattr(db_card, "oracle_text", None)
        enriched.append(entry)
    return enriched


def _detect_commander(cards: list[dict]) -> str | None:
    """Auto-detect commander from card data (first legendary creature)."""
    for card in cards:
        tl = card.get("type_line") or ""
        if "Legendary" in tl and ("Creature" in tl or "Planeswalker" in tl):
            return card.get("name_en")
    return None
