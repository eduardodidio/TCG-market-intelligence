import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Mock react-i18next
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, opts?: Record<string, unknown>) => {
      const translations: Record<string, string> = {
        "arena.title": "Arena",
        "arena.subtitle": "Pit AI-controlled decks against each other",
        "arena.quickDuel": "Quick Duel",
        "arena.tournament": "Tournament",
        "arena.startDuel": "Start Duel",
        "arena.startTournament": "Start Tournament",
        "arena.newDuel": "New Duel",
        "arena.newTournament": "New Tournament",
        "arena.gamesPerMatchup": "Games per matchup",
        "arena.aiPlaying": "AI is playing...",
        "arena.tournamentRunning": "Tournament in progress...",
        "arena.winner": "Winner",
        "arena.turns": "Turns",
        "arena.killMethod": "Kill Method",
        "arena.finalLife": "Final Life",
        "arena.showPlayByPlay": "Show Play-by-Play",
        "arena.hidePlayByPlay": "Hide Play-by-Play",
        "arena.noEntries": "No play-by-play entries yet",
        "arena.standings": "Standings",
        "arena.matchups": "Matchups",
        "arena.deck": "Deck",
        "arena.wins": "Wins",
        "arena.losses": "Losses",
        "arena.winPct": "Win%",
        "arena.avgKillTurn": "Avg Kill Turn",
        "deckSelector.playerA": "Player A",
        "deckSelector.playerB": "Player B",
        "deckSelector.startDuel": "Start Duel",
        "deckSelector.startTournament": "Start Tournament",
        "deckSelector.addDeck": "Add Deck",
        "deckSelector.removeDeck": "Remove",
        "deckSelector.minDecks": `Select at least ${opts?.min ?? 2} decks`,
      };
      if (key === "arena.totalGames") {
        return `${opts?.count ?? 0} total games played`;
      }
      return translations[key] || key;
    },
  }),
}));

// Mock arena API hook
const mockRunAIvsAI = vi.fn();
const mockRunTournament = vi.fn();
let mockLoading = false;
let mockError: string | null = null;

vi.mock("../../api/arena", () => ({
  useArena: () => ({
    loading: mockLoading,
    error: mockError,
    runAIvsAI: mockRunAIvsAI,
    runTournament: mockRunTournament,
  }),
}));

// Mock DeckSelector — invoke onSelectMultiple immediately
vi.mock("../../components/goldfish/DeckSelector", () => ({
  default: ({
    mode,
    onSelectMultiple,
    onClose,
  }: {
    mode: string;
    onSelectMultiple?: (ids: number[]) => void;
    onClose: () => void;
  }) => (
    <div data-testid={`deck-selector-${mode}`}>
      <button
        data-testid="select-decks"
        onClick={() => onSelectMultiple?.([1, 2])}
      >
        Select Decks
      </button>
      <button data-testid="close-selector" onClick={onClose}>
        Close
      </button>
    </div>
  ),
}));

// Mock PlayByPlayLog
vi.mock("../../components/goldfish/PlayByPlayLog", () => ({
  default: ({ entries }: { entries: unknown[] }) => (
    <div data-testid="play-by-play-log">
      {entries.length} entries
    </div>
  ),
}));

// Mock TournamentResults
vi.mock("../../components/goldfish/TournamentResults", () => ({
  default: () => (
    <div data-testid="tournament-results">Tournament Results</div>
  ),
}));

import ArenaPage from "../ArenaPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <ArenaPage />
    </MemoryRouter>,
  );
}

describe("ArenaPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockLoading = false;
    mockError = null;
    mockRunAIvsAI.mockResolvedValue(null);
    mockRunTournament.mockResolvedValue(null);
  });

  it("renders with title and two tabs", () => {
    renderPage();
    expect(screen.getByText("Arena")).toBeInTheDocument();
    expect(screen.getByTestId("tab-duel")).toHaveTextContent("Quick Duel");
    expect(screen.getByTestId("tab-tournament")).toHaveTextContent("Tournament");
  });

  it("shows Quick Duel tab content by default", () => {
    renderPage();
    expect(screen.getByTestId("duel-tab")).toBeInTheDocument();
    expect(screen.getByTestId("start-duel-btn")).toBeInTheDocument();
  });

  it("switches to Tournament tab on click", () => {
    renderPage();
    fireEvent.click(screen.getByTestId("tab-tournament"));
    expect(screen.getByTestId("tournament-tab")).toBeInTheDocument();
    expect(screen.getByTestId("start-tournament-btn")).toBeInTheDocument();
    expect(screen.getByTestId("games-per-matchup")).toHaveValue(5);
  });

  it("opens deck selector when Start Duel is clicked", () => {
    renderPage();
    fireEvent.click(screen.getByTestId("start-duel-btn"));
    expect(screen.getByTestId("deck-selector-dual")).toBeInTheDocument();
  });

  it("calls runAIvsAI when decks are selected in duel mode", async () => {
    mockRunAIvsAI.mockResolvedValue({
      winner: 0,
      winner_deck: "Deck Alpha",
      turns: 8,
      kill_method: "combat_damage",
      final_life: [12, 0],
      play_by_play: [],
    });
    renderPage();
    fireEvent.click(screen.getByTestId("start-duel-btn"));
    fireEvent.click(screen.getByTestId("select-decks"));
    await waitFor(() =>
      expect(mockRunAIvsAI).toHaveBeenCalledWith(1, 2),
    );
  });

  it("displays duel result card after successful duel", async () => {
    mockRunAIvsAI.mockResolvedValue({
      winner: 0,
      winner_deck: "Deck Alpha",
      turns: 8,
      kill_method: "combat_damage",
      final_life: [12, 0],
      play_by_play: [
        { turn: 1, player: 0, player_name: "Alpha", phase: "main1", description: "plays land" },
      ],
    });
    renderPage();
    fireEvent.click(screen.getByTestId("start-duel-btn"));
    fireEvent.click(screen.getByTestId("select-decks"));
    await waitFor(() =>
      expect(screen.getByTestId("duel-result")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("duel-winner")).toHaveTextContent("Deck Alpha");
    expect(screen.getByText("8")).toBeInTheDocument(); // turns
    expect(screen.getByText("combat_damage")).toBeInTheDocument();
    expect(screen.getByText("12 vs 0")).toBeInTheDocument();
  });

  it("toggles play-by-play log visibility", async () => {
    mockRunAIvsAI.mockResolvedValue({
      winner: 0,
      winner_deck: "Deck Alpha",
      turns: 5,
      kill_method: "combat_damage",
      final_life: [20, 0],
      play_by_play: [
        { turn: 1, player: 0, player_name: "Alpha", phase: "main1", description: "test" },
      ],
    });
    renderPage();
    fireEvent.click(screen.getByTestId("start-duel-btn"));
    fireEvent.click(screen.getByTestId("select-decks"));
    await waitFor(() =>
      expect(screen.getByTestId("toggle-play-by-play")).toBeInTheDocument(),
    );
    // Initially hidden
    expect(screen.queryByTestId("play-by-play-log")).not.toBeInTheDocument();
    // Click to show
    fireEvent.click(screen.getByTestId("toggle-play-by-play"));
    expect(screen.getByTestId("play-by-play-log")).toBeInTheDocument();
  });

  it("opens deck selector when Start Tournament is clicked", () => {
    renderPage();
    fireEvent.click(screen.getByTestId("tab-tournament"));
    fireEvent.click(screen.getByTestId("start-tournament-btn"));
    expect(screen.getByTestId("deck-selector-arena")).toBeInTheDocument();
  });

  it("calls runTournament when decks are selected", async () => {
    mockRunTournament.mockResolvedValue({
      deck_names: ["Deck A", "Deck B"],
      matchups: [],
      standings: [],
      total_games: 10,
    });
    renderPage();
    fireEvent.click(screen.getByTestId("tab-tournament"));
    fireEvent.click(screen.getByTestId("start-tournament-btn"));
    fireEvent.click(screen.getByTestId("select-decks"));
    await waitFor(() =>
      expect(mockRunTournament).toHaveBeenCalledWith([1, 2], 5),
    );
  });

  it("displays tournament results after successful tournament", async () => {
    mockRunTournament.mockResolvedValue({
      deck_names: ["Deck A", "Deck B"],
      matchups: [{ deck_a_idx: 0, deck_b_idx: 1, wins_a: 3, wins_b: 2, games_played: 5, avg_turns: 7 }],
      standings: [
        { deck_idx: 0, deck_name: "Deck A", wins: 3, losses: 2, win_rate: 0.6, avg_kill_turn: 7 },
        { deck_idx: 1, deck_name: "Deck B", wins: 2, losses: 3, win_rate: 0.4, avg_kill_turn: 8 },
      ],
      total_games: 5,
    });
    renderPage();
    fireEvent.click(screen.getByTestId("tab-tournament"));
    fireEvent.click(screen.getByTestId("start-tournament-btn"));
    fireEvent.click(screen.getByTestId("select-decks"));
    await waitFor(() =>
      expect(screen.getByTestId("tournament-results")).toBeInTheDocument(),
    );
  });

  it("shows error message when duel fails", async () => {
    mockError = "Connection failed";
    renderPage();
    expect(screen.getByTestId("arena-error")).toHaveTextContent("Connection failed");
  });
});
