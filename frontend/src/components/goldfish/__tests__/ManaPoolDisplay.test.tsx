import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import ManaPoolDisplay from '../ManaPoolDisplay';

describe('ManaPoolDisplay', () => {
  it('renders mana counts for non-zero colors', () => {
    render(<ManaPoolDisplay pool={{ W: 2, U: 1, B: 0, R: 0, G: 0, C: 0 }} />);
    expect(screen.getByText('2')).toBeInTheDocument();
    expect(screen.getByText('1')).toBeInTheDocument();
  });

  it('shows total mana', () => {
    render(<ManaPoolDisplay pool={{ W: 2, U: 1, B: 0, R: 0, G: 0, C: 0 }} />);
    expect(screen.getByText('(3)')).toBeInTheDocument();
  });

  it('returns null when pool is all zeros', () => {
    const { container } = render(
      <ManaPoolDisplay pool={{ W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 }} />
    );
    expect(container.firstChild).toBeNull();
  });

  it('renders all 6 colors when non-zero', () => {
    render(<ManaPoolDisplay pool={{ W: 1, U: 1, B: 1, R: 1, G: 1, C: 1 }} />);
    expect(screen.getByText('(6)')).toBeInTheDocument();
    // 6 colored circles
    const circles = screen.getAllByTitle(/White|Blue|Black|Red|Green|Colorless/);
    expect(circles.length).toBe(6);
  });
});
