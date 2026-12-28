import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import PermanentCard from '../PermanentCard';

describe('PermanentCard', () => {
  it('renders card name', () => {
    render(<PermanentCard card={{ instance_id: '1', name: 'Sol Ring' }} />);
    expect(screen.getByText('Sol Ring')).toBeInTheDocument();
  });

  it('shows equipment icon', () => {
    render(
      <PermanentCard
        card={{
          instance_id: '1',
          name: 'Bonesplitter',
          permanent_info: { is_equipment: true },
        }}
      />
    );
    expect(screen.getByTitle('Equipment')).toBeInTheDocument();
  });

  it('shows aura icon', () => {
    render(
      <PermanentCard
        card={{
          instance_id: '1',
          name: 'Holy Strength',
          permanent_info: { is_aura: true },
        }}
      />
    );
    expect(screen.getByTitle('Aura')).toBeInTheDocument();
  });

  it('shows attachment label', () => {
    render(
      <PermanentCard
        card={{ instance_id: '1', name: 'Bonesplitter', permanent_info: { is_equipment: true } }}
        attachedToName="Soldier"
      />
    );
    expect(screen.getByText(/Soldier/)).toBeInTheDocument();
  });

  it('shows equip cost', () => {
    render(
      <PermanentCard
        card={{
          instance_id: '1',
          name: 'Bonesplitter',
          permanent_info: { is_equipment: true },
          equip_cost: '{1}',
        }}
      />
    );
    expect(screen.getByText(/Equip \{1\}/)).toBeInTheDocument();
  });
});
