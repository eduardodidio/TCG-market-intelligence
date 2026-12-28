interface CardInstance {
  instance_id: string;
  name: string;
  type_line?: string;
  permanent_info?: {
    is_aura?: boolean;
    is_equipment?: boolean;
    is_artifact_creature?: boolean;
  };
  attached_to?: string;
  equip_cost?: string;
}

interface PermanentCardProps {
  card: CardInstance;
  attachedToName?: string;
  onAttach?: (targetId: string) => void;
}

function getBorderClass(card: CardInstance): string {
  const pinfo = card.permanent_info;
  if (!pinfo) return 'border-gray-300 dark:border-gray-600';
  if (pinfo.is_equipment) return 'border-gray-400 dark:border-gray-500 bg-gray-50 dark:bg-gray-800';
  if (pinfo.is_aura) return 'border-purple-400 dark:border-purple-600 bg-purple-50 dark:bg-purple-900/20';
  const tl = (card.type_line || '').toLowerCase();
  if (tl.includes('enchantment')) return 'border-purple-300 dark:border-purple-700';
  if (tl.includes('artifact')) return 'border-gray-400 dark:border-gray-500';
  return 'border-gray-300 dark:border-gray-600';
}

export default function PermanentCard({ card, attachedToName }: PermanentCardProps) {
  const borderClass = getBorderClass(card);
  const pinfo = card.permanent_info;

  return (
    <div className={`rounded-lg border-2 p-2 text-xs ${borderClass}`}>
      <div className="flex items-center gap-1">
        {pinfo?.is_equipment && <span title="Equipment">&#x2699;&#xFE0F;</span>}
        {pinfo?.is_aura && <span title="Aura">&#x2728;</span>}
        <span className="font-medium truncate">{card.name}</span>
      </div>
      {attachedToName && (
        <div className="text-gray-500 dark:text-gray-400 text-[10px] mt-0.5">
          &rarr; {attachedToName}
        </div>
      )}
      {pinfo?.is_equipment && card.equip_cost && (
        <div className="text-gray-500 dark:text-gray-400 text-[10px] mt-0.5">
          Equip {card.equip_cost}
        </div>
      )}
    </div>
  );
}
