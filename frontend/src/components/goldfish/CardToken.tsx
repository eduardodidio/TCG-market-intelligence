import { useState, useRef } from 'react';
import type { CardInstance } from '../../api/goldfishLive';
import { CardPreviewModal } from '../CardPreviewModal';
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
  const [previewOpen, setPreviewOpen] = useState(false);
  const hoverTimeout = useRef<ReturnType<typeof setTimeout>>(undefined);

  const handleMouseEnter = () => {
    hoverTimeout.current = setTimeout(() => setShowZoom(true), 400);
  };

  const handleMouseLeave = () => {
    clearTimeout(hoverTimeout.current);
    setShowZoom(false);
  };

  const handleClick = (e: React.MouseEvent) => {
    // If there's a game onClick handler, use it; otherwise open preview
    if (onClick) {
      onClick(card);
    } else if (!imgError) {
      e.stopPropagation();
      setPreviewOpen(true);
    }
  };

  const handleDoubleClick = () => {
    // Double-click always opens fullscreen preview
    if (!imgError) {
      setPreviewOpen(true);
    }
    onDoubleClick?.(card);
  };

  const countersArr = Object.entries(card.counters || {});

  const imageUrl = getImageUrl(card);

  return (
    <div className="relative inline-block">
      <div
        className={`
          group relative rounded-lg overflow-hidden cursor-pointer
          bg-slate-800 border border-slate-600/50
          transition-all duration-200 ease-out
          hover:border-indigo-500/70 hover:shadow-lg hover:shadow-indigo-500/10
          ${card.tapped ? 'rotate-90' : ''}
          ${selected ? 'ring-2 ring-yellow-400 ring-offset-1' : ''}
          ${className}
        `}
        style={{ width: size === 'sm' ? 64 : size === 'md' ? 96 : 144 }}
        onClick={handleClick}
        onDoubleClick={handleDoubleClick}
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
        {/* Card image with DeckCheck aspect ratio */}
        <div className="aspect-[488/680] bg-slate-700 relative">
          {!imgError ? (
            <img
              src={imageUrl}
              alt={card.name}
              className="w-full h-full object-cover"
              loading="lazy"
              onError={() => setImgError(true)}
            />
          ) : (
            <div className="w-full h-full flex flex-col items-center justify-center p-1 text-center">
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
        </div>

        {/* Card name strip (DeckCheck style) */}
        <div className="px-1.5 py-1 bg-slate-800">
          <p className="text-[9px] font-medium text-white truncate leading-tight">
            {card.name}
          </p>
          {card.power && card.toughness && (
            <p className="text-[8px] text-slate-400 leading-tight">
              {card.power}/{card.toughness}
            </p>
          )}
        </div>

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

      {/* Hover zoom (quick preview on hover) */}
      {showZoom && !imgError && (
        <div className="absolute z-50 bottom-full left-1/2 -translate-x-1/2 mb-2 pointer-events-none">
          <img
            src={imageUrl}
            alt={card.name}
            className="w-64 rounded-xl shadow-2xl border-2 border-gray-600"
          />
        </div>
      )}

      {/* Fullscreen preview modal (DeckCheck style) */}
      {previewOpen && !imgError && (
        <CardPreviewModal
          imageUrl={imageUrl}
          cardName={card.name}
          onClose={() => setPreviewOpen(false)}
        />
      )}
    </div>
  );
}
