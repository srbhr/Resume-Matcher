import { render } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { TailoredTile } from '@/components/dashboard/tailored-tile';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

function monogramOf(title: string): string {
  const { container } = render(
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
      title={title}
      editedAgo="now"
      editedDate="2026-01-01"
      downloading={false}
      duplicateDisabled={false}
      onDownload={vi.fn()}
      onDuplicate={vi.fn()}
      onDelete={vi.fn()}
    />
  );
  return container.querySelector('.size-12 span')?.textContent ?? '';
}

/** The ink square on a tailored tile holds the title's initials, in any script. */
describe('tailored tile monogram', () => {
  it('takes up to three initials from Latin words, skipping words that start with a symbol', () => {
    expect(monogramOf('Senior Software Engineer at Atlas')).toBe('SSE');
    expect(monogramOf('(Remote) staff engineer')).toBe('SE');
  });

  it('takes initials from any script, not only Latin', () => {
    expect(monogramOf('ßeta Office Manager')).toBe('SOM');
    expect(monogramOf('Développeur Éxpert')).toBe('DÉ');
    expect(monogramOf('Инженер по данным')).toBe('ИПД');
    expect(monogramOf('高级软件工程师')).toBe('高');
  });

  it('keeps wide scripts to two initials, so they fit the 48px square', () => {
    expect(monogramOf('시니어 소프트웨어 엔지니어')).toBe('시소');
    expect(monogramOf('シニア エンジニア 東京')).toBe('シエ');
  });

  it('keeps a character outside the basic plane whole', () => {
    expect(monogramOf('𠀀 Engineer')).toBe('𠀀E');
  });
});
