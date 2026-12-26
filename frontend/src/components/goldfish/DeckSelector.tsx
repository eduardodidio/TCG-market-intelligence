import { useState, useEffect } from 'react';
import { apiGet } from '../../api/client';

interface Deck {
  id: number;
  name: string;
  total_cards: number;
}

interface DeckSelectorProps {
  onSelect: (deckId: number, deckName: string) => void;
  onImportText: (text: string, name: string, commander: string) => void;
  onClose: () => void;
}

export default function DeckSelector({ onSelect, onImportText, onClose }: DeckSelectorProps) {
  const [decks, setDecks] = useState<Deck[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<'my-decks' | 'import'>('my-decks');
  const [importText, setImportText] = useState('');
  const [importName, setImportName] = useState('');
  const [importCommander, setImportCommander] = useState('');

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

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
      <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-lg mx-4 overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-700">
          <h2 className="text-lg font-bold text-white">Start Goldfish</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-white text-xl">&times;</button>
        </div>

        {/* Tabs */}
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

        {/* Content */}
        <div className="p-5 max-h-[400px] overflow-y-auto">
          {tab === 'my-decks' && (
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
                      Play \u2192
                    </span>
                  </button>
                ))}
              </div>
            )
          )}

          {tab === 'import' && (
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
        </div>
      </div>
    </div>
  );
}
