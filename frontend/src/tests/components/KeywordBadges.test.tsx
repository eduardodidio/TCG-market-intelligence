import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import KeywordBadges, {
  KEYWORD_CONFIG,
  KEYWORD_DESCRIPTIONS,
} from "../../components/goldfish/KeywordBadges";

describe("KeywordBadges", () => {
  it("renders correct badge for a single keyword", () => {
    render(<KeywordBadges keywords={["flying"]} />);
    const badge = screen.getByTestId("keyword-badge-flying");
    expect(badge).toBeTruthy();
    expect(badge.textContent).toBe("Fly");
  });

  it("renders multiple badges", () => {
    render(<KeywordBadges keywords={["flying", "trample", "lifelink"]} />);
    expect(screen.getByTestId("keyword-badge-flying")).toBeTruthy();
    expect(screen.getByTestId("keyword-badge-trample")).toBeTruthy();
    expect(screen.getByTestId("keyword-badge-lifelink")).toBeTruthy();
  });

  it("shows +N overflow for more than 3 keywords", () => {
    render(
      <KeywordBadges
        keywords={["flying", "trample", "lifelink", "deathtouch", "menace"]}
      />,
    );
    const overflow = screen.getByTestId("keyword-overflow");
    expect(overflow).toBeTruthy();
    expect(overflow.textContent).toBe("+2");
    // Only 3 badges visible
    expect(screen.getByTestId("keyword-badge-flying")).toBeTruthy();
    expect(screen.getByTestId("keyword-badge-trample")).toBeTruthy();
    expect(screen.getByTestId("keyword-badge-lifelink")).toBeTruthy();
    // The overflow ones are NOT rendered as individual badges
    expect(screen.queryByTestId("keyword-badge-deathtouch")).toBeNull();
    expect(screen.queryByTestId("keyword-badge-menace")).toBeNull();
  });

  it("returns null for empty keywords array", () => {
    const { container } = render(<KeywordBadges keywords={[]} />);
    expect(container.innerHTML).toBe("");
  });

  it("returns null for undefined-like empty input", () => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const { container } = render(<KeywordBadges keywords={undefined as any} />);
    expect(container.innerHTML).toBe("");
  });

  it("applies correct Tailwind color classes per keyword", () => {
    const keywords = Object.keys(KEYWORD_CONFIG);
    render(<KeywordBadges keywords={keywords} />);
    // Only first 3 are visible as badges
    const first3 = keywords.slice(0, 3);
    for (const kw of first3) {
      const badge = screen.getByTestId(`keyword-badge-${kw}`);
      expect(badge.className).toContain(KEYWORD_CONFIG[kw].color);
    }
  });

  it("handles unknown keywords gracefully with fallback styling", () => {
    render(<KeywordBadges keywords={["ward"]} />);
    const badge = screen.getByTestId("keyword-badge-ward");
    expect(badge).toBeTruthy();
    // Falls back to gray and uppercase 3-char label
    expect(badge.className).toContain("bg-gray-600");
    expect(badge.textContent).toBe("WAR");
  });

  it("tooltip text includes keyword description for known keywords", () => {
    render(<KeywordBadges keywords={["flying"]} />);
    const badge = screen.getByTestId("keyword-badge-flying");
    const title = badge.getAttribute("title") ?? "";
    expect(title).toContain("Flying");
    expect(title).toContain(KEYWORD_DESCRIPTIONS["flying"]);
  });

  it("overflow badge tooltip lists hidden keyword names", () => {
    render(
      <KeywordBadges
        keywords={["flying", "trample", "lifelink", "deathtouch", "menace"]}
      />,
    );
    const overflow = screen.getByTestId("keyword-overflow");
    const title = overflow.getAttribute("title") ?? "";
    expect(title).toContain("Deathtouch");
    expect(title).toContain("Menace");
  });

  it("renders exactly max 3 visible badges when given exactly 3", () => {
    render(<KeywordBadges keywords={["flying", "trample", "lifelink"]} />);
    expect(screen.queryByTestId("keyword-overflow")).toBeNull();
    expect(screen.getByTestId("keyword-badge-flying")).toBeTruthy();
    expect(screen.getByTestId("keyword-badge-trample")).toBeTruthy();
    expect(screen.getByTestId("keyword-badge-lifelink")).toBeTruthy();
  });
});
