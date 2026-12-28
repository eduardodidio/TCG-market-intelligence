const COLOR_MAP: Record<string, string> = {
  W: '#F9E076',
  U: '#0E68AB',
  B: '#150B00',
  R: '#D3202A',
  G: '#00733E',
  C: '#CAC5C0',
};

interface LandColorBadgeProps {
  produces: string[];
}

export default function LandColorBadge({ produces }: LandColorBadgeProps) {
  if (!produces || produces.length === 0) return null;

  return (
    <div className="flex gap-0.5">
      {produces.map((color, i) => (
        <span
          key={`${color}-${i}`}
          className="inline-block w-3 h-3 rounded-full border border-gray-300 dark:border-gray-600"
          style={{ backgroundColor: COLOR_MAP[color] || '#CAC5C0' }}
          title={color}
        />
      ))}
    </div>
  );
}
