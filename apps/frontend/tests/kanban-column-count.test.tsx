import { render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { KanbanColumn } from '@/components/tracker/kanban-column';
import type { Application } from '@/lib/api/tracker';

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({ t: (key: string) => key, locale: 'en' }),
}));
vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }));

const card = (id: string): Application => ({
  application_id: id,
  job_id: `j-${id}`,
  resume_id: `r-${id}`,
  master_resume_id: null,
  status: 'applied',
  company: `Company ${id}`,
  role: 'Engineer',
  applied_at: null,
  notes: null,
  position: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
});

const renderColumn = (applications: Application[]) =>
  render(
    <KanbanColumn
      status="applied"
      applications={applications}
      selectedIds={new Set()}
      onToggleSelect={vi.fn()}
      onOpen={vi.fn()}
      onAdd={vi.fn()}
    />
  );

describe('KanbanColumn', () => {
  it('counts its cards in dot-matrix beside the stage name, read out as the number', () => {
    renderColumn([card('a'), card('b'), card('c')]);
    const heading = screen.getByRole('heading', { level: 2, name: 'tracker.columns.applied' });
    const header = heading.parentElement?.parentElement as HTMLElement;
    const count = within(header).getByRole('img', { name: '3' });
    expect(count.tagName.toLowerCase()).toBe('svg');
    expect(count.querySelectorAll('circle').length).toBeGreaterThan(0);
  });

  it('counts an empty stage as 0', () => {
    renderColumn([]);
    expect(screen.getByRole('img', { name: '0' })).toBeInTheDocument();
  });
});
