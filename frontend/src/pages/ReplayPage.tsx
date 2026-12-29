import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  getReplay,
  getReplayFrame,
  getReplaySummary,
} from "../api/duel";
import type {
  ReplayMeta,
  ReplayFrame,
  ReplaySummaryEntry,
  DuelPlayerState,
} from "../api/duel";
import OpponentBoard from "../components/goldfish/OpponentBoard";
import PlaymatZone from "../components/goldfish/PlaymatZone";
import CardToken from "../components/goldfish/CardToken";
import TimelineScrubber from "../components/goldfish/TimelineScrubber";
import ReplayControls from "../components/goldfish/ReplayControls";
import ReplayDecisionPanel from "../components/goldfish/ReplayDecisionPanel";
import { LoadingSpinner } from "../components/LoadingSpinner";

const FRAME_CACHE_SIZE = 20;

export function ReplayPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();
  const { t } = useTranslation();

  // Metadata
  const [meta, setMeta] = useState<ReplayMeta | null>(null);
  const [summary, setSummary] = useState<ReplaySummaryEntry[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Frame navigation
  const [currentFrameIdx, setCurrentFrameIdx] = useState(0);
  const [currentFrame, setCurrentFrame] = useState<ReplayFrame | null>(null);
  const [frameLoading, setFrameLoading] = useState(false);

  // Playback
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const playIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Frame cache: Map<frameId, ReplayFrame>
  const frameCacheRef = useRef<Map<number, ReplayFrame>>(new Map());

  // Load metadata + summary on mount
  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [metaRes, summaryRes] = await Promise.all([
          getReplay(sessionId!),
          getReplaySummary(sessionId!),
        ]);
        if (cancelled) return;
        if (!metaRes) {
          setError("Replay not found");
          return;
        }
        setMeta(metaRes);
        setSummary(summaryRes);
      } catch {
        if (!cancelled) setError("Failed to load replay");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => { cancelled = true; };
  }, [sessionId]);

  // Load a specific frame (with caching)
  const loadFrame = useCallback(
    async (frameId: number) => {
      if (!sessionId) return;

      // Check cache
      const cached = frameCacheRef.current.get(frameId);
      if (cached) {
        setCurrentFrame(cached);
        return;
      }

      setFrameLoading(true);
      try {
        const frame = await getReplayFrame(sessionId, frameId);
        if (frame) {
          // Add to cache
          const cache = frameCacheRef.current;
          cache.set(frameId, frame);
          // Evict oldest if over limit
          if (cache.size > FRAME_CACHE_SIZE) {
            const firstKey = cache.keys().next().value;
            if (firstKey !== undefined) cache.delete(firstKey);
          }
          setCurrentFrame(frame);
        }
      } catch {
        // Silently fail — frame stays at previous
      } finally {
        setFrameLoading(false);
      }
    },
    [sessionId],
  );

  // Load frame when currentFrameIdx changes
  useEffect(() => {
    loadFrame(currentFrameIdx);
  }, [currentFrameIdx, loadFrame]);

  // Auto-play interval
  useEffect(() => {
    if (isPlaying && meta) {
      const intervalMs = 1000 / speed;
      playIntervalRef.current = setInterval(() => {
        setCurrentFrameIdx((prev) => {
          if (prev >= meta.total_frames - 1) {
            setIsPlaying(false);
            return prev;
          }
          return prev + 1;
        });
      }, intervalMs);
    }

    return () => {
      if (playIntervalRef.current) {
        clearInterval(playIntervalRef.current);
        playIntervalRef.current = null;
      }
    };
  }, [isPlaying, speed, meta]);

  // Keyboard navigation
  useEffect(() => {
    if (!meta) return;

    const handler = (e: KeyboardEvent) => {
      if (
        (e.target as HTMLElement).tagName === "INPUT" ||
        (e.target as HTMLElement).tagName === "TEXTAREA"
      )
        return;

      switch (e.key) {
        case "ArrowLeft":
          e.preventDefault();
          setCurrentFrameIdx((prev) => Math.max(0, prev - 1));
          break;
        case "ArrowRight":
          e.preventDefault();
          setCurrentFrameIdx((prev) =>
            Math.min(meta.total_frames - 1, prev + 1),
          );
          break;
        case "Home":
          e.preventDefault();
          setCurrentFrameIdx(0);
          break;
        case "End":
          e.preventDefault();
          setCurrentFrameIdx(meta.total_frames - 1);
          break;
        case " ":
          e.preventDefault();
          setIsPlaying((prev) => !prev);
          break;
      }
    };

    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [meta]);

  // Compute turn markers from summary
  const turnMarkers = useMemo(() => {
    if (!summary) return [];
    const seen = new Set<number>();
    const markers: { frame: number; turn: number }[] = [];
    for (const entry of summary) {
      if (!seen.has(entry.turn)) {
        seen.add(entry.turn);
        markers.push({ frame: entry.frame_id, turn: entry.turn });
      }
    }
    return markers;
  }, [summary]);

  // Extract player states from current frame
  const player0: DuelPlayerState | null = currentFrame?.state?.players?.[0] ?? null;
  const player1: DuelPlayerState | null = currentFrame?.state?.players?.[1] ?? null;

  // Helper to split battlefield
  function splitBattlefield(player: DuelPlayerState) {
    const lands = player.battlefield.filter((c) => c.is_land);
    const creatures = player.battlefield.filter(
      (c) => !c.is_land && c.type_line?.match(/creature/i),
    );
    const others = player.battlefield.filter(
      (c) => !c.is_land && !c.type_line?.match(/creature/i),
    );
    return { lands, creatures, others };
  }

  // --- Render ---

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <LoadingSpinner message={t("replay.loading")} />
      </div>
    );
  }

  if (error || !meta) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-400 text-lg">{error || t("replay.notFound")}</p>
          <button
            onClick={() => navigate(-1)}
            className="mt-4 text-amber-400 underline"
          >
            {t("replay.goBack")}
          </button>
        </div>
      </div>
    );
  }

  const deckA = meta.deck_names[0] ?? "Deck A";
  const deckB = meta.deck_names[1] ?? "Deck B";
  const winnerName =
    meta.winner !== null && meta.winner !== undefined
      ? meta.deck_names[meta.winner] ?? `Player ${meta.winner + 1}`
      : null;

  const playerFields = player0 ? splitBattlefield(player0) : null;

  return (
    <div className="min-h-screen bg-gray-950 flex flex-col select-none touch-manipulation">
      {/* Header */}
      <div className="bg-gray-900/80 backdrop-blur border-b border-gray-700 px-2 sm:px-4 py-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <button
              onClick={() => navigate(-1)}
              className="text-gray-400 hover:text-white flex-shrink-0"
              data-testid="replay-back"
            >
              &#x2190; <span className="hidden sm:inline">{t("replay.goBack")}</span>
            </button>
            <h1 className="text-white font-bold text-sm sm:text-base truncate" data-testid="replay-title">
              {t("replay.title")}: {deckA} vs {deckB}
            </h1>
          </div>
          <div className="flex items-center gap-2 sm:gap-3 text-xs sm:text-sm flex-shrink-0">
            {winnerName && (
              <span className="text-green-400" data-testid="replay-winner">
                {t("replay.winner")}: {winnerName}
              </span>
            )}
            <span className="text-gray-400" data-testid="replay-turn-info">
              {t("replay.turnOf", {
                current: currentFrame?.turn ?? 1,
                total: meta.total_turns,
              })}
            </span>
          </div>
        </div>
      </div>

      {/* Timeline scrubber */}
      <div className="px-4 py-2 bg-gray-900/40 border-b border-gray-800">
        <TimelineScrubber
          totalFrames={meta.total_frames}
          currentFrame={currentFrameIdx}
          onFrameChange={setCurrentFrameIdx}
          turnMarkers={turnMarkers}
        />
      </div>

      {/* Board area */}
      <div className="flex-1 flex flex-col p-3 gap-2 overflow-y-auto">
        {frameLoading && !currentFrame ? (
          <div className="flex-1 flex items-center justify-center">
            <LoadingSpinner message={t("replay.loadingFrame")} />
          </div>
        ) : currentFrame && player1 && player0 ? (
          <>
            {/* Opponent board (player 1) */}
            <OpponentBoard player={player1} playerName={deckB} />

            {/* Player board (player 0) */}
            <div className="flex items-center gap-2 px-1 mt-2">
              <span className="text-sm font-bold text-green-400">{deckA}</span>
              <span className="bg-green-900/60 px-2 py-0.5 rounded text-sm font-bold text-green-300 ml-auto">
                {player0.life}
              </span>
              <span className="text-xs text-blue-300">
                {t("duel.library")}: {player0.library_count}
              </span>
            </div>

            {/* Player battlefield */}
            {playerFields && (
              <PlaymatZone
                zoneName="replay-battlefield"
                label={t("duel.battlefield")}
                count={player0.battlefield.length}
                compact
              >
                <div className="w-full space-y-1">
                  {playerFields.creatures.length > 0 && (
                    <div>
                      <span className="text-[9px] text-gray-500 uppercase">
                        {t("duel.creatures")}
                      </span>
                      <div className="flex flex-wrap gap-0.5 mt-0.5">
                        {playerFields.creatures.map((card) => (
                          <CardToken
                            key={card.instance_id}
                            card={card}
                            size="sm"
                            draggable={false}
                          />
                        ))}
                      </div>
                    </div>
                  )}
                  {playerFields.others.length > 0 && (
                    <div>
                      <span className="text-[9px] text-gray-500 uppercase">
                        {t("duel.other")}
                      </span>
                      <div className="flex flex-wrap gap-0.5 mt-0.5">
                        {playerFields.others.map((card) => (
                          <CardToken
                            key={card.instance_id}
                            card={card}
                            size="sm"
                            draggable={false}
                          />
                        ))}
                      </div>
                    </div>
                  )}
                  {/* Lands: count-only indicator (no board) */}
                  {playerFields.lands.length > 0 && (
                    <div className="flex items-center gap-2 mt-1 px-1">
                      <span className="text-[10px] text-gray-500 uppercase font-semibold">
                        {t("duel.lands")}:
                      </span>
                      <span className="text-xs text-gray-400">{playerFields.lands.length}</span>
                      <span className="text-[9px] text-gray-600">
                        ({playerFields.lands.filter(c => c.tapped).length} tapped)
                      </span>
                    </div>
                  )}
                </div>
              </PlaymatZone>
            )}

            {/* Player hand */}
            {player0.hand && player0.hand.length > 0 && (
              <PlaymatZone
                zoneName="replay-hand"
                label={t("duel.hand")}
                count={player0.hand.length}
                className="bg-gray-900/60"
              >
                <div className="flex gap-1 overflow-x-auto pb-1 justify-center">
                  {player0.hand.map((card) => (
                    <CardToken
                      key={card.instance_id}
                      card={card}
                      size="md"
                      draggable={false}
                    />
                  ))}
                </div>
              </PlaymatZone>
            )}
          </>
        ) : (
          <div className="flex-1 flex items-center justify-center text-gray-500">
            {t("replay.noFrameData")}
          </div>
        )}
      </div>

      {/* Decision panel — collapsible on mobile */}
      <details className="sm:open border-t border-gray-800" data-testid="decision-panel-details">
        <summary className="sm:hidden px-4 py-2 text-xs text-gray-400 cursor-pointer">
          {t("replay.decisionDetails")}
        </summary>
        <div className="px-2 sm:px-4 py-2">
        <ReplayDecisionPanel
          action={currentFrame?.action ?? null}
          aiDecision={currentFrame?.ai_decision ?? null}
        />
        </div>
      </details>

      {/* Controls bar */}
      <div className="bg-gray-900/80 backdrop-blur border-t border-gray-700 px-2 sm:px-4 py-3">
        <ReplayControls
          currentFrame={currentFrameIdx}
          totalFrames={meta.total_frames}
          isPlaying={isPlaying}
          onPrev={() => setCurrentFrameIdx((prev) => Math.max(0, prev - 1))}
          onNext={() =>
            setCurrentFrameIdx((prev) =>
              Math.min(meta.total_frames - 1, prev + 1),
            )
          }
          onFirst={() => setCurrentFrameIdx(0)}
          onLast={() => setCurrentFrameIdx(meta.total_frames - 1)}
          onTogglePlay={() => setIsPlaying((prev) => !prev)}
          speed={speed}
          onSpeedChange={setSpeed}
        />
      </div>
    </div>
  );
}

export default ReplayPage;
