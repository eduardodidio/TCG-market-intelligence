import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Mock react-i18next
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => {
      if (params) return `${key}:${JSON.stringify(params)}`;
      return key;
    },
  }),
}));

// Mock framer-motion
vi.mock("framer-motion", () => ({
  motion: {
    div: ({ children, ...props }: Record<string, unknown>) => {
      const { initial, animate, transition, variants, ...rest } = props;
      void initial;
      void animate;
      void transition;
      void variants;
      return <div {...rest}>{children as React.ReactNode}</div>;
    },
  },
  AnimatePresence: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

// --- Mock duel state ---
function makeCard(overrides: Record<string, unknown>) {
  return {
    instance_id: "default",
    name: "Card",
    power: null,
    toughness: null,
    type_line: null,
    is_land: false,
    tapped: false,
    mana_cost: null,
    image_uri: null,
    cmc: 0,
    is_commander: false,
    face_down: false,
    counters: {},
    attached_to: null,
    keywords: [],
    ...overrides,
  };
}

const mockPlayer = {
  life: 40,
  poison: 0,
  library_count: 90,
  hand: [
    makeCard({ instance_id: "h1", name: "Sol Ring", type_line: "Artifact", mana_cost: "{1}" }),
  ],
  hand_count: 1,
  battlefield: [
    makeCard({ instance_id: "c1", name: "Llanowar Elves", power: "1", toughness: "1", type_line: "Creature - Elf", mana_cost: "{G}" }),
    makeCard({ instance_id: "l1", name: "Forest", type_line: "Basic Land", is_land: true, mana_cost: "" }),
  ],
  graveyard: [],
  command_zone: [],
  exile: [],
  mana_pool: {},
};

const mockOpponent = {
  life: 40,
  poison: 0,
  library_count: 88,
  hand: [],
  hand_count: 3,
  battlefield: [
    makeCard({ instance_id: "oc1", name: "Bird of Paradise", power: "0", toughness: "1", type_line: "Creature - Bird", mana_cost: "{G}", keywords: ["flying"] }),
    makeCard({ instance_id: "oc2", name: "Grizzly Bears", power: "2", toughness: "2", type_line: "Creature - Bear", mana_cost: "{1}{G}" }),
  ],
  graveyard: [],
  command_zone: [],
  exile: [],
  mana_pool: {},
};

const mockState = {
  session_id: "test-session",
  turn: 3,
  phase: "main1",
  active_player: 0,
  game_over: false,
  winner: null,
  players: [mockPlayer, mockOpponent],
  combat: null,
  action_log: ["Turn 1: Draw", "Turn 2: Play land"],
};

let mockDuelState = mockState;
let mockLoading = false;
let mockError: string | null = null;

vi.mock("../../api/duel", () => ({
  useDuel: () => ({
    state: mockDuelState,
    loading: mockLoading,
    error: mockError,
    playerNames: ["You", "Opponent"],
    startDuel: vi.fn(),
    doAction: vi.fn(),
    declareAttackers: vi.fn(),
    resolveCombat: vi.fn(),
    endTurn: vi.fn(),
    concede: vi.fn(),
  }),
}));

// Mock goldfish components that are not under test
vi.mock("../../components/goldfish/DeckSelector", () => ({
  default: () => <div data-testid="deck-selector">DeckSelector</div>,
}));

vi.mock("../../components/goldfish/ActionLog", () => ({
  default: ({ actions }: { actions: string[] }) => (
    <div data-testid="action-log">{actions.length} actions</div>
  ),
}));

vi.mock("../../components/goldfish/DuelAuditPanel", () => ({
  default: () => <div data-testid="audit-panel">Audit</div>,
}));

vi.mock("../../components/goldfish/CombatZone", () => ({
  default: () => <div data-testid="combat-zone">CombatZone</div>,
}));

// Keep real implementations for components we are testing
// OpponentBoard, DuelControls, PlaymatZone, CardToken, AnimatedCard are NOT mocked

import DuelPage from "../../pages/DuelPage";

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/goldfish/duel"]}>
      <DuelPage />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  mockDuelState = { ...mockState };
  mockLoading = false;
  mockError = null;
});

describe("DuelPage mobile responsive", () => {
  it("controls bar has fixed positioning classes for mobile", () => {
    renderPage();
    const controls = screen.getByTestId("duel-controls");
    expect(controls.className).toContain("fixed");
    expect(controls.className).toContain("bottom-0");
    expect(controls.className).toContain("left-0");
    expect(controls.className).toContain("right-0");
    // On sm: breakpoint it becomes relative
    expect(controls.className).toContain("sm:relative");
  });

  it("touch target buttons meet 44px minimum size", () => {
    renderPage();
    const attackBtn = screen.getByTestId("attack-all-btn");
    const endTurnBtn = screen.getByTestId("end-turn-btn");
    const concedeBtn = screen.getByTestId("concede-btn");

    for (const btn of [attackBtn, endTurnBtn, concedeBtn]) {
      expect(btn.className).toContain("min-h-[44px]");
      expect(btn.className).toContain("min-w-[44px]");
    }
  });

  it("battlefield grid uses responsive column classes", () => {
    renderPage();
    // The page-level battlefield (player's board) should contain grid classes
    // We check by querying the duel-controls' parent container
    const container = screen.getByTestId("duel-controls").closest("[class*='touch-manipulation']");
    expect(container).toBeTruthy();
    // Look for grid classes in the page HTML
    const html = container!.innerHTML;
    expect(html).toContain("grid-cols-3");
    expect(html).toContain("sm:grid-cols-4");
    expect(html).toContain("md:grid-cols-6");
  });

  it("keyboard shortcut hints have hidden sm:inline classes", () => {
    renderPage();
    const hints = screen.getAllByTestId("shortcut-hint");
    expect(hints.length).toBeGreaterThanOrEqual(2);
    for (const hint of hints) {
      expect(hint.className).toContain("hidden");
      expect(hint.className).toContain("sm:inline");
    }
  });

  it("hand zone has overflow-x-auto for horizontal scrolling", () => {
    renderPage();
    const handZone = screen.getByTestId("hand-zone");
    expect(handZone.className).toContain("overflow-x-auto");
  });

  it("opponent board shows collapsible summary on mobile", () => {
    renderPage();
    const summary = screen.getByTestId("opponent-summary");
    expect(summary).toBeTruthy();
    // Summary is visible (sm:hidden means visible on mobile viewport)
    expect(summary.className).toContain("sm:hidden");

    // The toggle button exists
    const toggle = screen.getByTestId("opponent-expand-toggle");
    expect(toggle).toBeTruthy();
    // Contains creature count info
    expect(toggle.textContent).toContain("2");
    expect(toggle.textContent).toContain("duel.creatures");
  });

  it("opponent board detail is hidden by default on mobile (collapsed)", () => {
    renderPage();
    const detail = screen.getByTestId("opponent-board-detail");
    // Default state: hidden on mobile, visible on desktop (sm:block)
    expect(detail.className).toContain("hidden");
    expect(detail.className).toContain("sm:block");
  });

  it("main container has touch-manipulation class", () => {
    renderPage();
    const container = screen.getByTestId("duel-controls").closest("[class*='touch-manipulation']");
    expect(container).toBeTruthy();
    expect(container!.className).toContain("touch-manipulation");
  });

  it("playmat area adds bottom padding to avoid fixed controls overlap on mobile", () => {
    renderPage();
    // The playmat div should have pb-24 for mobile and sm:pb-3 for desktop
    const container = screen.getByTestId("duel-controls").closest("[class*='touch-manipulation']");
    const html = container!.innerHTML;
    expect(html).toContain("pb-24");
    expect(html).toContain("sm:pb-3");
  });
});
