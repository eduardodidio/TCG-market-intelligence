import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useGoldfishLive, type CardInstance, type AIDecision, type AIGoldfishTurnPlan } from '../api/goldfishLive';
import CardToken from '../components/goldfish/CardToken';
import PlaymatZone from '../components/goldfish/PlaymatZone';
import ContextMenu from '../components/goldfish/ContextMenu';
import ActionLog from '../components/goldfish/ActionLog';
import GameControls from '../components/goldfish/GameControls';
import DeckSelector from '../components/goldfish/DeckSelector';

type ContextMenuState = {
  x: number;
  y: number;
  card: CardInstance;
  zone: string;
} | null;

export default function GoldFishPage() {
  const navigate = useNavigate();
  const {
    state, loading, error, startGame, doAction, undo, redo,
    aiTurn, aiGoldfish, endSession,
  } = useGoldfishLive();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [showSelector, setShowSelector] = useState(true);
  const [contextMenu, setContextMenu] = useState<ContextMenuState>(null);
  const [showLog, setShowLog] = useState(true);
  const [aiAudit, setAiAudit] = useState<AIGoldfishTurnPlan[]>([]);
  const [showAudit, setShowAudit] = useState(false);
  const [aiRunning, setAiRunning] = useState(false);

  const player = state?.players[0];

  // Keyboard shortcuts
  useEffect(() => {
    if (!sessionId) return;
    const handler = (e: KeyboardEvent) => {
      // Ignore if typing in input
      if ((e.target as HTMLElement).tagName === 'INPUT' || (e.target as HTMLElement).tagName === 'TEXTAREA') return;

      if (e.ctrlKey && e.key === 'z') {
        e.preventDefault();
        undo(sessionId);
        return;
      }
      if (e.ctrlKey && e.key === 'y') {
        e.preventDefault();
        redo(sessionId);
        return;
      }

      switch (e.key.toLowerCase()) {
        case 'd': doAction(sessionId, { action: 'draw' }); break;
        case 'n': doAction(sessionId, { action: 'next_turn' }); break;
        case 's': doAction(sessionId, { action: 'shuffle' }); break;
        case 'm': doAction(sessionId, { action: 'mulligan' }); break;
        case 'l': setShowLog((v) => !v); break;
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [sessionId, doAction, undo, redo]);

  const handleSelectDeck = useCallback(async (deckId: number, _name: string) => {
    const sid = await startGame({ deck_id: deckId });
    if (sid) {
      setSessionId(sid);
      setShowSelector(false);
    }
  }, [startGame]);

  const handleImportText = useCallback(async (text: string, name: string, commander: string) => {
    const sid = await startGame({ deck_text: text, deck_name: name, commander_name: commander || undefined });
    if (sid) {
      setSessionId(sid);
      setShowSelector(false);
    }
  }, [startGame]);

  const handleCardClick = useCallback((card: CardInstance, zone: string) => {
    if (!sessionId) return;
    if (zone === 'hand') {
      // Click in hand: play land or cast
      if (card.is_land) {
        doAction(sessionId, { action: 'play_land', card_id: card.instance_id });
      } else {
        doAction(sessionId, { action: 'cast', card_id: card.instance_id });
      }
    } else if (zone === 'battlefield') {
      // Click on battlefield: tap/untap
      doAction(sessionId, { action: 'tap', card_id: card.instance_id });
    } else if (zone === 'command_zone') {
      // Cast from command zone
      doAction(sessionId, { action: 'cast', card_id: card.instance_id, target_zone: 'command_zone' });
    }
  }, [sessionId, doAction]);

  const handleContextMenu = useCallback((e: React.MouseEvent, card: CardInstance, zone: string) => {
    setContextMenu({ x: e.clientX, y: e.clientY, card, zone });
  }, []);

  const handleContextAction = useCallback((action: string) => {
    if (!sessionId || !contextMenu) return;
    const { card } = contextMenu;

    switch (action) {
      case 'tap':
        doAction(sessionId, { action: 'tap', card_id: card.instance_id });
        break;
      case 'to_hand':
        doAction(sessionId, { action: 'move', card_id: card.instance_id, target_zone: 'hand' });
        break;
      case 'to_battlefield':
        doAction(sessionId, { action: 'move', card_id: card.instance_id, target_zone: 'battlefield' });
        break;
      case 'to_graveyard':
        doAction(sessionId, { action: 'move', card_id: card.instance_id, target_zone: 'graveyard' });
        break;
      case 'to_exile':
        doAction(sessionId, { action: 'move', card_id: card.instance_id, target_zone: 'exile' });
        break;
      case 'to_command_zone':
        doAction(sessionId, { action: 'move', card_id: card.instance_id, target_zone: 'command_zone' });
        break;
      case 'to_library_top':
        doAction(sessionId, { action: 'move', card_id: card.instance_id, target_zone: 'library' });
        break;
      case 'add_counter':
        doAction(sessionId, { action: 'counter', card_id: card.instance_id, counter_type: '+1/+1', amount: 1 });
        break;
      case 'remove_counter':
        doAction(sessionId, { action: 'counter', card_id: card.instance_id, counter_type: '+1/+1', amount: -1 });
        break;
    }
    setContextMenu(null);
  }, [sessionId, contextMenu, doAction]);

  const handleDrop = useCallback((targetZone: string, cardId: string) => {
    if (!sessionId) return;
    doAction(sessionId, { action: 'move', card_id: cardId, target_zone: targetZone });
  }, [sessionId, doAction]);

  const handleAiTurn = useCallback(async () => {
    if (!sessionId || aiRunning) return;
    setAiRunning(true);
    const result = await aiTurn(sessionId);
    if (result) {
      setAiAudit((prev) => [
        ...prev,
        { turn: result.turn, phase: '', decisions: result.decisions },
      ]);
      setShowAudit(true);
    }
    setAiRunning(false);
  }, [sessionId, aiTurn, aiRunning]);

  const handleAiGoldfish = useCallback(async () => {
    if (!sessionId || aiRunning) return;
    setAiRunning(true);
    const result = await aiGoldfish(sessionId, 10);
    if (result) {
      setAiAudit(result.turns_played);
      setShowAudit(true);
    }
    setAiRunning(false);
  }, [sessionId, aiGoldfish, aiRunning]);

  const getContextMenuItems = (zone: string) => {
    const items = [];
    if (zone === 'battlefield') {
      items.push({ label: 'Tap/Untap', action: 'tap', icon: '\uD83D\uDD04' });
      items.push({ label: 'Add +1/+1 Counter', action: 'add_counter', icon: '\u2795' });
      items.push({ label: 'Remove +1/+1 Counter', action: 'remove_counter', icon: '\u2796' });
    }
    items.push({ label: 'To Hand', action: 'to_hand', icon: '\u270B' });
    items.push({ label: 'To Battlefield', action: 'to_battlefield', icon: '\u2694\uFE0F' });
    items.push({ label: 'To Graveyard', action: 'to_graveyard', icon: '\uD83D\uDC80' });
    items.push({ label: 'To Exile', action: 'to_exile', icon: '\uD83C\uDF00' });
    items.push({ label: 'To Command Zone', action: 'to_command_zone', icon: '\uD83D\uDC51' });
    items.push({ label: 'To Top of Library', action: 'to_library_top', icon: '\uD83D\uDCDA' });
    return items;
  };

  // Landing: deck selector
  if (showSelector) {
    return (
      <DeckSelector
        onSelect={handleSelectDeck}
        onImportText={handleImportText}
        onClose={() => navigate(-1)}
      />
    );
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-amber-400 text-lg animate-pulse">Setting up the table...</div>
      </div>
    );
  }

  if (!state || !player) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-red-400">
          {error || 'No game state'}
          <button onClick={() => setShowSelector(true)} className="ml-4 text-amber-400 underline">
            Pick a deck
          </button>
        </div>
      </div>
    );
  }

  // Count untapped lands
  const untappedLands = player.battlefield.filter(c => c.is_land && !c.tapped).length;

  // Split battlefield into groups
  const lands = player.battlefield.filter(c => c.is_land);
  const creatures = player.battlefield.filter(c => !c.is_land && c.type_line?.match(/creature/i));
  const others = player.battlefield.filter(c => !c.is_land && !c.type_line?.match(/creature/i));

  return (
    <div className="min-h-screen bg-gray-950 flex flex-col select-none">
      {/* Header */}
      <div className="bg-gray-900/80 backdrop-blur border-b border-gray-700 px-4 py-2 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button
            onClick={() => { if (sessionId) endSession(sessionId); setShowSelector(true); }}
            className="text-gray-400 hover:text-white"
          >
            \u2190 Back
          </button>
          <h1 className="text-white font-bold">{state.deck_name}</h1>
          <span className="text-gray-500 text-sm">Goldfish</span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleAiTurn}
            disabled={aiRunning}
            className="px-2 py-1 text-xs rounded bg-purple-700 hover:bg-purple-600 text-white disabled:opacity-50"
            title="AI plays one turn"
          >
            {aiRunning ? '...' : 'AI Turn'}
          </button>
          <button
            onClick={handleAiGoldfish}
            disabled={aiRunning}
            className="px-2 py-1 text-xs rounded bg-amber-700 hover:bg-amber-600 text-white disabled:opacity-50"
            title="AI plays 10 turns with audit"
          >
            {aiRunning ? 'Running...' : 'AI Goldfish'}
          </button>
          <button
            onClick={() => setShowAudit(!showAudit)}
            className={`px-2 py-1 text-xs rounded ${showAudit ? 'bg-purple-800 text-white' : 'bg-gray-800 text-gray-400'}`}
          >
            Audit
          </button>
          <button
            onClick={() => setShowLog(!showLog)}
            className={`px-2 py-1 text-xs rounded ${showLog ? 'bg-gray-700 text-white' : 'bg-gray-800 text-gray-400'}`}
          >
            Log
          </button>
        </div>
      </div>

      {/* Main playmat area */}
      <div className="flex-1 flex overflow-hidden">
        {/* Playmat */}
        <div className="flex-1 flex flex-col p-3 gap-2 overflow-y-auto">
          {/* Command Zone */}
          <PlaymatZone
            zoneName="command_zone"
            label="Command Zone"
            onDrop={(cardId) => handleDrop('command_zone', cardId)}
            count={player.command_zone.length}
            compact
          >
            {player.command_zone.map((card) => (
              <CardToken
                key={card.instance_id}
                card={card}
                size="md"
                onClick={(c) => handleCardClick(c, 'command_zone')}
                onContextMenu={(e, c) => handleContextMenu(e, c, 'command_zone')}
              />
            ))}
          </PlaymatZone>

          {/* Battlefield -- split into sub-rows */}
          <PlaymatZone
            zoneName="battlefield"
            label="Battlefield"
            onDrop={(cardId) => handleDrop('battlefield', cardId)}
            count={player.battlefield.length}
            className="flex-1 min-h-[200px]"
          >
            <div className="w-full space-y-2">
              {/* Creatures row */}
              {creatures.length > 0 && (
                <div>
                  <span className="text-[9px] text-gray-500 uppercase">Creatures</span>
                  <div className="flex flex-wrap gap-1 mt-0.5">
                    {creatures.map((card) => (
                      <CardToken
                        key={card.instance_id}
                        card={card}
                        size="md"
                        onClick={(c) => handleCardClick(c, 'battlefield')}
                        onContextMenu={(e, c) => handleContextMenu(e, c, 'battlefield')}
                      />
                    ))}
                  </div>
                </div>
              )}
              {/* Other permanents */}
              {others.length > 0 && (
                <div>
                  <span className="text-[9px] text-gray-500 uppercase">Other</span>
                  <div className="flex flex-wrap gap-1 mt-0.5">
                    {others.map((card) => (
                      <CardToken
                        key={card.instance_id}
                        card={card}
                        size="md"
                        onClick={(c) => handleCardClick(c, 'battlefield')}
                        onContextMenu={(e, c) => handleContextMenu(e, c, 'battlefield')}
                      />
                    ))}
                  </div>
                </div>
              )}
              {/* Lands row */}
              {lands.length > 0 && (
                <div>
                  <span className="text-[9px] text-gray-500 uppercase">Lands</span>
                  <div className="flex flex-wrap gap-0.5 mt-0.5">
                    {lands.map((card) => (
                      <CardToken
                        key={card.instance_id}
                        card={card}
                        size="sm"
                        onClick={(c) => handleCardClick(c, 'battlefield')}
                        onContextMenu={(e, c) => handleContextMenu(e, c, 'battlefield')}
                      />
                    ))}
                  </div>
                </div>
              )}
            </div>
          </PlaymatZone>

          {/* Side zones row */}
          <div className="flex gap-2">
            <PlaymatZone
              zoneName="graveyard"
              label="Graveyard"
              onDrop={(cardId) => handleDrop('graveyard', cardId)}
              count={player.graveyard.length}
              compact
              className="flex-1"
            >
              {player.graveyard.map((card) => (
                <CardToken
                  key={card.instance_id}
                  card={card}
                  size="sm"
                  onClick={(c) => handleCardClick(c, 'graveyard')}
                  onContextMenu={(e, c) => handleContextMenu(e, c, 'graveyard')}
                />
              ))}
            </PlaymatZone>

            <PlaymatZone
              zoneName="exile"
              label="Exile"
              onDrop={(cardId) => handleDrop('exile', cardId)}
              count={player.exile.length}
              compact
              className="flex-1"
            >
              {player.exile.map((card) => (
                <CardToken
                  key={card.instance_id}
                  card={card}
                  size="sm"
                  onClick={(c) => handleCardClick(c, 'exile')}
                  onContextMenu={(e, c) => handleContextMenu(e, c, 'exile')}
                />
              ))}
            </PlaymatZone>

            {/* Library */}
            <div
              className="flex-1 rounded-xl border-2 border-gray-600/50 bg-gray-900/40 p-2 flex flex-col items-center justify-center cursor-pointer hover:border-blue-500/50 transition-colors"
              onClick={() => sessionId && doAction(sessionId, { action: 'draw' })}
              onDragOver={(e) => { e.preventDefault(); }}
              onDrop={(e) => {
                e.preventDefault();
                const cardId = e.dataTransfer.getData('text/plain');
                if (cardId) handleDrop('library', cardId);
              }}
            >
              <div className="text-[10px] uppercase tracking-wider text-gray-400 font-semibold mb-1">Library</div>
              <div className="relative w-16 h-22">
                {/* Stacked cards visual */}
                <div className="absolute inset-0 bg-blue-900 rounded-lg border border-blue-700 transform rotate-1" />
                <div className="absolute inset-0 bg-blue-800 rounded-lg border border-blue-600 transform -rotate-1" />
                <div className="absolute inset-0 bg-blue-700 rounded-lg border border-blue-500 flex items-center justify-center">
                  <span className="text-white font-bold text-lg">{player.library_count}</span>
                </div>
              </div>
              <span className="text-[9px] text-gray-500 mt-1">Click to draw</span>
            </div>
          </div>

          {/* Hand */}
          <PlaymatZone
            zoneName="hand"
            label="Hand"
            onDrop={(cardId) => handleDrop('hand', cardId)}
            count={player.hand.length}
            className="bg-gray-900/60"
          >
            <div className="flex gap-1 overflow-x-auto pb-1 justify-center">
              {player.hand.map((card) => (
                <CardToken
                  key={card.instance_id}
                  card={card}
                  size="lg"
                  onClick={(c) => handleCardClick(c, 'hand')}
                  onContextMenu={(e, c) => handleContextMenu(e, c, 'hand')}
                />
              ))}
            </div>
          </PlaymatZone>
        </div>

        {/* AI Audit sidebar */}
        {showAudit && aiAudit.length > 0 && (
          <div className="w-72 border-l border-purple-800/50 p-2 flex-shrink-0 overflow-y-auto bg-gray-900/50">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-xs font-bold text-purple-400 uppercase tracking-wider">
                AI Audit Trail
              </h3>
              <button
                onClick={() => setAiAudit([])}
                className="text-[10px] text-gray-500 hover:text-gray-300"
              >
                Clear
              </button>
            </div>
            {aiAudit.map((tp, ti) => (
              <div key={ti} className="mb-3">
                <div className="text-[10px] text-purple-300 font-semibold mb-1">
                  Turn {tp.turn}
                </div>
                {tp.decisions.map((d: AIDecision, di: number) => {
                  const icon =
                    d.action === 'play_land' ? '\uD83C\uDF3F' :
                    d.action === 'cast' ? '\u2728' :
                    d.action === 'attack' ? '\u2694\uFE0F' :
                    d.action === 'combat_damage' ? '\uD83D\uDCA5' : '\u25B6';
                  return (
                    <div
                      key={di}
                      className="text-[11px] text-gray-300 mb-1 pl-2 border-l-2 border-purple-700/40"
                    >
                      <span className="mr-1">{icon}</span>
                      <span className="text-gray-400">{d.reasoning}</span>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        )}

        {/* Action Log sidebar */}
        {showLog && (
          <div className="w-64 border-l border-gray-700 p-2 flex-shrink-0">
            <ActionLog actions={state.action_log} currentTurn={state.turn} />
          </div>
        )}
      </div>

      {/* Controls bar */}
      <GameControls
        turn={state.turn}
        phase={state.phase}
        life={player.life}
        poison={player.poison}
        libraryCount={player.library_count}
        untappedLands={untappedLands}
        canUndo={state.can_undo}
        canRedo={state.can_redo}
        onDraw={() => sessionId && doAction(sessionId, { action: 'draw' })}
        onNextTurn={() => sessionId && doAction(sessionId, { action: 'next_turn' })}
        onMulligan={() => sessionId && doAction(sessionId, { action: 'mulligan' })}
        onShuffle={() => sessionId && doAction(sessionId, { action: 'shuffle' })}
        onNewGame={() => sessionId && doAction(sessionId, { action: 'new_game' })}
        onUndo={() => sessionId && undo(sessionId)}
        onRedo={() => sessionId && redo(sessionId)}
        onLifeChange={(delta) => sessionId && doAction(sessionId, { action: 'life', amount: player.life + delta })}
        onPoisonChange={(_delta) => {
          // Poison tracking in a future iteration
        }}
      />

      {/* Context Menu */}
      {contextMenu && (
        <ContextMenu
          x={contextMenu.x}
          y={contextMenu.y}
          items={getContextMenuItems(contextMenu.zone)}
          onSelect={handleContextAction}
          onClose={() => setContextMenu(null)}
        />
      )}
    </div>
  );
}
