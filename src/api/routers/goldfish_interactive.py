"""Interactive goldfish (playtest) API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.api.deps import get_db, require_auth_or_api_key
from src.api.error_codes import ErrorCode, api_error
from src.api.schemas.envelope import ApiResponse, success_response
from src.api.schemas.goldfish_interactive import (
    AIDecisionSchema,
    AIGoldfishRequest,
    AIGoldfishResponse,
    AIGoldfishTurnPlan,
    AITurnResultSchema,
    GameStateSchema,
    GoldfishActionRequest,
    GoldfishStartRequest,
    GoldfishStartResponse,
    LibraryBrowseResponse,
)
from src.database.repository import Repository
from src.decks import game_actions
from src.decks.game_state import GameState
from src.decks.parser import parse_deck_text
from src.decks.session_manager import goldfish_sessions

router = APIRouter(prefix="/goldfish-live", tags=["goldfish-interactive"])


def _enrich_cards_from_db(repo: Repository, cards: list[dict]) -> list[dict]:
    """Enrich parsed card dicts with DB data (type_line, mana_cost, image_uri, etc)."""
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


@router.post("/start", response_model=ApiResponse[GoldfishStartResponse])
def start_goldfish(
    req: GoldfishStartRequest,
    user_id: int = Depends(require_auth_or_api_key),
    repo: Repository = Depends(get_db),
):
    """Start a new interactive goldfish session."""
    cards: list[dict] = []
    deck_name = req.deck_name or "Goldfish"
    commander_name = req.commander_name

    if req.deck_id:
        # Load deck from DB
        deck = repo.get_deck(req.deck_id)
        if not deck:
            return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Deck not found")
        deck_name = deck.name
        deck_cards = repo.get_deck_cards(req.deck_id)

        # Batch load all card data in one query (avoid N+1)
        card_ids = [dc.card_id for dc in deck_cards if dc.card_id]
        card_map = repo.get_cards_by_ids(card_ids) if card_ids else {}

        for dc in deck_cards:
            card_row = card_map.get(dc.card_id) if dc.card_id else None
            entry = {
                "name_en": dc.name_en,
                "quantity": dc.quantity,
                "set_code": dc.set_code,
                "collector_number": dc.collector_number,
            }
            if card_row:
                entry["type_line"] = getattr(card_row, "type_line", None)
                entry["mana_cost"] = getattr(card_row, "mana_cost", None)
                entry["image_uri"] = getattr(card_row, "image_uri", None)
                entry["power"] = getattr(card_row, "power", None)
                entry["toughness"] = getattr(card_row, "toughness", None)
                entry["oracle_text"] = getattr(card_row, "oracle_text", None)
                # Auto-detect commander from type_line
                tl = getattr(card_row, "type_line", "") or ""
                if "Legendary" in tl and ("Creature" in tl or "Planeswalker" in tl):
                    if not commander_name:
                        commander_name = dc.name_en
            cards.append(entry)
    elif req.deck_text:
        parsed = parse_deck_text(req.deck_text)
        cards = _enrich_cards_from_db(repo, parsed)
        # First card after "// Commander" is likely the commander
        if not commander_name and cards:
            commander_name = cards[0].get("name_en")
    else:
        return api_error(ErrorCode.VALIDATION_ERROR, "Provide deck_id or deck_text")

    if not cards:
        return api_error(ErrorCode.VALIDATION_ERROR, "Deck is empty")

    state = GameState(deck_name=deck_name)
    game_actions.initialize_game(state, cards, commander_name, life=req.life)
    goldfish_sessions.create(state, cards, commander_name)

    return success_response(
        GoldfishStartResponse(
            session_id=state.session_id,
            state=GameStateSchema(**state.to_dict()),
        )
    )


@router.post("/{session_id}/action", response_model=ApiResponse[GameStateSchema])
def perform_action(
    session_id: str,
    req: GoldfishActionRequest,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Execute a game action."""
    state = goldfish_sessions.get(session_id)
    if not state:
        return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Session not found")

    action = req.action
    success = True

    if action == "draw":
        count = req.amount or 1
        game_actions.draw_card(state, count=count)
    elif action == "play_land":
        if not req.card_id:
            return api_error(ErrorCode.VALIDATION_ERROR, "card_id required")
        success = game_actions.play_land(state, req.card_id)
    elif action == "cast":
        if not req.card_id:
            return api_error(ErrorCode.VALIDATION_ERROR, "card_id required")
        from_zone = req.target_zone if req.target_zone in ("hand", "command_zone") else "hand"
        success = game_actions.cast_spell(state, req.card_id, from_zone=from_zone)
    elif action == "tap":
        if not req.card_id:
            return api_error(ErrorCode.VALIDATION_ERROR, "card_id required")
        success = game_actions.tap_card(state, req.card_id)
    elif action == "move":
        if not req.card_id or not req.target_zone:
            return api_error(ErrorCode.VALIDATION_ERROR, "card_id and target_zone required")
        success = game_actions.move_card(state, req.card_id, req.target_zone)
    elif action == "mulligan":
        game_actions.mulligan(state, put_back_ids=req.put_back_ids)
    elif action == "next_turn":
        game_actions.next_turn(state)
    elif action == "shuffle":
        game_actions.shuffle_library(state)
    elif action == "life":
        if req.amount is None:
            return api_error(ErrorCode.VALIDATION_ERROR, "amount required for life")
        game_actions.set_life(state, req.amount)
    elif action == "counter":
        if not req.card_id or not req.counter_type:
            return api_error(ErrorCode.VALIDATION_ERROR, "card_id and counter_type required")
        success = game_actions.add_counter(state, req.card_id, req.counter_type, req.amount or 1)
    elif action == "scry":
        # Returns top cards without modifying state — data in action_log
        cards = game_actions.scry(state, req.amount or 1)
        # Add names to log for client
        state.action_log.append(
            game_actions.ActionRecord(
                action_type="scry",
                turn=state.turn,
                phase=state.phase.value,
                details=", ".join(c.name for c in cards),
            )
        )
    elif action == "search":
        if not req.card_id:
            return api_error(ErrorCode.VALIDATION_ERROR, "card_id required for search")
        success = game_actions.search_library(state, req.card_id)
    elif action == "new_game":
        deck_data = goldfish_sessions.get_deck_data(session_id)
        if deck_data:
            cards, commander = deck_data
            game_actions.new_game(state, cards, commander)
    else:
        return api_error(ErrorCode.VALIDATION_ERROR, f"Unknown action: {action}")

    if not success:
        return api_error(ErrorCode.VALIDATION_ERROR, "Action failed")

    return success_response(GameStateSchema(**state.to_dict()))


@router.post("/{session_id}/undo", response_model=ApiResponse[GameStateSchema])
def undo_action(
    session_id: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Undo the last action."""
    state = goldfish_sessions.get(session_id)
    if not state:
        return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Session not found")
    if not state.undo():
        return api_error(ErrorCode.VALIDATION_ERROR, "Nothing to undo")
    return success_response(GameStateSchema(**state.to_dict()))


@router.post("/{session_id}/redo", response_model=ApiResponse[GameStateSchema])
def redo_action(
    session_id: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Redo the last undone action."""
    state = goldfish_sessions.get(session_id)
    if not state:
        return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Session not found")
    if not state.redo():
        return api_error(ErrorCode.VALIDATION_ERROR, "Nothing to redo")
    return success_response(GameStateSchema(**state.to_dict()))


@router.get("/{session_id}/state", response_model=ApiResponse[GameStateSchema])
def get_state(
    session_id: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Get current game state."""
    state = goldfish_sessions.get(session_id)
    if not state:
        return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Session not found")
    return success_response(GameStateSchema(**state.to_dict()))


@router.get("/{session_id}/library", response_model=ApiResponse[LibraryBrowseResponse])
def browse_library(
    session_id: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Browse library contents (for tutor effects)."""
    state = goldfish_sessions.get(session_id)
    if not state:
        return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Session not found")
    cards = game_actions.browse_library(state)
    return success_response(LibraryBrowseResponse(cards=cards, total=len(cards)))


@router.post(
    "/{session_id}/ai-turn",
    response_model=ApiResponse[AITurnResultSchema],
)
def ai_turn(
    session_id: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Have the AI play one turn on the current session."""
    from src.decks.ai_player import AIDecision, AIPlayer

    state = goldfish_sessions.get(session_id)
    if not state:
        return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Session not found")

    ai = AIPlayer(difficulty="basic")
    decisions: list[AIDecision] = ai.execute_goldfish_turn(state)

    return success_response(
        AITurnResultSchema(
            turn=state.turn,
            decisions=[
                AIDecisionSchema(
                    action=d.action,
                    card_id=d.card_id,
                    card_name=d.card_name,
                    target_zone=d.target_zone,
                    reasoning=d.reasoning,
                    priority=d.priority,
                )
                for d in decisions
            ],
            state=GameStateSchema(**state.to_dict()),
        )
    )


@router.post(
    "/{session_id}/ai-goldfish",
    response_model=ApiResponse[AIGoldfishResponse],
)
def ai_goldfish(
    session_id: str,
    req: AIGoldfishRequest,
    user_id: int = Depends(require_auth_or_api_key),
):
    """Have the AI goldfish for N turns with full audit trail."""
    from src.decks.ai_player import AIPlayer

    state = goldfish_sessions.get(session_id)
    if not state:
        return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Session not found")

    ai = AIPlayer(difficulty="basic")
    turn_plans = ai.run_goldfish(state, max_turns=req.turns)

    return success_response(
        AIGoldfishResponse(
            session_id=session_id,
            turns_played=[
                AIGoldfishTurnPlan(
                    turn=tp.turn,
                    phase=tp.phase,
                    decisions=[
                        AIDecisionSchema(
                            action=d.action,
                            card_id=d.card_id,
                            card_name=d.card_name,
                            target_zone=d.target_zone,
                            reasoning=d.reasoning,
                            priority=d.priority,
                        )
                        for d in tp.decisions
                    ],
                )
                for tp in turn_plans
            ],
            final_state=GameStateSchema(**state.to_dict()),
        )
    )


@router.delete("/{session_id}")
def end_session(
    session_id: str,
    user_id: int = Depends(require_auth_or_api_key),
):
    """End a goldfish session."""
    if not goldfish_sessions.delete(session_id):
        return api_error(ErrorCode.RESOURCE_NOT_FOUND, "Session not found")
    return success_response({"deleted": True})
