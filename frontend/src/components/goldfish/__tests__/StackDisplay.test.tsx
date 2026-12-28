import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import StackDisplay from '../StackDisplay';

const mockItems = [
  {
    item_id: '1',
    item_type: 'spell',
    card_name: 'Lightning Bolt',
    controller: 0,
    targets: [],
    is_counterable: true,
    mana_cost_str: '{R}',
    details: '',
  },
  {
    item_id: '2',
    item_type: 'spell',
    card_name: 'Counterspell',
    controller: 1,
    targets: ['1'],
    is_counterable: true,
    mana_cost_str: '{U}{U}',
    details: '',
  },
];

describe('StackDisplay', () => {
  it('renders stack items', () => {
    render(
      <StackDisplay
        items={mockItems}
        priorityPlayer={0}
        currentPlayer={0}
        onPassPriority={() => {}}
      />
    );
    expect(screen.getByText('Lightning Bolt')).toBeInTheDocument();
    expect(screen.getByText('Counterspell')).toBeInTheDocument();
  });

  it('shows stack count', () => {
    render(
      <StackDisplay
        items={mockItems}
        priorityPlayer={0}
        currentPlayer={0}
        onPassPriority={() => {}}
      />
    );
    expect(screen.getByText('Stack (2)')).toBeInTheDocument();
  });

  it('shows Pass Priority button when player has priority', () => {
    render(
      <StackDisplay
        items={mockItems}
        priorityPlayer={0}
        currentPlayer={0}
        onPassPriority={() => {}}
      />
    );
    expect(screen.getByText('Pass Priority')).toBeInTheDocument();
  });

  it('hides Pass Priority when not player priority', () => {
    render(
      <StackDisplay
        items={mockItems}
        priorityPlayer={1}
        currentPlayer={0}
        onPassPriority={() => {}}
      />
    );
    expect(screen.queryByText('Pass Priority')).not.toBeInTheDocument();
  });

  it('calls onPassPriority when button clicked', () => {
    const handler = vi.fn();
    render(
      <StackDisplay
        items={mockItems}
        priorityPlayer={0}
        currentPlayer={0}
        onPassPriority={handler}
      />
    );
    fireEvent.click(screen.getByText('Pass Priority'));
    expect(handler).toHaveBeenCalled();
  });

  it('returns null when items is empty', () => {
    const { container } = render(
      <StackDisplay
        items={[]}
        priorityPlayer={0}
        currentPlayer={0}
        onPassPriority={() => {}}
      />
    );
    expect(container.firstChild).toBeNull();
  });
});
