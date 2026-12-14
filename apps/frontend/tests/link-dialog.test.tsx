import { render, screen } from '@testing-library/react';
import type { Editor } from '@tiptap/react';
import { describe, expect, it, vi } from 'vitest';
import { LinkDialog } from '@/components/ui/link-dialog';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

function editorWith(href: string | null): Editor {
  return {
    state: { selection: { from: 1, to: 1 }, doc: { textBetween: () => '' } },
    getAttributes: () => (href ? { href } : {}),
    isActive: (name: string) => name === 'link' && href !== null,
  } as unknown as Editor;
}

describe('LinkDialog', () => {
  it('takes every word of a new link from the translations', () => {
    render(<LinkDialog editor={editorWith(null)} onClose={vi.fn()} />);
    const dialog = screen.getByRole('dialog', { name: 'richText.linkDialog.addTitle' });
    expect(dialog).toBeTruthy();
    expect(screen.getByLabelText('richText.linkDialog.textLabel')).toHaveAttribute(
      'placeholder',
      'richText.linkDialog.textPlaceholder'
    );
    expect(screen.getByLabelText('richText.linkDialog.urlLabel')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'common.cancel' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'richText.linkDialog.add' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'richText.linkDialog.remove' })).toBeNull();
  });

  it('offers to update or remove a link that is already there', () => {
    render(<LinkDialog editor={editorWith('https://example.com')} onClose={vi.fn()} />);
    expect(screen.getByRole('dialog', { name: 'richText.linkDialog.editTitle' })).toBeTruthy();
    expect(screen.getByLabelText('richText.linkDialog.urlLabel')).toHaveValue(
      'https://example.com'
    );
    expect(screen.getByRole('button', { name: 'richText.linkDialog.update' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'richText.linkDialog.remove' })).toBeTruthy();
  });
});
