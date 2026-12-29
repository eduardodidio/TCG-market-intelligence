"""Pydantic schemas for duel (arena) endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.api.schemas.goldfish_interactive import (
    ActionRecordSchema,
    AIDecisionSchema,
    CardInstanceSchema,
)

# ---------------------------------------------------------------------------
# F217: Mana + Stack schemas
# ---------------------------------------------------------------------------


class ManaPoolSchema(BaseModel):
    W: int = 0
    U: int = 0
    B: int = 0
    R: int = 0
    G: int = 0
    C: int = 0


class StackItemSchema(BaseModel):
    item_id: str
    item_type: str  # "spell" | "ability"
    card_name: str
    controller: int
    targets: list[str] = []
    is_counterable: bool = True
    mana_cost_str: str | None = None
    details: str = ""


class StackStateSchema(BaseModel):
    items: list[StackItemSchema] = []
    priority_player: int = 0
    is_empty: bool = True


class DuelStartRequest(BaseModel):
    deck_id_a: int
    deck_id_b: int | None = None
    deck_text_b: str | None = None
    ai_difficulty: str = Field(default="basic", pattern="^(basic|intermediate|expert)$")
    enable_stack: bool = False
    enable_mana: bool = False


class DuelPlayerSchema(BaseModel):
    life: int = 40
    poison: int = 0
    hand_count: int = 0
    hand: list[CardInstanceSchema] | None = None  # None for opponent (hidden)
    battlefield: list[CardInstanceSchema] = []
    graveyard: list[CardInstanceSchema] = []
    command_zone: list[CardInstanceSchema] = []
    library_count: int = 0
    mana_pool: ManaPoolSchema | None = None  # None when mana disabled


class CombatStateSchema(BaseModel):
    attackers: list[str] = []
    blockers: dict[str, list[str]] = {}
    damage_dealt: bool = False


class DuelStateSchema(BaseModel):
    session_id: str
    turn: int = 1
    active_player: int = 0
    phase: str = "main1"
    game_over: bool = False
    winner: int | None = None
    players: list[DuelPlayerSchema] = []
    combat: CombatStateSchema | None = None
    action_log: list[ActionRecordSchema] = []
    stack: StackStateSchema | None = None  # None when stack disabled
    mana_enabled: bool = False


class DeclareAttackersRequest(BaseModel):
    attacker_ids: list[str] = Field(default_factory=list)


class DuelTurnResult(BaseModel):
    ai_decisions: list[AIDecisionSchema] = []
    combat_results: list[str] = []
    state: DuelStateSchema


class DuelStartResponse(BaseModel):
    session_id: str
    state: DuelStateSchema
    player_names: list[str] = []


# ---------------------------------------------------------------------------
# F217: Mana / Stack / Attach request schemas
# ---------------------------------------------------------------------------


class TapForManaRequest(BaseModel):
    card_id: str
    color_choice: str | None = None


class RespondOnStackRequest(BaseModel):
    card_id: str
    targets: list[str] = []


class AttachRequest(BaseModel):
    source_id: str
    target_id: str


# ---------------------------------------------------------------------------
# AI vs AI schemas (T06)
# ---------------------------------------------------------------------------


class PlayByPlayEntrySchema(BaseModel):
    turn: int
    player: int
    player_name: str
    phase: str
    description: str
    decisions: list[AIDecisionSchema] = []


class AIvsAIRequest(BaseModel):
    deck_id_a: int
    deck_id_b: int
    max_turns: int = Field(default=30, ge=1, le=100)
    difficulty: str = Field(default="basic", pattern="^(basic|intermediate|expert)$")


class AIvsAIResponse(BaseModel):
    winner: int
    winner_deck: str
    turns: int
    kill_method: str
    final_life: list[int]
    play_by_play: list[PlayByPlayEntrySchema] = []


# ---------------------------------------------------------------------------
# Replay schemas (T08)
# ---------------------------------------------------------------------------


class ReplayMetaResponse(BaseModel):
    session_id: str
    total_frames: int
    total_turns: int
    deck_names: list[str] = []
    winner: int | None = None


class ReplayFrameResponse(BaseModel):
    frame_id: int
    turn: int
    phase: str
    active_player: int
    action: dict | None = None
    ai_decision: dict | None = None
    state: dict | None = None


class ReplaySummaryEntry(BaseModel):
    frame_id: int
    turn: int
    phase: str
    action_type: str | None = None
    card_name: str | None = None
    description: str | None = None


# ---------------------------------------------------------------------------
# Tournament schemas (T07)
# ---------------------------------------------------------------------------


class TournamentRequest(BaseModel):
    deck_ids: list[int] = Field(..., min_length=2, max_length=4)
    games_per_matchup: int = Field(default=5, ge=1, le=10)
    max_turns: int = Field(default=30, ge=1, le=50)


class MatchupResultSchema(BaseModel):
    deck_a_idx: int
    deck_b_idx: int
    wins_a: int
    wins_b: int
    games_played: int
    avg_turns: float


class TournamentStandingSchema(BaseModel):
    deck_idx: int
    deck_name: str
    wins: int
    losses: int
    win_rate: float
    avg_kill_turn: float


class TournamentResponse(BaseModel):
    deck_names: list[str]
    matchups: list[MatchupResultSchema]
    standings: list[TournamentStandingSchema]
    total_games: int


# ---------------------------------------------------------------------------
# Game summary schemas (T09)
# ---------------------------------------------------------------------------


class PlayerGameStatsSchema(BaseModel):
    deck_name: str
    total_spells_cast: int = 0
    total_lands_played: int = 0
    total_damage_dealt: int = 0
    total_damage_taken: int = 0
    creatures_played: int = 0
    creatures_lost: int = 0
    removal_used: int = 0
    ramp_played: int = 0
    commander_casts: int = 0
    mana_efficiency: float = 0.0


class KeyTurnSchema(BaseModel):
    turn: int
    player: int
    description: str
    impact: str  # "high" | "medium" | "low"
    board_shift: float = 0.0


class GameSummarySchema(BaseModel):
    winner: int
    winner_deck: str
    total_turns: int
    kill_method: str
    player_stats: list[PlayerGameStatsSchema] = []
    key_turns: list[KeyTurnSchema] = []
    tempo_advantage: list[int] = []


class GameSummaryResponse(BaseModel):
    summary: GameSummarySchema


# ---------------------------------------------------------------------------
# Game history / leaderboard schemas (T05)
# ---------------------------------------------------------------------------


class GameResultSchema(BaseModel):
    id: int
    game_type: str
    deck_a_name: str
    deck_b_name: str | None = None
    winner_idx: int | None = None
    kill_method: str | None = None
    total_turns: int
    difficulty: str
    played_at: str


class DeckStatsSchema(BaseModel):
    deck_id: int | None = None
    deck_name: str
    wins: int
    losses: int
    win_rate: float
    games_played: int


class LeaderboardEntrySchema(BaseModel):
    rank: int
    deck_id: int | None = None
    deck_name: str
    wins: int
    losses: int
    win_rate: float


# ---------------------------------------------------------------------------
# Multiplayer schemas (F216)
# ---------------------------------------------------------------------------


class MultiplayerStartRequest(BaseModel):
    deck_ids: list[int] = Field(..., min_length=3, max_length=4)
    max_turns: int = Field(default=40, ge=1, le=100)
    difficulty: str = Field(default="basic", pattern="^(basic|intermediate|expert)$")


class MultiplayerResultSchema(BaseModel):
    winner: int
    winner_deck: str
    num_players: int
    total_turns: int
    elimination_order: list[int] = []
    final_life: list[int] = []
    kill_methods: list[str | None] = []
    play_by_play: list[PlayByPlayEntrySchema] = []


# ---------------------------------------------------------------------------
# Matchup analytics schemas (F216)
# ---------------------------------------------------------------------------


class MatchupCellSchema(BaseModel):
    deck_a_name: str
    deck_b_name: str
    wins_a: int = 0
    wins_b: int = 0
    games: int = 0
    win_rate_a: float = 0.0


class DeckMetaScoreSchema(BaseModel):
    deck_name: str
    deck_id: int | None = None
    total_wins: int = 0
    total_losses: int = 0
    total_games: int = 0
    win_rate: float = 0.0
    unique_opponents_beaten: int = 0
    meta_score: float = 0.0


class MatchupMatrixResponse(BaseModel):
    deck_names: list[str] = []
    cells: list[MatchupCellSchema] = []
    meta_scores: list[DeckMetaScoreSchema] = []


class WinRateTrendSchema(BaseModel):
    deck_name: str
    periods: list[str] = []
    win_rates: list[float] = []
    game_counts: list[int] = []


class MetaReportResponse(BaseModel):
    meta_scores: list[DeckMetaScoreSchema] = []


# ---------------------------------------------------------------------------
# F219: Action Log Export + Bug Reporting
# ---------------------------------------------------------------------------


class ActionLogExportSchema(BaseModel):
    session_id: str
    game_type: str
    deck_names: list[str] = []
    total_actions: int
    actions: list[ActionRecordSchema] = []


class BugReportRequest(BaseModel):
    description: str = Field(..., min_length=10, max_length=2000)
    step_index: int | None = None
    step_description: str | None = Field(default=None, max_length=500)


class BugReportSchema(BaseModel):
    id: int
    session_id: str
    game_type: str
    description: str
    step_index: int | None = None
    step_description: str | None = None
    deck_a_name: str | None = None
    deck_b_name: str | None = None
    status: str
    created_at: str
    action_count: int = 0


class BugReportDetailSchema(BugReportSchema):
    action_log: list[dict] = []
