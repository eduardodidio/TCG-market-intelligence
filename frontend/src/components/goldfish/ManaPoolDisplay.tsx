interface ManaPoolDisplayProps {
  pool: { W: number; U: number; B: number; R: number; G: number; C: number };
}

const MANA_COLORS: Record<string, { bg: string; label: string }> = {
  W: { bg: '#F9E076', label: 'White' },
  U: { bg: '#0E68AB', label: 'Blue' },
  B: { bg: '#150B00', label: 'Black' },
  R: { bg: '#D3202A', label: 'Red' },
  G: { bg: '#00733E', label: 'Green' },
  C: { bg: '#CAC5C0', label: 'Colorless' },
};

export default function ManaPoolDisplay({ pool }: ManaPoolDisplayProps) {
  const total = Object.values(pool).reduce((a, b) => a + b, 0);

  if (total === 0) return null;

  return (
    <div className="flex items-center gap-1.5 px-2 py-1 bg-gray-100 dark:bg-gray-800 rounded-lg">
      <span className="text-xs font-medium text-gray-500 dark:text-gray-400 mr-1">
        Mana:
      </span>
      {Object.entries(MANA_COLORS).map(([key, config]) => {
        const count = pool[key as keyof typeof pool] || 0;
        if (count === 0) return null;
        return (
          <span
            key={key}
            className="inline-flex items-center justify-center w-6 h-6 rounded-full text-xs font-bold"
            style={{
              backgroundColor: config.bg,
              color: key === 'B' || key === 'U' || key === 'G' ? '#fff' : '#000',
            }}
            title={`${config.label}: ${count}`}
          >
            {count}
          </span>
        );
      })}
      <span className="text-xs text-gray-500 dark:text-gray-400 ml-1">
        ({total})
      </span>
    </div>
  );
}
