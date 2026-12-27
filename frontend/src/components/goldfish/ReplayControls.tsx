import { useTranslation } from "react-i18next";

interface ReplayControlsProps {
  currentFrame: number;
  totalFrames: number;
  isPlaying: boolean;
  onPrev: () => void;
  onNext: () => void;
  onFirst: () => void;
  onLast: () => void;
  onTogglePlay: () => void;
  speed: number;
  onSpeedChange: (speed: number) => void;
}

const SPEEDS = [0.5, 1, 2, 4];

export default function ReplayControls({
  currentFrame,
  totalFrames,
  isPlaying,
  onPrev,
  onNext,
  onFirst,
  onLast,
  onTogglePlay,
  speed,
  onSpeedChange,
}: ReplayControlsProps) {
  const { t } = useTranslation();

  const btnClass =
    "min-h-[44px] min-w-[44px] px-3 py-3 sm:py-1.5 bg-gray-700 hover:bg-gray-600 text-white rounded text-sm font-mono disabled:opacity-40 disabled:cursor-not-allowed";

  return (
    <div
      className="flex items-center justify-center gap-2 flex-wrap"
      data-testid="replay-controls"
    >
      <button
        className={btnClass}
        onClick={onFirst}
        disabled={currentFrame === 0}
        title={t("replay.first")}
        data-testid="replay-first"
      >
        |&lt;
      </button>
      <button
        className={btnClass}
        onClick={onPrev}
        disabled={currentFrame === 0}
        title={t("replay.prev")}
        data-testid="replay-prev"
      >
        &lt;
      </button>
      <button
        className={`min-h-[44px] px-4 py-3 sm:py-1.5 rounded text-sm font-bold ${
          isPlaying
            ? "bg-red-600 hover:bg-red-500 text-white"
            : "bg-green-600 hover:bg-green-500 text-white"
        }`}
        onClick={onTogglePlay}
        data-testid="replay-play"
      >
        {isPlaying ? t("replay.pause") : t("replay.play")}
      </button>
      <button
        className={btnClass}
        onClick={onNext}
        disabled={currentFrame >= totalFrames - 1}
        title={t("replay.next")}
        data-testid="replay-next"
      >
        &gt;
      </button>
      <button
        className={btnClass}
        onClick={onLast}
        disabled={currentFrame >= totalFrames - 1}
        title={t("replay.last")}
        data-testid="replay-last"
      >
        &gt;|
      </button>

      {/* Speed selector */}
      <div className="flex items-center gap-1 ml-4">
        <span className="text-xs text-gray-400">{t("replay.speed")}:</span>
        {SPEEDS.map((s) => (
          <button
            key={s}
            className={`px-2 py-1 text-xs rounded ${
              speed === s
                ? "bg-amber-600 text-white"
                : "bg-gray-700 text-gray-300 hover:bg-gray-600"
            }`}
            onClick={() => onSpeedChange(s)}
            data-testid={`speed-${s}x`}
          >
            {s}x
          </button>
        ))}
      </div>

      {/* Frame counter */}
      <span className="text-xs text-gray-400 ml-4" data-testid="frame-counter">
        {t("replay.frame")} {currentFrame + 1}/{totalFrames}
      </span>
    </div>
  );
}
