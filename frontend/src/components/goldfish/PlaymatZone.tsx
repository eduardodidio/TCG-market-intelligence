import React, { useState } from 'react';

interface PlaymatZoneProps {
  zoneName: string;
  label: string;
  children: React.ReactNode;
  onDrop?: (cardId: string, fromZone?: string) => void;
  className?: string;
  compact?: boolean;
  count?: number;
}

export default function PlaymatZone({
  zoneName,
  label,
  children,
  onDrop,
  className = '',
  compact = false,
  count,
}: PlaymatZoneProps) {
  const [isDragOver, setIsDragOver] = useState(false);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    setIsDragOver(true);
  };

  const handleDragLeave = () => setIsDragOver(false);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
    const cardId = e.dataTransfer.getData('text/plain');
    if (cardId && onDrop) {
      onDrop(cardId);
    }
  };

  return (
    <div
      className={`
        rounded-xl border-2 transition-colors duration-150
        ${isDragOver
          ? 'border-yellow-400 bg-yellow-400/10'
          : 'border-gray-600/50 bg-gray-900/40'
        }
        ${compact ? 'p-1.5' : 'p-2'}
        ${className}
      `}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      data-zone={zoneName}
    >
      <div className="flex items-center justify-between mb-1">
        <span className="text-[10px] uppercase tracking-wider text-gray-400 font-semibold">
          {label}
        </span>
        {count !== undefined && (
          <span className="text-[10px] text-gray-500">({count})</span>
        )}
      </div>
      <div className={compact ? 'flex flex-wrap gap-0.5' : 'flex flex-wrap gap-1'}>
        {children}
      </div>
    </div>
  );
}
