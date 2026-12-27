import { useState, useRef } from 'react';
import type { CardInstance } from '../../api/goldfishLive';
import KeywordBadges from './KeywordBadges';

// Scryfall image URL builder
function getImageUrl(card: CardInstance): string {
  if (card.image_uri) return card.image_uri;
  // Fallback: Scryfall search by name
  const encoded = encodeURIComponent(card.name);
  return `https://api.scryfall.com/cards/named?exact=${encoded}&format=image&version=normal`;
}

interface CardTokenProps {
  card: CardInstance;
  size?: 'sm' | 'md' | 'lg';
  onClick?: (card: CardInstance) => void;
  onDoubleClick?: (card: CardInstance) => void;
  onContextMenu?: (e: React.MouseEvent, card: CardInstance) => void;
  draggable?: boolean;
  onDragStart?: (e: React.DragEvent, card: CardInstance) => void;
  selected?: boolean;
  showTooltip?: boolean;
  className?: string;
}

const SIZE_CLASSES = {
  sm: 'w-16 h-22',
  md: 'w-24 h-33',
  lg: 'w-36 h-50',
};

export default function CardToken({
  card,
  size = 'md',
  onClick,
  onDoubleClick,
  onContextMenu,
  draggable = true,
  onDragStart,
  selected = false,
  className = '',
}: CardTokenProps) {
  const [imgError, setImgError] = useState(false);
  const [showZoom, setShowZoom] = useState(false);
  const hoverTimeout = useRef<ReturnType<typeof setTimeout>>(undefined);

  const handleMouseEnter = () => {
    hoverTimeout.current = setTimeout(() => setShowZoom(true), 400);
  };

  const handleMouseLeave = () => {
    clearTimeout(hoverTimeout.current);
    setShowZoom(false);
  };

  const countersArr = Object.entries(card.counters || {});

  return (
    <div className="relative inline-block">
      <div
        className={`
          relative rounded-lg overflow-hidden cursor-pointer
          transition-transform duration-200 ease-out
          ${card.tapped ? 'rotate-90' : ''}
          ${selected ? 'ring-2 ring-yellow-400 ring-offset-1' : ''}
          ${SIZE_CLASSES[size]}
          ${className}
        `}
        onClick={() => onClick?.(card)}
        onDoubleClick={() => onDoubleClick?.(card)}
        onContextMenu={(e) => { e.preventDefault(); onContextMenu?.(e, card); }}
        draggable={draggable}
        onDragStart={(e) => {
          e.dataTransfer.setData('text/plain', card.instance_id);
          e.dataTransfer.effectAllowed = 'move';
          onDragStart?.(e, card);
        }}
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
      >
        {!imgError ? (
          <img
            src={getImageUrl(card)}
            alt={card.name}
            className="w-full h-full object-cover rounded-lg"
            loading="lazy"
            onError={() => setImgError(true)}
          />
        ) : (
          <div className="w-full h-full bg-gray-800 rounded-lg flex flex-col items-center justify-center p-1 text-center">
            <span className="text-[8px] text-gray-300 font-bold leading-tight">{card.name}</span>
            {card.mana_cost && (
              <span className="text-[7px] text-gray-400 mt-0.5">{card.mana_cost}</span>
            )}
            {card.type_line && (
              <span className="text-[6px] text-gray-500 mt-0.5">{card.type_line}</span>
            )}
            {card.power && card.toughness && (
              <span className="text-[8px] text-gray-300 mt-auto">{card.power}/{card.toughness}</span>
            )}
          </div>
        )}

        {/* Counters badge */}
        {countersArr.length > 0 && (
          <div className="absolute top-0 right-0 flex flex-col gap-0.5 p-0.5">
            {countersArr.map(([type, count]) => (
              <span
                key={type}
                className="bg-yellow-500 text-black text-[8px] font-bold rounded-full w-4 h-4 flex items-center justify-center"
                title={`${type}: ${count}`}
              >
                {count}
              </span>
            ))}
          </div>
        )}

        {/* Commander crown */}
        {card.is_commander && (
          <div className="absolute top-0 left-0 bg-amber-500 text-black text-[7px] font-bold px-1 rounded-br">
            CMD
          </div>
        )}
      </div>

      {/* Keyword badges */}
      {(card.keywords?.length ?? 0) > 0 && (
        <KeywordBadges keywords={card.keywords!} />
      )}

      {/* Hover zoom */}
      {showZoom && !imgError && (
        <div className="absolute z-50 bottom-full left-1/2 -translate-x-1/2 mb-2 pointer-events-none">
          <img
            src={getImageUrl(card)}
            alt={card.name}
            className="w-64 rounded-xl shadow-2xl border-2 border-gray-600"
          />
        </div>
      )}
    </div>
  );
}
