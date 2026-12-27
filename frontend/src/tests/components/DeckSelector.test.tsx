import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import DeckSelector from '../../components/goldfish/DeckSelector';
import DeckSlot from '../../components/goldfish/DeckSlot';

// Mock react-i18next
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, opts?: Record<string, unknown>) =>
      (opts?.defaultValue as string) ?? key,
  }),
}));

const mockDecks = [
  { id: 1, name: 'Atraxa Deck', total_cards: 100 },
  { id: 2, name: 'Korvold Deck', total_cards: 100 },
  { id: 3, name: 'Edgar Deck', total_cards: 99 },
  { id: 4, name: 'Muldrotha Deck', total_cards: 100 },
];

// Mock apiGet
vi.mock('../../api/client', () => ({
  apiGet: vi.fn(() => Promise.resolve({ data: mockDecks })),
}));

describe('DeckSelector', () => {
  const baseProps = {
    onSelect: vi.fn(),
    onImportText: vi.fn(),
    onClose: vi.fn(),
    onSelectMultiple: vi.fn(),
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders single mode by default (backward compat)', async () => {
    render(<DeckSelector {...baseProps} />);

    // Should show the "Start Goldfish" title
    await waitFor(() => {
      expect(screen.getByText('Start Goldfish')).toBeInTheDocument();
    });

    // Should show deck list
    await waitFor(() => {
      expect(screen.getByText('Atraxa Deck')).toBeInTheDocument();
    });

    // Should have tabs (My Decks / Import Text)
    expect(screen.getByText('My Decks')).toBeInTheDocument();
    expect(screen.getByText('Import Text')).toBeInTheDocument();
  });

  it('dual mode renders two columns with player labels', async () => {
    render(<DeckSelector {...baseProps} mode="dual" />);

    await waitFor(() => {
      expect(screen.getByText('Start Duel')).toBeInTheDocument();
    });

    // Should have dual columns
    expect(screen.getByTestId('dual-columns')).toBeInTheDocument();

    // Should have Player A and Player B labels
    expect(screen.getByText('deckSelector.playerA')).toBeInTheDocument();
    expect(screen.getByText('deckSelector.playerB')).toBeInTheDocument();

    // Should have two selects
    expect(screen.getByTestId('select-player-a')).toBeInTheDocument();
    expect(screen.getByTestId('select-player-b')).toBeInTheDocument();
  });

  it('dual mode Start Duel button disabled until both decks selected', async () => {
    render(<DeckSelector {...baseProps} mode="dual" />);

    await waitFor(() => {
      expect(screen.getByTestId('start-duel-btn')).toBeInTheDocument();
    });

    const btn = screen.getByTestId('start-duel-btn');
    expect(btn).toBeDisabled();

    // Select Player A
    fireEvent.change(screen.getByTestId('select-player-a'), { target: { value: '1' } });
    expect(btn).toBeDisabled();

    // Select Player B
    fireEvent.change(screen.getByTestId('select-player-b'), { target: { value: '2' } });
    expect(btn).not.toBeDisabled();

    // Click start
    fireEvent.click(btn);
    expect(baseProps.onSelectMultiple).toHaveBeenCalledWith([1, 2]);
  });

  it('arena mode allows 2-4 deck selections and shows start button', async () => {
    render(<DeckSelector {...baseProps} mode="arena" />);

    await waitFor(() => {
      expect(screen.getByText('Start Tournament')).toBeInTheDocument();
    });

    const startBtn = screen.getByTestId('start-tournament-btn');
    expect(startBtn).toBeDisabled();

    // Should show min decks hint
    expect(screen.getByText('deckSelector.minDecks')).toBeInTheDocument();

    // Add first deck
    const addSelect = screen.getByTestId('arena-add-select');
    fireEvent.change(addSelect, { target: { value: '1' } });

    await waitFor(() => {
      expect(screen.getByTestId('deck-slot-1')).toBeInTheDocument();
    });

    // Still disabled (need 2)
    expect(startBtn).toBeDisabled();

    // Add second deck
    const addSelect2 = screen.getByTestId('arena-add-select');
    fireEvent.change(addSelect2, { target: { value: '2' } });

    await waitFor(() => {
      expect(screen.getByTestId('deck-slot-2')).toBeInTheDocument();
    });

    // Now enabled
    expect(startBtn).not.toBeDisabled();

    // Click start
    fireEvent.click(startBtn);
    expect(baseProps.onSelectMultiple).toHaveBeenCalledWith([1, 2]);
  });

  it('arena mode remove button removes a deck slot', async () => {
    render(<DeckSelector {...baseProps} mode="arena" />);

    await waitFor(() => {
      expect(screen.getByTestId('arena-add-select')).toBeInTheDocument();
    });

    // Add two decks
    fireEvent.change(screen.getByTestId('arena-add-select'), { target: { value: '1' } });
    await waitFor(() => expect(screen.getByTestId('deck-slot-1')).toBeInTheDocument());

    fireEvent.change(screen.getByTestId('arena-add-select'), { target: { value: '2' } });
    await waitFor(() => expect(screen.getByTestId('deck-slot-2')).toBeInTheDocument());

    // Remove first deck
    fireEvent.click(screen.getByTestId('deck-slot-remove-1'));

    await waitFor(() => {
      expect(screen.queryByTestId('deck-slot-1')).not.toBeInTheDocument();
    });
    expect(screen.getByTestId('deck-slot-2')).toBeInTheDocument();
  });
});

describe('DeckSlot', () => {
  it('renders deck info and remove button', () => {
    const onRemove = vi.fn();
    const deck = { id: 42, name: 'Test Deck', total_cards: 99 };

    render(<DeckSlot deck={deck} onRemove={onRemove} />);

    expect(screen.getByText('Test Deck')).toBeInTheDocument();
    expect(screen.getByText('99 cards')).toBeInTheDocument();
    expect(screen.getByTestId('deck-slot-42')).toBeInTheDocument();

    // Click remove
    fireEvent.click(screen.getByTestId('deck-slot-remove-42'));
    expect(onRemove).toHaveBeenCalledTimes(1);
  });
});
