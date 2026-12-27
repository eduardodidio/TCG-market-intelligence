import { useMemo } from "react";

interface TimelineScrubberProps {
  totalFrames: number;
  currentFrame: number;
  onFrameChange: (frame: number) => void;
  turnMarkers: { frame: number; turn: number }[];
}

export default function TimelineScrubber({
  totalFrames,
  currentFrame,
  onFrameChange,
  turnMarkers,
}: TimelineScrubberProps) {
  const maxFrame = Math.max(0, totalFrames - 1);

  const markerPositions = useMemo(() => {
    if (maxFrame === 0) return [];
    return turnMarkers.map((m) => ({
      left: `${(m.frame / maxFrame) * 100}%`,
      turn: m.turn,
    }));
  }, [turnMarkers, maxFrame]);

  return (
    <div className="w-full" data-testid="timeline-scrubber">
      {/* Slider */}
      <input
        type="range"
        min={0}
        max={maxFrame}
        value={currentFrame}
        onChange={(e) => onFrameChange(Number(e.target.value))}
        className="w-full h-3 sm:h-2 bg-gray-700 rounded-lg appearance-none cursor-pointer accent-amber-500"
        data-testid="timeline-slider"
      />

      {/* Turn markers */}
      {markerPositions.length > 0 && (
        <div className="relative h-5 mt-1" data-testid="turn-markers">
          {markerPositions.map((m, i) => (
            <button
              key={i}
              className="absolute text-[9px] text-gray-400 hover:text-amber-400 -translate-x-1/2 cursor-pointer"
              style={{ left: m.left }}
              onClick={() => {
                const marker = turnMarkers[i];
                if (marker) onFrameChange(marker.frame);
              }}
              title={`Turn ${m.turn}`}
            >
              {m.turn}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
