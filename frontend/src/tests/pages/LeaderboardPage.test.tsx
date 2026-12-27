import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LeaderboardPage from "../../pages/LeaderboardPage";
import type { LeaderboardEntry, GameResult } from "../../api/duel";

// Mock react-i18next
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// Defaults for hooks
let mockLeaderboard: LeaderboardEntry[] = [];
let mockGames: GameResult[] = [];
let mockLbLoading = false;
let mockLbError: string | null = null;
let mockGamesLoading = false;
let mockGamesError: string | null = null;
const mockLbRefetch = vi.fn();
const mockGamesRefetch = vi.fn();

vi.mock("../../api/duel", () => ({
  useLeaderboard: () => ({
    data: mockLeaderboard,
    loading: mockLbLoading,
    error: mockLbError,
    refetch: mockLbRefetch,
  }),
  useGameHistory: () => ({
    data: mockGames,
    loading: mockGamesLoading,
    error: mockGamesError,
    refetch: mockGamesRefetch,
  }),
}));

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/goldfish/leaderboard"]}>
      <LeaderboardPage />
    </MemoryRouter>,
  );
}

const sampleLeaderboard: LeaderboardEntry[] = [
  { rank: 1, deck_id: 10, deck_name: "Atraxa", wins: 8, losses: 2, win_rate: 80.0 },
  { rank: 2, deck_id: 20, deck_name: "Korvold", wins: 5, losses: 5, win_rate: 50.0 },
  { rank: 3, deck_id: null, deck_name: "Edgar", wins: 1, losses: 9, win_rate: 10.0 },
];

const sampleGames: GameResult[] = [
  {
    id: 1,
    game_type: "duel",
    deck_a_name: "Atraxa",
    deck_b_name: "Korvold",
    winner_idx: 0,
    kill_method: "commander_damage",
    total_turns: 12,
    difficulty: "basic",
    played_at: new Date(Date.now() - 3600_000).toISOString(),
  },
  {
    id: 2,
    game_type: "tournament",
    deck_a_name: "Edgar",
    deck_b_name: "Muldrotha",
    winner_idx: 1,
    kill_method: null,
    total_turns: 8,
    difficulty: "advanced",
    played_at: new Date(Date.now() - 86400_000).toISOString(),
  },
  {
    id: 3,
    game_type: "ai_vs_ai",
    deck_a_name: "Korvold",
    deck_b_name: null,
    winner_idx: null,
    kill_method: null,
    total_turns: 20,
    difficulty: "basic",
    played_at: new Date(Date.now() - 7200_000).toISOString(),
  },
];

describe("LeaderboardPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockLeaderboard = [];
    mockGames = [];
    mockLbLoading = false;
    mockLbError = null;
    mockGamesLoading = false;
    mockGamesError = null;
  });

  it("renders the page with breadcrumb", () => {
    mockLeaderboard = sampleLeaderboard;
    mockGames = sampleGames;
    renderPage();

    expect(screen.getByTestId("leaderboard-page")).toBeInTheDocument();
    // Breadcrumb should contain GoldFish (renders twice: mobile back + desktop link)
    const goldfishElements = screen.getAllByText("GoldFish");
    expect(goldfishElements.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByTestId("breadcrumb")).toBeInTheDocument();
  });

  it("renders leaderboard table with mock data", () => {
    mockLeaderboard = sampleLeaderboard;
    mockGames = [];
    renderPage();

    expect(screen.getByTestId("leaderboard-table")).toBeInTheDocument();
    expect(screen.getByText("Atraxa")).toBeInTheDocument();
    expect(screen.getByText("Korvold")).toBeInTheDocument();
    expect(screen.getByText("Edgar")).toBeInTheDocument();
  });

  it("renders table headers", () => {
    mockLeaderboard = sampleLeaderboard;
    mockGames = [];
    renderPage();

    expect(screen.getByText("leaderboard.rank")).toBeInTheDocument();
    expect(screen.getByText("leaderboard.deckName")).toBeInTheDocument();
    expect(screen.getByText("leaderboard.wins")).toBeInTheDocument();
    expect(screen.getByText("leaderboard.losses")).toBeInTheDocument();
    expect(screen.getByText("leaderboard.winRate")).toBeInTheDocument();
  });

  it("renders recent games list", () => {
    mockLeaderboard = [];
    mockGames = sampleGames;
    renderPage();

    expect(screen.getByTestId("recent-games-list")).toBeInTheDocument();
    expect(screen.getByTestId("game-row-1")).toBeInTheDocument();
    expect(screen.getByTestId("game-row-2")).toBeInTheDocument();
    expect(screen.getByTestId("game-row-3")).toBeInTheDocument();
  });

  it("win rate coloring: green for >60%", () => {
    mockLeaderboard = sampleLeaderboard;
    mockGames = [];
    renderPage();

    const winrateValue = screen.getByTestId("winrate-value-1");
    expect(winrateValue.textContent).toBe("80.0%");
    expect(winrateValue.className).toContain("text-emerald-400");
  });

  it("win rate coloring: yellow for 40-60%", () => {
    mockLeaderboard = sampleLeaderboard;
    mockGames = [];
    renderPage();

    const winrateValue = screen.getByTestId("winrate-value-2");
    expect(winrateValue.textContent).toBe("50.0%");
    expect(winrateValue.className).toContain("text-yellow-400");
  });

  it("win rate coloring: red for <40%", () => {
    mockLeaderboard = sampleLeaderboard;
    mockGames = [];
    renderPage();

    const winrateValue = screen.getByTestId("winrate-value-3");
    expect(winrateValue.textContent).toBe("10.0%");
    expect(winrateValue.className).toContain("text-red-400");
  });

  it("empty state displayed when no data", () => {
    mockLeaderboard = [];
    mockGames = [];
    renderPage();

    expect(screen.getByText("leaderboard.emptyTitle")).toBeInTheDocument();
    expect(screen.getByText("leaderboard.noGames")).toBeInTheDocument();
  });

  it("game type badges show correctly", () => {
    mockLeaderboard = [];
    mockGames = sampleGames;
    renderPage();

    const duelBadge = screen.getByTestId("game-type-badge-1");
    expect(duelBadge.textContent).toBe("Duel");
    expect(duelBadge.className).toContain("bg-blue-500");

    const tournamentBadge = screen.getByTestId("game-type-badge-2");
    expect(tournamentBadge.textContent).toBe("Tournament");
    expect(tournamentBadge.className).toContain("bg-amber-500");

    const aiBadge = screen.getByTestId("game-type-badge-3");
    expect(aiBadge.textContent).toBe("AI vs AI");
    expect(aiBadge.className).toContain("bg-purple-500");
  });

  it("loading state shows spinner", () => {
    mockLbLoading = true;
    renderPage();

    expect(screen.getByText("common.loading")).toBeInTheDocument();
    expect(screen.queryByTestId("leaderboard-page")).not.toBeInTheDocument();
  });

  it("deck name links navigate correctly when deck_id exists", () => {
    mockLeaderboard = sampleLeaderboard;
    mockGames = [];
    renderPage();

    // Atraxa has deck_id=10
    const link = screen.getByTestId("deck-link-10");
    expect(link).toBeInTheDocument();
    expect(link.getAttribute("href")).toBe("/decks/10");

    // Edgar has deck_id=null — should not be a link
    expect(screen.queryByTestId("deck-link-null")).not.toBeInTheDocument();
    // But the name should still appear
    expect(screen.getByText("Edgar")).toBeInTheDocument();
  });

  it("relative time displays for recent games", () => {
    mockLeaderboard = [];
    mockGames = sampleGames;
    renderPage();

    // Game 1 was 1h ago
    const time1 = screen.getByTestId("game-time-1");
    expect(time1.textContent).toMatch(/1h ago/);

    // Game 2 was 1d ago
    const time2 = screen.getByTestId("game-time-2");
    expect(time2.textContent).toMatch(/1d ago/);
  });

  it("error state shows error banner", () => {
    mockLbError = "Network failure";
    renderPage();

    expect(screen.getByText("Network failure")).toBeInTheDocument();
    expect(screen.queryByTestId("leaderboard-page")).not.toBeInTheDocument();
  });

  it("winner deck name is highlighted in bold", () => {
    mockLeaderboard = [];
    mockGames = sampleGames;
    renderPage();

    // Game 1: winner_idx=0 → deck_a_name "Atraxa" should be bold
    const gameRow1 = screen.getByTestId("game-row-1");
    const boldElements = gameRow1.querySelectorAll(".font-bold");
    expect(boldElements.length).toBeGreaterThanOrEqual(1);
    const boldNames = Array.from(boldElements).map((el) => el.textContent);
    expect(boldNames).toContain("Atraxa");
  });
});
