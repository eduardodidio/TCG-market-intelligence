/* GameControls — goldfish control bar */

interface GameControlsProps {
  turn: number;
  phase: string;
  life: number;
  poison: number;
  libraryCount: number;
  untappedLands: number;
  canUndo: boolean;
  canRedo: boolean;
  onDraw: () => void;
  onNextTurn: () => void;
  onMulligan: () => void;
  onShuffle: () => void;
  onNewGame: () => void;
  onUndo: () => void;
  onRedo: () => void;
  onLifeChange: (delta: number) => void;
  onPoisonChange: (delta: number) => void;
}

const PHASE_LABELS: Record<string, string> = {
  main1: 'Main Phase 1',
  main2: 'Main Phase 2',
  combat_begin: 'Combat',
  draw: 'Draw',
  untap: 'Untap',
  upkeep: 'Upkeep',
  end: 'End Step',
  cleanup: 'Cleanup',
};

export default function GameControls({
  turn, phase, life, poison, libraryCount, untappedLands,
  canUndo, canRedo,
  onDraw, onNextTurn, onMulligan, onShuffle, onNewGame,
  onUndo, onRedo, onLifeChange, onPoisonChange,
}: GameControlsProps) {
  return (
    <div className="bg-gray-900/80 backdrop-blur border-t border-gray-700 px-4 py-2">
      {/* Top row: stats */}
      <div className="flex items-center justify-between mb-2 text-sm">
        <div className="flex items-center gap-4">
          <span className="text-amber-400 font-bold">Turn {turn}</span>
          <span className="text-gray-400">{PHASE_LABELS[phase] || phase}</span>
        </div>

        <div className="flex items-center gap-4">
          {/* Life */}
          <div className="flex items-center gap-1">
            <button onClick={() => onLifeChange(-1)} className="text-gray-400 hover:text-red-400 w-5 h-5 flex items-center justify-center rounded bg-gray-800">-</button>
            <span className="text-red-400 font-bold w-8 text-center">{life}</span>
            <button onClick={() => onLifeChange(1)} className="text-gray-400 hover:text-green-400 w-5 h-5 flex items-center justify-center rounded bg-gray-800">+</button>
            <span className="text-[10px] text-gray-500">Life</span>
          </div>

          {/* Poison */}
          {poison > 0 && (
            <div className="flex items-center gap-1">
              <button onClick={() => onPoisonChange(-1)} className="text-gray-400 hover:text-green-400 w-5 h-5 flex items-center justify-center rounded bg-gray-800">-</button>
              <span className="text-green-500 font-bold w-6 text-center">{poison}</span>
              <button onClick={() => onPoisonChange(1)} className="text-gray-400 hover:text-green-400 w-5 h-5 flex items-center justify-center rounded bg-gray-800">+</button>
              <span className="text-[10px] text-gray-500">Poison</span>
            </div>
          )}

          {/* Library & Mana */}
          <span className="text-gray-400">
            <span className="text-blue-400 font-semibold">{libraryCount}</span> in library
          </span>
          <span className="text-gray-400">
            <span className="text-green-400 font-semibold">{untappedLands}</span> mana available
          </span>
        </div>
      </div>

      {/* Bottom row: action buttons */}
      <div className="flex items-center gap-2">
        <button
          onClick={onDraw}
          className="px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-sm rounded-lg font-medium transition-colors"
          title="Draw a card (D)"
        >
          Draw
        </button>
        <button
          onClick={onNextTurn}
          className="px-3 py-1.5 bg-amber-600 hover:bg-amber-500 text-white text-sm rounded-lg font-medium transition-colors"
          title="Next turn: untap all + draw (N)"
        >
          Next Turn
        </button>
        <button
          onClick={onMulligan}
          className="px-3 py-1.5 bg-purple-600 hover:bg-purple-500 text-white text-sm rounded-lg font-medium transition-colors"
          title="Mulligan (M)"
        >
          Mulligan
        </button>
        <button
          onClick={onShuffle}
          className="px-3 py-1.5 bg-gray-600 hover:bg-gray-500 text-white text-sm rounded-lg font-medium transition-colors"
          title="Shuffle library (S)"
        >
          Shuffle
        </button>

        <div className="flex-1" />

        <button
          onClick={onUndo}
          disabled={!canUndo}
          className="px-2 py-1.5 bg-gray-700 hover:bg-gray-600 text-white text-sm rounded-lg disabled:opacity-30 transition-colors"
          title="Undo (Ctrl+Z)"
        >
          \u21A9 Undo
        </button>
        <button
          onClick={onRedo}
          disabled={!canRedo}
          className="px-2 py-1.5 bg-gray-700 hover:bg-gray-600 text-white text-sm rounded-lg disabled:opacity-30 transition-colors"
          title="Redo (Ctrl+Y)"
        >
          Redo \u21AA
        </button>

        <div className="w-px h-6 bg-gray-700" />

        <button
          onClick={onNewGame}
          className="px-3 py-1.5 bg-red-700 hover:bg-red-600 text-white text-sm rounded-lg font-medium transition-colors"
          title="New game"
        >
          New Game
        </button>
      </div>
    </div>
  );
}
