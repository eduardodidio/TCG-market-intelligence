import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Mock react-i18next
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, opts?: Record<string, unknown>) => {
      const translations: Record<string, string> = {
        "duel.title": "Duel Arena",
        "duel.opponent": "Opponent",
        "duel.you": "You",
        "duel.yourTurn": "Your Turn",
        "duel.opponentTurn": "Opponent's Turn",
        "duel.endTurn": "End Turn",
        "duel.attackAll": "Attack All",
        "duel.concede": "Concede",
        "duel.concedeConfirm": "Are you sure you want to concede?",
        "duel.resolveCombat": "Resolve Combat",
        "duel.life": "Life",
        "duel.library": "Library",
        "duel.hand": "Hand",
        "duel.battlefield": "Battlefield",
        "duel.commandZone": "Command Zone",
        "duel.creatures": "Creatures",
        "duel.lands": "Lands",
        "duel.other": "Other",
        "duel.combatZone": "Combat Zone",
        "duel.attackers": "Attackers",
        "duel.blockers": "Blockers",
        "duel.damageDealt": "Damage dealt!",
        "duel.gameOver": "Game Over",
        "duel.youWin": "You Win!",
        "duel.youLose": "You Lose!",
        "duel.aiThinking": "AI thinking...",
        "duel.aiAuditTrail": "AI Audit Trail",
        "duel.noAiDecisions": "No AI decisions yet",
        "duel.clear": "Clear",
        "duel.audit": "Audit",
        "duel.log": "Log",
        "duel.back": "Back",
        "duel.settingUp": "Setting up the duel...",
        "duel.noGameState": "No game state",
        "duel.pickDeck": "Pick a deck",
        "duel.pickOpponentDeck": "Pick Opponent's Deck",
        "duel.poison": "Poison",
      };
      if (key === "duel.turnN" && opts?.n !== undefined) {
        return `Turn ${opts.n}`;
      }
      return translations[key] || key;
    },
  }),
}));

// Mock the duel API hook
const mockStartDuel = vi.fn();
const mockDoAction = vi.fn();
const mockDeclareAttackers = vi.fn();
const mockResolveCombat = vi.fn();
const mockEndTurn = vi.fn();
const mockConcede = vi.fn();
const mockGetState = vi.fn();

let mockDuelState: ReturnType<typeof makeDuelState> | null = null;
let mockLoading = false;
let mockError: string | null = null;

vi.mock("../../api/duel", () => ({
  useDuel: () => ({
    state: mockDuelState,
    loading: mockLoading,
    error: mockError,
    playerNames: ["Human", "AI"],
    startDuel: mockStartDuel,
    doAction: mockDoAction,
    declareAttackers: mockDeclareAttackers,
    resolveCombat: mockResolveCombat,
    endTurn: mockEndTurn,
    concede: mockConcede,
    getState: mockGetState,
  }),
}));

// Mock ActionLog to avoid scrollIntoView issues in jsdom
vi.mock("../../components/goldfish/ActionLog", () => ({
  default: () => <div data-testid="action-log">Action Log</div>,
}));

// Mock DeckSelector
vi.mock("../../components/goldfish/DeckSelector", () => ({
  default: ({ onSelect }: { onSelect: (id: number, name: string) => void }) => (
    <div data-testid="deck-selector">
      <button data-testid="select-deck-1" onClick={() => onSelect(1, "Test Deck")}>
        Select Deck
      </button>
    </div>
  ),
}));

function makeCard(overrides: Record<string, unknown> = {}) {
  return {
    instance_id: `card-${Math.random().toString(36).slice(2)}`,
    name: "Test Card",
    mana_cost: "{1}",
    type_line: "Creature",
    power: "2",
    toughness: "2",
    image_uri: null,
    cmc: 1,
    is_land: false,
    is_commander: false,
    tapped: false,
    face_down: false,
    counters: {},
    attached_to: null,
    ...overrides,
  };
}

function makeDuelState(overrides: Record<string, unknown> = {}) {
  return {
    session_id: "test-session",
    turn: 1,
    active_player: 0,
    phase: "main1",
    game_over: false,
    winner: null,
    players: [
      {
        life: 40,
        poison: 0,
        hand_count: 2,
        hand: [makeCard({ name: "Lightning Bolt" }), makeCard({ name: "Forest", is_land: true })],
        battlefield: [makeCard({ name: "Llanowar Elves", type_line: "Creature - Elf" })],
        graveyard: [],
        command_zone: [],
        library_count: 90,
      },
      {
        life: 40,
        poison: 0,
        hand_count: 5,
        hand: null,
        battlefield: [makeCard({ name: "AI Creature", type_line: "Creature" })],
        graveyard: [],
        command_zone: [],
        library_count: 88,
      },
    ],
    combat: null,
    action_log: [],
    ...overrides,
  };
}

// Import after mocks
import DuelPage from "../DuelPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <DuelPage />
    </MemoryRouter>,
  );
}

describe("DuelPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockDuelState = null;
    mockLoading = false;
    mockError = null;
    mockStartDuel.mockResolvedValue("test-session");
  });

  it("renders deck selector on mount", () => {
    renderPage();
    expect(screen.getByTestId("deck-selector")).toBeInTheDocument();
  });

  it("shows second deck selector after picking first deck", async () => {
    renderPage();
    fireEvent.click(screen.getByTestId("select-deck-1"));
    // After picking first deck, should show opponent deck picker
    await waitFor(() => {
      expect(screen.getByText("Pick Opponent's Deck")).toBeInTheDocument();
    });
  });

  it("renders opponent board with face-down hand cards", () => {
    mockDuelState = makeDuelState();
    renderPage();
    // Simulate post-setup by directly rendering with state
    // The page should detect state and render the board
    expect(screen.getByTestId("opponent-board")).toBeInTheDocument();
    const faceDown = screen.getAllByTestId("face-down-card");
    expect(faceDown.length).toBe(5); // opponent has 5 cards
    expect(screen.getByTestId("opponent-hand-count")).toHaveTextContent("(5)");
  });

  it("renders duel controls with correct turn indicator", () => {
    mockDuelState = makeDuelState({ active_player: 0 });
    renderPage();
    expect(screen.getByTestId("duel-controls")).toBeInTheDocument();
    expect(screen.getByTestId("turn-label")).toHaveTextContent("Your Turn");
  });

  it("disables controls on opponent turn", () => {
    mockDuelState = makeDuelState({ active_player: 1 });
    renderPage();
    expect(screen.getByTestId("end-turn-btn")).toBeDisabled();
    expect(screen.getByTestId("attack-all-btn")).toBeDisabled();
  });

  it("calls endTurn on End Turn click", async () => {
    mockDuelState = makeDuelState();
    mockEndTurn.mockResolvedValue({
      ai_decisions: [{ action: "play_land", card_id: "c1", card_name: "Forest", target_zone: null, reasoning: "Best land", priority: 1 }],
      combat_results: [],
      state: makeDuelState({ turn: 2 }),
    });
    renderPage();
    fireEvent.click(screen.getByTestId("end-turn-btn"));
    await waitFor(() => expect(mockEndTurn).toHaveBeenCalledWith("test-session"));
  });

  it("calls declareAttackers with all untapped creatures on Attack All", async () => {
    const creature = makeCard({ name: "Llanowar Elves", type_line: "Creature - Elf", tapped: false });
    mockDuelState = makeDuelState({
      players: [
        {
          life: 40, poison: 0, hand_count: 0, hand: [],
          battlefield: [creature],
          graveyard: [], command_zone: [], library_count: 90,
        },
        {
          life: 40, poison: 0, hand_count: 3, hand: null,
          battlefield: [], graveyard: [], command_zone: [], library_count: 88,
        },
      ],
    });
    mockDeclareAttackers.mockResolvedValue(true);
    renderPage();
    fireEvent.click(screen.getByTestId("attack-all-btn"));
    await waitFor(() => expect(mockDeclareAttackers).toHaveBeenCalledWith(
      "test-session",
      [creature.instance_id],
    ));
  });

  it("asks confirmation before conceding", () => {
    mockDuelState = makeDuelState();
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderPage();
    fireEvent.click(screen.getByTestId("concede-btn"));
    expect(confirmSpy).toHaveBeenCalledWith("Are you sure you want to concede?");
    expect(mockConcede).not.toHaveBeenCalled();
    confirmSpy.mockRestore();
  });

  it("sets game over state when game_over is true", () => {
    mockDuelState = makeDuelState({ game_over: true, winner: 0 });
    renderPage();
    expect(screen.getByTestId("turn-label")).toHaveTextContent("You Win!");
  });

  it("renders combat zone when combat is active", () => {
    const creature = makeCard({ name: "Llanowar Elves", type_line: "Creature" });
    mockDuelState = makeDuelState({
      combat: {
        attackers: [creature.instance_id],
        blockers: {},
        damage_dealt: false,
      },
      players: [
        {
          life: 40, poison: 0, hand_count: 0, hand: [],
          battlefield: [creature],
          graveyard: [], command_zone: [], library_count: 90,
        },
        {
          life: 40, poison: 0, hand_count: 3, hand: null,
          battlefield: [], graveyard: [], command_zone: [], library_count: 88,
        },
      ],
    });
    renderPage();
    expect(screen.getByTestId("combat-zone")).toBeInTheDocument();
  });

  it("shows audit panel when toggled", () => {
    mockDuelState = makeDuelState();
    renderPage();
    fireEvent.click(screen.getByTestId("audit-toggle"));
    expect(screen.getByTestId("duel-audit-panel")).toBeInTheDocument();
    expect(screen.getByText("No AI decisions yet")).toBeInTheDocument();
  });
});
