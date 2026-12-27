import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { createElement, forwardRef, type ReactNode, type Ref } from "react";

// Mock framer-motion to inspect props without actual animations
vi.mock("framer-motion", () => {
  const motionDiv = forwardRef(
    (
      props: Record<string, unknown> & { children?: ReactNode },
      ref: Ref<HTMLDivElement>,
    ) => {
      const {
        children,
        animate,
        initial,
        exit,
        transition,
        className,
        layoutId,
        layout: _layout,
        ...rest
      } = props;
      return createElement(
        "div",
        {
          ref,
          className: className as string,
          "data-testid": rest["data-testid"] as string,
          "data-animate": JSON.stringify(animate),
          "data-initial": JSON.stringify(initial),
          "data-exit": JSON.stringify(exit),
          "data-transition": JSON.stringify(transition),
          "data-layout-id": layoutId as string,
        },
        children,
      );
    },
  );

  const AnimatePresence = ({ children }: { children: ReactNode }) =>
    createElement("div", { "data-testid": "animate-presence" }, children);

  return { motion: { div: motionDiv }, AnimatePresence };
});

import AnimatedCard, {
  AnimatePresence,
} from "../../components/goldfish/AnimatedCard";

describe("AnimatedCard", () => {
  it("renders children correctly", () => {
    render(
      <AnimatedCard>
        <span data-testid="child">Hello</span>
      </AnimatedCard>,
    );
    expect(screen.getByTestId("child")).toBeTruthy();
    expect(screen.getByTestId("child").textContent).toBe("Hello");
  });

  it("applies tapped rotation in animate state", () => {
    render(
      <AnimatedCard tapped>
        <span>Card</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    const animate = JSON.parse(el.getAttribute("data-animate") ?? "{}");
    expect(animate.rotate).toBe(90);
  });

  it("does not rotate when untapped", () => {
    render(
      <AnimatedCard tapped={false}>
        <span>Card</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    const animate = JSON.parse(el.getAttribute("data-animate") ?? "{}");
    expect(animate.rotate).toBe(0);
  });

  it("AnimatePresence wraps children", () => {
    render(
      <AnimatePresence>
        <AnimatedCard key="a">
          <span>A</span>
        </AnimatedCard>
      </AnimatePresence>,
    );
    expect(screen.getByTestId("animate-presence")).toBeTruthy();
    expect(screen.getByTestId("animated-card")).toBeTruthy();
  });

  it("attack variant changes y position", () => {
    render(
      <AnimatedCard attacking>
        <span>Attacker</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    const animate = JSON.parse(el.getAttribute("data-animate") ?? "{}");
    expect(animate.y).toBe(-12);
  });

  it("default state has no rotation and y=0", () => {
    render(
      <AnimatedCard>
        <span>Default</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    const animate = JSON.parse(el.getAttribute("data-animate") ?? "{}");
    expect(animate.rotate).toBe(0);
    expect(animate.y).toBe(0);
    expect(animate.opacity).toBe(1);
    expect(animate.scale).toBe(1);
  });

  it("passes className through", () => {
    render(
      <AnimatedCard className="my-custom-class">
        <span>Card</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    expect(el.className).toContain("my-custom-class");
  });

  it("renders with layoutId", () => {
    render(
      <AnimatedCard layoutId="card-123">
        <span>Card</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    expect(el.getAttribute("data-layout-id")).toBe("card-123");
  });

  it("sets initial with scale and opacity for enter animation", () => {
    render(
      <AnimatedCard>
        <span>Card</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    const initial = JSON.parse(el.getAttribute("data-initial") ?? "{}");
    expect(initial.opacity).toBe(0);
    expect(initial.scale).toBe(0.85);
  });

  it("sets exit animation with scale down", () => {
    render(
      <AnimatedCard>
        <span>Card</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    const exit = JSON.parse(el.getAttribute("data-exit") ?? "{}");
    expect(exit.opacity).toBe(0);
    expect(exit.scale).toBe(0.85);
  });

  it("both tapped and attacking can be combined", () => {
    render(
      <AnimatedCard tapped attacking>
        <span>TappedAttacker</span>
      </AnimatedCard>,
    );
    const el = screen.getByTestId("animated-card");
    const animate = JSON.parse(el.getAttribute("data-animate") ?? "{}");
    expect(animate.rotate).toBe(90);
    expect(animate.y).toBe(-12);
  });
});
