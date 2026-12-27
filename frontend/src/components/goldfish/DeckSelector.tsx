import { useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { apiGet } from '../../api/client';
import DeckSlot from './DeckSlot';

interface Deck {
  id: number;
  name: string;
  total_cards: number;
}

interface DeckSelectorProps {
  /** Selection mode: single (goldfish), dual (1v1), arena (2-4 decks) */
  mode?: 'single' | 'dual' | 'arena';
  onSelect: (deckId: number, deckName: string) => void;
  onSelectMultiple?: (deckIds: number[]) => void;
  onImportText: (text: string, name: string, commander: string) => void;
  onClose: () => void;
}

const MAX_ARENA_DECKS = 4;
const MIN_ARENA_DECKS = 2;

export default function DeckSelector({
  mode = 'single',
  onSelect,
  onSelectMultiple,
  onImportText,
  onClose,
}: DeckSelectorProps) {
  const { t } = useTranslation();
  const [decks, setDecks] = useState<Deck[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<'my-decks' | 'import'>('my-decks');
  const [importText, setImportText] = useState('');
  const [importName, setImportName] = useState('');
  const [importCommander, setImportCommander] = useState('');

  // Dual mode state
  const [playerA, setPlayerA] = useState<number | ''>('');
  const [playerB, setPlayerB] = useState<number | ''>('');

  // Arena mode state
  const [arenaSlots, setArenaSlots] = useState<Deck[]>([]);

  useEffect(() => {
    (async () => {
      try {
        const res = await apiGet<Deck[]>('/api/v1/decks');
        const data = res.data || [];
        setDecks(Array.isArray(data) ? data : []);
      } catch { /* ignore */ }
      setLoading(false);
    })();
  }, []);

  const handleDualStart = () => {
    if (playerA && playerB && onSelectMultiple) {
      onSelectMultiple([Number(playerA), Number(playerB)]);
    }
  };

  const handleArenaAdd = (deckId: number) => {
    if (arenaSlots.length >= MAX_ARENA_DECKS) return;
    const deck = decks.find((d) => d.id === deckId);
    if (!deck || arenaSlots.some((s) => s.id === deckId)) return;
    setArenaSlots([...arenaSlots, deck]);
  };

  const handleArenaRemove = (deckId: number) => {
    setArenaSlots(arenaSlots.filter((s) => s.id !== deckId));
  };

  const handleArenaStart = () => {
    if (arenaSlots.length >= MIN_ARENA_DECKS && onSelectMultiple) {
      onSelectMultiple(arenaSlots.map((s) => s.id));
    }
  };

  const isDualReady = playerA !== '' && playerB !== '';
  const isArenaReady = arenaSlots.length >= MIN_ARENA_DECKS;
  const canAddArena = arenaSlots.length < MAX_ARENA_DECKS;

  // Available decks for arena (not already selected)
  const availableForArena = decks.filter((d) => !arenaSlots.some((s) => s.id === d.id));

  const renderTitle = () => {
    if (mode === 'dual') return 'Start Duel';
    if (mode === 'arena') return 'Start Tournament';
    return 'Start Goldfish';
  };

  const renderSingleContent = () => (
    loading ? (
      <div className="text-center text-gray-400 py-8">Loading decks...</div>
    ) : decks.length === 0 ? (
      <div className="text-center text-gray-400 py-8">No decks found. Import one first!</div>
    ) : (
      <div className="space-y-2">
        {decks.map((deck) => (
          <button
            key={deck.id}
            onClick={() => onSelect(deck.id, deck.name)}
            className="w-full text-left px-4 py-3 rounded-lg bg-gray-800 hover:bg-gray-700 transition-colors flex items-center justify-between group"
          >
            <div>
              <div className="text-white font-medium">{deck.name}</div>
              <div className="text-gray-400 text-xs">{deck.total_cards} cards</div>
            </div>
            <span className="text-amber-400 opacity-0 group-hover:opacity-100 transition-opacity text-sm">
              Play &rarr;
            </span>
          </button>
        ))}
      </div>
    )
  );

  const renderDualContent = () => (
    loading ? (
      <div className="text-center text-gray-400 py-8">Loading decks...</div>
    ) : decks.length === 0 ? (
      <div className="text-center text-gray-400 py-8">No decks found. Import one first!</div>
    ) : (
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-4" data-testid="dual-columns">
          {/* Player A */}
          <div>
            <label className="block text-sm font-medium text-amber-400 mb-2">
              {t('deckSelector.playerA')}
            </label>
            <select
              data-testid="select-player-a"
              value={playerA}
              onChange={(e) => setPlayerA(e.target.value ? Number(e.target.value) : '')}
              className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-lg text-white text-sm"
            >
              <option value="">-- Select deck --</option>
              {decks.map((d) => (
                <option key={d.id} value={d.id}>{d.name} ({d.total_cards} cards)</option>
              ))}
            </select>
          </div>

          {/* Player B */}
          <div>
            <label className="block text-sm font-medium text-amber-400 mb-2">
              {t('deckSelector.playerB')}
            </label>
            <select
              data-testid="select-player-b"
              value={playerB}
              onChange={(e) => setPlayerB(e.target.value ? Number(e.target.value) : '')}
              className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-lg text-white text-sm"
            >
              <option value="">-- Select deck --</option>
              {decks.map((d) => (
                <option key={d.id} value={d.id}>{d.name} ({d.total_cards} cards)</option>
              ))}
            </select>
          </div>
        </div>

        <button
          data-testid="start-duel-btn"
          onClick={handleDualStart}
          disabled={!isDualReady}
          className="w-full py-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-30 text-white rounded-lg font-medium transition-colors"
        >
          {t('deckSelector.startDuel')}
        </button>
      </div>
    )
  );

  const renderArenaContent = () => (
    loading ? (
      <div className="text-center text-gray-400 py-8">Loading decks...</div>
    ) : decks.length === 0 ? (
      <div className="text-center text-gray-400 py-8">No decks found. Import one first!</div>
    ) : (
      <div className="space-y-4">
        {/* Selected slots */}
        <div className="grid grid-cols-2 gap-2" data-testid="arena-slots">
          {arenaSlots.map((deck) => (
            <DeckSlot
              key={deck.id}
              deck={deck}
              onRemove={() => handleArenaRemove(deck.id)}
            />
          ))}

          {/* Add slot button */}
          {canAddArena && (
            <div className="relative">
              <select
                data-testid="arena-add-select"
                onChange={(e) => {
                  if (e.target.value) {
                    handleArenaAdd(Number(e.target.value));
                    e.target.value = '';
                  }
                }}
                defaultValue=""
                className="w-full h-full min-h-[64px] px-4 py-3 rounded-lg bg-gray-800/50 border-2 border-dashed border-gray-600 hover:border-amber-500/50 text-gray-400 text-sm cursor-pointer transition-colors appearance-none text-center"
              >
                <option value="" disabled>{t('deckSelector.addDeck')} (+)</option>
                {availableForArena.map((d) => (
                  <option key={d.id} value={d.id}>{d.name} ({d.total_cards} cards)</option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Min decks hint */}
        {arenaSlots.length < MIN_ARENA_DECKS && (
          <p className="text-xs text-gray-500 text-center">
            {t('deckSelector.minDecks', { min: MIN_ARENA_DECKS })}
          </p>
        )}

        <button
          data-testid="start-tournament-btn"
          onClick={handleArenaStart}
          disabled={!isArenaReady}
          className="w-full py-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-30 text-white rounded-lg font-medium transition-colors"
        >
          {t('deckSelector.startTournament')}
        </button>
      </div>
    )
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
      <div className={`bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl mx-4 overflow-hidden ${mode === 'arena' ? 'w-full max-w-2xl' : 'w-full max-w-lg'}`}>
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-700">
          <h2 className="text-lg font-bold text-white">{renderTitle()}</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-white text-xl">&times;</button>
        </div>

        {/* Tabs — only show for single mode */}
        {mode === 'single' && (
          <div className="flex border-b border-gray-700">
            <button
              className={`flex-1 py-2 text-sm font-medium ${tab === 'my-decks' ? 'text-amber-400 border-b-2 border-amber-400' : 'text-gray-400'}`}
              onClick={() => setTab('my-decks')}
            >
              My Decks
            </button>
            <button
              className={`flex-1 py-2 text-sm font-medium ${tab === 'import' ? 'text-amber-400 border-b-2 border-amber-400' : 'text-gray-400'}`}
              onClick={() => setTab('import')}
            >
              Import Text
            </button>
          </div>
        )}

        {/* Content */}
        <div className="p-5 max-h-[400px] overflow-y-auto">
          {mode === 'single' && tab === 'my-decks' && renderSingleContent()}

          {mode === 'single' && tab === 'import' && (
            <div className="space-y-3">
              <input
                type="text"
                placeholder="Deck name"
                value={importName}
                onChange={(e) => setImportName(e.target.value)}
                className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-lg text-white text-sm"
              />
              <input
                type="text"
                placeholder="Commander name (optional)"
                value={importCommander}
                onChange={(e) => setImportCommander(e.target.value)}
                className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-lg text-white text-sm"
              />
              <textarea
                placeholder={'Paste deck list:\n1 Sol Ring\n1 Command Tower\n...'}
                value={importText}
                onChange={(e) => setImportText(e.target.value)}
                rows={10}
                className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-lg text-white text-sm font-mono resize-none"
              />
              <button
                onClick={() => onImportText(importText, importName || 'Imported Deck', importCommander)}
                disabled={!importText.trim()}
                className="w-full py-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-30 text-white rounded-lg font-medium transition-colors"
              >
                Start Goldfish
              </button>
            </div>
          )}

          {mode === 'dual' && renderDualContent()}
          {mode === 'arena' && renderArenaContent()}
        </div>
      </div>
    </div>
  );
}
