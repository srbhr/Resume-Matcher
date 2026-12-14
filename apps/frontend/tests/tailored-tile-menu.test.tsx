import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { TailoredTile } from '@/components/dashboard/tailored-tile';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

describe('tailored tile actions menu', () => {
  // The action row takes no pointer events until its tile is hovered, and the menu is a
  // child of the row (in the top layer, but still inheriting pointer-events). A menu that
  // hangs over the tile below would go click-through once the pointer left this tile for
  // it, so a click on Delete would open the tile below instead.
  it('keeps its row clickable while the menu is open, wherever the pointer is', async () => {
    render(
      <TailoredTile
        resume={{
          resume_id: 'r1',
          filename: null,
          is_master: false,
          parent_id: 'm1',
          processing_status: 'ready',
          created_at: '2026-01-01',
          updated_at: '2026-01-01',
        }}
        title="Staff Engineer"
        editedAgo="now"
        editedDate="2026-01-01"
        downloading={false}
        duplicateDisabled={false}
        onDownload={vi.fn()}
        onDuplicate={vi.fn()}
        onDelete={vi.fn()}
      />
    );
    const trigger = await screen.findByRole('button', { name: 'dashboard.tileActions.more' });
    fireEvent.click(trigger);
    const menu = await screen.findByRole('menu');
    const row = trigger.parentElement?.closest('.pointer-events-none');
    expect(row).not.toBeNull();
    expect(row).toContainElement(menu);
    expect(row).toHaveClass('has-[[aria-expanded=true]]:pointer-events-auto');
    expect(trigger).toHaveAttribute('aria-expanded', 'true');
  });
});
