import { describe, it, expect, vi, beforeAll } from "vitest";
import { render, screen } from "@testing-library/react";
import PlayByPlayLog from "../../components/goldfish/PlayByPlayLog";

// Mock scrollIntoView (not available in jsdom)
beforeAll(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

// Mock react-i18next
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("PlayByPlayLog", () => {
  it("renders keyword text in play-by-play descriptions", () => {
    const entries = [
      {
        turn: 1,
        player: 0,
        player_name: "Deck A",
        phase: "main",
        description: "Attacked with Dragon (flying, trample).",
      },
    ];
    render(<PlayByPlayLog entries={entries} />);
    // The keyword names should be rendered as highlighted spans
    const highlights = screen.getAllByTestId("keyword-highlight");
    const texts = highlights.map((el) => el.textContent);
    expect(texts).toContain("flying");
    expect(texts).toContain("trample");
  });

  it("renders plain description without keyword highlights when none present", () => {
    const entries = [
      {
        turn: 1,
        player: 0,
        player_name: "Deck A",
        phase: "main",
        description: "Played Forest. Cast Bear.",
      },
    ];
    render(<PlayByPlayLog entries={entries} />);
    const highlights = screen.queryAllByTestId("keyword-highlight");
    expect(highlights.length).toBe(0);
    // Full text still rendered
    expect(screen.getByTestId("play-by-play-log").textContent).toContain(
      "Played Forest. Cast Bear.",
    );
  });

  it("renders empty state when no entries", () => {
    render(<PlayByPlayLog entries={[]} />);
    expect(screen.getByTestId("play-by-play-empty")).toBeTruthy();
  });

  it("highlights lifelink keyword in description", () => {
    const entries = [
      {
        turn: 2,
        player: 1,
        player_name: "Deck B",
        phase: "main",
        description: "Attacked with Angel (flying, lifelink).",
      },
    ];
    render(<PlayByPlayLog entries={entries} />);
    const highlights = screen.getAllByTestId("keyword-highlight");
    const texts = highlights.map((el) => el.textContent);
    expect(texts).toContain("lifelink");
    expect(texts).toContain("flying");
  });
});
