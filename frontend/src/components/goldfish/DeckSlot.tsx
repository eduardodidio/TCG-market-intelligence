import { useTranslation } from 'react-i18next';

interface Deck {
  id: number;
  name: string;
  total_cards: number;
}

interface DeckSlotProps {
  deck: Deck;
  onRemove: () => void;
  onClick?: () => void;
}

export default function DeckSlot({ deck, onRemove, onClick }: DeckSlotProps) {
  const { t } = useTranslation();

  return (
    <div
      data-testid={`deck-slot-${deck.id}`}
      className="relative flex items-center gap-3 px-4 py-3 rounded-lg bg-gray-800 border border-gray-600 group cursor-pointer hover:border-amber-500/50 transition-colors"
      onClick={onClick}
    >
      {/* Deck icon */}
      <div className="w-10 h-10 rounded-lg bg-gray-700 flex items-center justify-center text-amber-400 font-bold text-sm flex-shrink-0">
        {deck.name.charAt(0).toUpperCase()}
      </div>

      {/* Info */}
      <div className="flex-1 min-w-0">
        <div className="text-white font-medium text-sm truncate">{deck.name}</div>
        <div className="text-gray-400 text-xs">{deck.total_cards} cards</div>
      </div>

      {/* Remove button */}
      <button
        data-testid={`deck-slot-remove-${deck.id}`}
        onClick={(e) => {
          e.stopPropagation();
          onRemove();
        }}
        className="text-gray-500 hover:text-red-400 transition-colors text-lg leading-none"
        title={t('deckSelector.removeDeck')}
        aria-label={t('deckSelector.removeDeck')}
      >
        &times;
      </button>
    </div>
  );
}
