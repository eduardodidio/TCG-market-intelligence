import { useEffect, useRef } from 'react';

interface MenuItem {
  label: string;
  action: string;
  icon?: string;
  disabled?: boolean;
}

interface ContextMenuProps {
  x: number;
  y: number;
  items: MenuItem[];
  onSelect: (action: string) => void;
  onClose: () => void;
}

export default function ContextMenu({ x, y, items, onSelect, onClose }: ContextMenuProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        onClose();
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [onClose]);

  return (
    <div
      ref={ref}
      className="fixed z-[100] bg-gray-800 border border-gray-600 rounded-lg shadow-xl py-1 min-w-[160px]"
      style={{ left: x, top: y }}
    >
      {items.map((item) => (
        <button
          key={item.action}
          className="w-full text-left px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-700 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-2"
          onClick={() => { onSelect(item.action); onClose(); }}
          disabled={item.disabled}
        >
          {item.icon && <span className="text-xs">{item.icon}</span>}
          {item.label}
        </button>
      ))}
    </div>
  );
}
