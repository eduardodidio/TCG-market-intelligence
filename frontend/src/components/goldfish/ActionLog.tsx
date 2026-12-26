import { useRef, useEffect } from 'react';
import type { ActionRecord } from '../../api/goldfishLive';

interface ActionLogProps {
  actions: ActionRecord[];
  currentTurn: number;
}

const ACTION_ICONS: Record<string, string> = {
  game_start: '\uD83C\uDFAE',
  draw: '\uD83D\uDCE5',
  play_land: '\uD83C\uDFD4\uFE0F',
  cast: '\u2728',
  tap: '\uD83D\uDD04',
  untap: '\uD83D\uDD13',
  move: '\u27A1\uFE0F',
  mulligan: '\uD83D\uDD00',
  mulligan_bottom: '\u2B07\uFE0F',
  next_turn: '\u23ED\uFE0F',
  shuffle: '\uD83D\uDD00',
  life_change: '\u2764\uFE0F',
  counter: '\uD83D\uDD22',
  scry: '\uD83D\uDC41\uFE0F',
  tutor: '\uD83D\uDD0D',
};

export default function ActionLog({ actions, currentTurn }: ActionLogProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [actions.length]);

  return (
    <div className="bg-gray-900/60 rounded-lg border border-gray-700 p-2 h-full overflow-y-auto text-xs">
      <h3 className="text-gray-400 font-semibold uppercase tracking-wider text-[10px] mb-2">
        Action Log
      </h3>
      <div className="space-y-0.5">
        {actions.map((a, i) => (
          <div
            key={i}
            className={`flex items-start gap-1.5 py-0.5 ${
              a.turn === currentTurn ? 'text-gray-200' : 'text-gray-500'
            }`}
          >
            <span className="flex-shrink-0">{ACTION_ICONS[a.action_type] || '\u2022'}</span>
            <span>
              {a.card_name && <strong className="text-blue-300">{a.card_name}</strong>}
              {a.card_name && ' \u2014 '}
              {a.details || a.action_type}
            </span>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
