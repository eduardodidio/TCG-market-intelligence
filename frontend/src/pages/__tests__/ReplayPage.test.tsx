import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Mock react-i18next
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, opts?: Record<string, unknown>) => {
      const translations: Record<string, string> = {
        "replay.title": "Replay",
        "replay.loading": "Loading replay...",
        "replay.loadingFrame": "Loading frame...",
        "replay.notFound": "Replay not found",
        "replay.goBack": "Back",
        "replay.winner": "Winner",
        "replay.frame": "Frame",
        "replay.noFrameData": "No frame data available",
        "replay.noAction": "No action this frame",
        "replay.action": "Action",
        "replay.unknownAction": "Unknown action",
        "replay.aiDecision": "AI Decision",
        "replay.noReasoning": "No reasoning available",
        "replay.first": "First frame",
        "replay.prev": "Previous frame",
        "replay.next": "Next frame",
        "replay.last": "Last frame",
        "replay.play": "Play",
        "replay.pause": "Pause",
        "replay.speed": "Speed",
        "duel.life": "Life",
        "duel.library": "Library",
        "duel.battlefield": "Battlefield",
        "duel.creatures": "Creatures",
        "duel.lands": "Lands",
        "duel.other": "Other",
        "duel.hand": "Hand",
        "duel.opponent": "Opponent",
        "duel.commandZone": "Command Zone",
        "duel.poison": "Poison",
      };
      if (key === "replay.turnOf" && opts) {
        return `Turn ${opts.current}/${opts.total}`;
      }
      return translations[key] || key;
    },
  }),
}));

// Mock data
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

function makeFrameState() {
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
        hand: [makeCard({ name: "Lightning Bolt" })],
        battlefield: [
          makeCard({ name: "Forest", is_land: true }),
          makeCard({ name: "Llanowar Elves", type_line: "Creature - Elf" }),
        ],
        graveyard: [],
        command_zone: [],
        library_count: 90,
      },
      {
        life: 38,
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
  };
}

const mockMeta = {
  session_id: "test-session",
  total_frames: 10,
  total_turns: 5,
  deck_names: ["Elves Deck", "Zombies Deck"],
  winner: 0,
};

const mockFrame = {
  frame_id: 0,
  turn: 1,
  phase: "main1",
  active_player: 0,
  action: { action_type: "cast", card_name: "Sol Ring", description: "Cast Sol Ring from hand" },
  ai_decision: { reasoning: "Mana acceleration is the best turn 1 play", action: "cast" },
  state: makeFrameState(),
};

const mockSummary = [
  { frame_id: 0, turn: 1, phase: "main1", action_type: "cast", card_name: "Sol Ring", description: "Cast Sol Ring" },
  { frame_id: 3, turn: 2, phase: "main1", action_type: "play_land", card_name: "Forest", description: "Play Forest" },
  { frame_id: 6, turn: 3, phase: "combat", action_type: "attack", card_name: null, description: "Attack with all" },
];

// Mock API functions
const mockGetReplay = vi.fn();
const mockGetReplayFrame = vi.fn();
const mockGetReplaySummary = vi.fn();

vi.mock("../../api/duel", () => ({
  getReplay: (...args: unknown[]) => mockGetReplay(...args),
  getReplayFrame: (...args: unknown[]) => mockGetReplayFrame(...args),
  getReplaySummary: (...args: unknown[]) => mockGetReplaySummary(...args),
}));

// Mock LoadingSpinner
vi.mock("../../components/LoadingSpinner", () => ({
  LoadingSpinner: ({ message }: { message: string }) => (
    <div data-testid="loading-spinner">{message}</div>
  ),
}));

// Mock OpponentBoard
vi.mock("../../components/goldfish/OpponentBoard", () => ({
  default: ({ playerName }: { playerName: string }) => (
    <div data-testid="opponent-board">{playerName}</div>
  ),
}));

// Mock CardToken
vi.mock("../../components/goldfish/CardToken", () => ({
  default: ({ card }: { card: { name: string } }) => (
    <div data-testid="card-token">{card.name}</div>
  ),
}));

// Mock PlaymatZone
vi.mock("../../components/goldfish/PlaymatZone", () => ({
  default: ({ label, children }: { label: string; children: React.ReactNode }) => (
    <div data-testid="playmat-zone" data-label={label}>
      {children}
    </div>
  ),
}));

// Import after mocks
import { ReplayPage } from "../ReplayPage";

function renderPage(sessionId = "test-session") {
  return render(
    <MemoryRouter initialEntries={[`/replay/${sessionId}`]}>
      <Routes>
        <Route path="/replay/:sessionId" element={<ReplayPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("ReplayPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockGetReplay.mockResolvedValue(mockMeta);
    mockGetReplayFrame.mockResolvedValue(mockFrame);
    mockGetReplaySummary.mockResolvedValue(mockSummary);
  });

  it("loads metadata and shows first frame", async () => {
    renderPage();

    // Loading state
    expect(screen.getByTestId("loading-spinner")).toBeInTheDocument();

    // Wait for metadata to load
    await waitFor(() => {
      expect(screen.getByTestId("replay-title")).toBeInTheDocument();
    });

    expect(screen.getByTestId("replay-title")).toHaveTextContent(
      "Replay: Elves Deck vs Zombies Deck",
    );
    expect(screen.getByTestId("replay-winner")).toHaveTextContent("Winner: Elves Deck");
    expect(mockGetReplay).toHaveBeenCalledWith("test-session");
    expect(mockGetReplayFrame).toHaveBeenCalledWith("test-session", 0);
  });

  it("shows error state when replay not found", async () => {
    vi.useRealTimers();
    mockGetReplay.mockResolvedValue(null);

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Replay not found")).toBeInTheDocument();
    });
  });

  it("renders timeline scrubber with turn markers", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId("timeline-scrubber")).toBeInTheDocument();
    });

    expect(screen.getByTestId("timeline-slider")).toBeInTheDocument();
    expect(screen.getByTestId("turn-markers")).toBeInTheDocument();
  });

  it("navigates frames with prev/next buttons", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId("replay-controls")).toBeInTheDocument();
    });

    // Click next
    const nextBtn = screen.getByTestId("replay-next");
    fireEvent.click(nextBtn);

    await waitFor(() => {
      expect(mockGetReplayFrame).toHaveBeenCalledWith("test-session", 1);
    });
  });

  it("auto-plays when play button clicked", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId("replay-play")).toBeInTheDocument();
    });

    // Click play
    fireEvent.click(screen.getByTestId("replay-play"));

    // Should show Pause now
    expect(screen.getByTestId("replay-play")).toHaveTextContent("Pause");

    // Click pause to stop auto-play
    fireEvent.click(screen.getByTestId("replay-play"));

    // Should show Play again
    expect(screen.getByTestId("replay-play")).toHaveTextContent("Play");
  });

  it("displays AI decision panel", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId("decision-panel")).toBeInTheDocument();
    });

    expect(screen.getByText("Cast Sol Ring from hand")).toBeInTheDocument();
    expect(
      screen.getByText("Mana acceleration is the best turn 1 play"),
    ).toBeInTheDocument();
  });

  it("responds to keyboard navigation", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId("replay-controls")).toBeInTheDocument();
    });

    // Press ArrowRight
    fireEvent.keyDown(window, { key: "ArrowRight" });

    await waitFor(() => {
      expect(mockGetReplayFrame).toHaveBeenCalledWith("test-session", 1);
    });
  });

  it("caches frames and does not re-fetch", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId("replay-controls")).toBeInTheDocument();
    });

    // Frame 0 fetched on mount
    expect(mockGetReplayFrame).toHaveBeenCalledTimes(1);

    // Go to frame 1
    fireEvent.click(screen.getByTestId("replay-next"));
    await waitFor(() => {
      expect(mockGetReplayFrame).toHaveBeenCalledTimes(2);
    });

    // Go back to frame 0 — should use cache
    fireEvent.click(screen.getByTestId("replay-prev"));

    // Wait a bit to ensure no new fetch was triggered
    await new Promise((r) => setTimeout(r, 50));
    expect(mockGetReplayFrame).toHaveBeenCalledTimes(2); // No additional call
  });

  it("renders board state from frame", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId("opponent-board")).toBeInTheDocument();
    });

    // Opponent board rendered with deck B name
    expect(screen.getByTestId("opponent-board")).toHaveTextContent("Zombies Deck");

    // Player battlefield with cards
    const cardTokens = screen.getAllByTestId("card-token");
    expect(cardTokens.length).toBeGreaterThan(0);
  });
});
