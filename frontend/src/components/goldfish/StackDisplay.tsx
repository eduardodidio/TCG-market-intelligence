interface StackItem {
  item_id: string;
  item_type: string;
  card_name: string;
  controller: number;
  targets: string[];
  is_counterable: boolean;
  mana_cost_str: string | null;
  details: string;
}

interface StackDisplayProps {
  items: StackItem[];
  priorityPlayer: number;
  currentPlayer: number;
  onPassPriority: () => void;
  onRespondWithCard?: (cardId: string) => void;
}

export default function StackDisplay({
  items,
  priorityPlayer,
  currentPlayer,
  onPassPriority,
}: StackDisplayProps) {
  if (!items || items.length === 0) return null;

  const isMyPriority = priorityPlayer === currentPlayer;

  return (
    <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-300 dark:border-amber-700 rounded-lg p-3 my-2">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-sm font-semibold text-amber-800 dark:text-amber-200">
          Stack ({items.length})
        </h3>
        {isMyPriority && (
          <span className="text-xs px-2 py-0.5 bg-green-100 dark:bg-green-900/40 text-green-700 dark:text-green-300 rounded-full animate-pulse">
            Your priority
          </span>
        )}
      </div>

      <div className="space-y-1.5">
        {[...items].reverse().map((item, idx) => (
          <div
            key={item.item_id}
            className="flex items-center justify-between bg-white dark:bg-gray-800 rounded px-2 py-1.5 text-sm border border-gray-200 dark:border-gray-700"
          >
            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-400">{items.length - idx}.</span>
              <span className="font-medium">{item.card_name}</span>
              {item.mana_cost_str && (
                <span className="text-xs text-gray-500">{item.mana_cost_str}</span>
              )}
            </div>
            <div className="flex items-center gap-1.5">
              <span className="text-xs text-gray-500">P{item.controller}</span>
              {item.is_counterable && (
                <span className="text-xs px-1 py-0.5 bg-red-100 dark:bg-red-900/30 text-red-600 dark:text-red-400 rounded">
                  Counterable
                </span>
              )}
            </div>
          </div>
        ))}
      </div>

      {isMyPriority && (
        <button
          onClick={onPassPriority}
          className="mt-2 w-full py-1.5 text-sm font-medium text-white bg-green-600 hover:bg-green-700 rounded-lg transition-colors"
        >
          Pass Priority
        </button>
      )}
    </div>
  );
}
