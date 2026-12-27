"""Pydantic schemas for interactive goldfish endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field


class GoldfishStartRequest(BaseModel):
    deck_id: int | None = None
    deck_text: str | None = None
    deck_name: str | None = None
    commander_name: str | None = None
    life: int = Field(default=40, ge=1, le=999)


class CardInstanceSchema(BaseModel):
    instance_id: str
    name: str
    mana_cost: str | None = None
    type_line: str | None = None
    power: str | None = None
    toughness: str | None = None
    image_uri: str | None = None
    cmc: int = 0
    is_land: bool = False
    is_commander: bool = False
    tapped: bool = False
    face_down: bool = False
    counters: dict[str, int] = {}
    attached_to: str | None = None
    keywords: list[str] = []


class PlayerStateSchema(BaseModel):
    life: int = 40
    poison: int = 0
    mana_pool: dict[str, int] = {}
    energy: int = 0
    library_count: int = 0
    hand: list[CardInstanceSchema] = []
    battlefield: list[CardInstanceSchema] = []
    graveyard: list[CardInstanceSchema] = []
    exile: list[CardInstanceSchema] = []
    command_zone: list[CardInstanceSchema] = []


class ActionRecordSchema(BaseModel):
    action_type: str
    player: int = 0
    card_name: str | None = None
    card_id: str | None = None
    source_zone: str | None = None
    target_zone: str | None = None
    details: str = ""
    turn: int = 0
    phase: str = ""


class GameStateSchema(BaseModel):
    session_id: str
    deck_name: str = ""
    turn: int = 0
    active_player: int = 0
    phase: str = "main1"
    game_over: bool = False
    winner: int | None = None
    can_undo: bool = False
    can_redo: bool = False
    players: list[PlayerStateSchema] = []
    action_log: list[ActionRecordSchema] = []


class GoldfishActionRequest(BaseModel):
    # draw|play_land|cast|tap|move|mulligan|next_turn|shuffle|life|counter|scry|search|new_game
    action: str
    card_id: str | None = None
    target_zone: str | None = None
    amount: int | None = None  # for life change, counter, draw count, scry count
    counter_type: str | None = None
    put_back_ids: list[str] | None = None  # for mulligan step 2


class GoldfishStartResponse(BaseModel):
    session_id: str
    state: GameStateSchema


class LibraryBrowseResponse(BaseModel):
    cards: list[dict]
    total: int


class AIDecisionSchema(BaseModel):
    action: str
    card_id: str | None = None
    card_name: str | None = None
    target_zone: str | None = None
    reasoning: str = ""
    priority: int = 0


class AITurnResultSchema(BaseModel):
    turn: int
    decisions: list[AIDecisionSchema]
    state: GameStateSchema


class AIGoldfishRequest(BaseModel):
    turns: int = Field(default=10, ge=1, le=30)


class AIGoldfishTurnPlan(BaseModel):
    turn: int
    phase: str = ""
    decisions: list[AIDecisionSchema]


class AIGoldfishResponse(BaseModel):
    session_id: str
    turns_played: list[AIGoldfishTurnPlan]
    final_state: GameStateSchema
