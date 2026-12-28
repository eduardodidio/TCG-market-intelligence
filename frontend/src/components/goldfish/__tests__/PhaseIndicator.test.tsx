import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import PhaseIndicator, { ALL_PHASES } from '../PhaseIndicator';

describe('PhaseIndicator', () => {
  it('renders Main 1 phase', () => {
    render(<PhaseIndicator phase="main1" />);
    expect(screen.getByTestId('phase-label')).toHaveTextContent('Main 1');
  });

  it('renders combat phase with red styling', () => {
    render(<PhaseIndicator phase="combat_begin" />);
    expect(screen.getByTestId('phase-label')).toHaveTextContent('Combat');
    const icon = screen.getByTestId('phase-icon');
    expect(icon.className).toContain('text-red');
  });

  it('renders phase icon element', () => {
    render(<PhaseIndicator phase="draw" />);
    const icon = screen.getByTestId('phase-icon');
    expect(icon).toBeInTheDocument();
    expect(icon.textContent).not.toBe('');
  });

  it('shows mana drain indicator when manaPoolEmpty is true', () => {
    render(<PhaseIndicator phase="main1" manaPoolEmpty />);
    expect(screen.getByTestId('mana-drain')).toBeInTheDocument();
  });

  it('hides mana drain indicator when manaPoolEmpty is false', () => {
    render(<PhaseIndicator phase="main1" manaPoolEmpty={false} />);
    expect(screen.queryByTestId('mana-drain')).not.toBeInTheDocument();
  });

  it('hides mana drain indicator when manaPoolEmpty is undefined', () => {
    render(<PhaseIndicator phase="main1" />);
    expect(screen.queryByTestId('mana-drain')).not.toBeInTheDocument();
  });

  it.each(ALL_PHASES)('renders a label for phase "%s"', (phase) => {
    render(<PhaseIndicator phase={phase} />);
    const label = screen.getByTestId('phase-label');
    expect(label.textContent).not.toBe('');
    expect(label.textContent).not.toBe(phase); // human-readable, not raw key
  });

  it('falls back gracefully for unknown phase', () => {
    render(<PhaseIndicator phase="unknown_phase" />);
    const icon = screen.getByTestId('phase-icon');
    expect(icon).toHaveTextContent('?');
    expect(screen.getByTestId('phase-label')).toHaveTextContent('unknown_phase');
  });

  it('has data-testid on root element', () => {
    render(<PhaseIndicator phase="end" />);
    expect(screen.getByTestId('phase-indicator')).toBeInTheDocument();
  });
});
