import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import LandColorBadge from '../LandColorBadge';

describe('LandColorBadge', () => {
  it('renders single color dot', () => {
    render(<LandColorBadge produces={['W']} />);
    expect(screen.getByTitle('W')).toBeInTheDocument();
  });

  it('renders multiple color dots', () => {
    render(<LandColorBadge produces={['W', 'U']} />);
    expect(screen.getByTitle('W')).toBeInTheDocument();
    expect(screen.getByTitle('U')).toBeInTheDocument();
  });

  it('renders colorless dot', () => {
    render(<LandColorBadge produces={['C']} />);
    expect(screen.getByTitle('C')).toBeInTheDocument();
  });

  it('returns null for empty produces', () => {
    const { container } = render(<LandColorBadge produces={[]} />);
    expect(container.firstChild).toBeNull();
  });
});
