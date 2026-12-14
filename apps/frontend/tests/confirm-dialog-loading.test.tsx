import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

// The real ConfirmDialog, which loads its dialog the first time it opens (the other
// specs get the loaded dialog from vitest.setup.ts).
vi.unmock('@/components/ui/confirm-dialog');

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({
    t: (key: string) => key,
  }),
}));

const props = {
  title: 'Delete resume?',
  description: 'It goes for good.',
  onOpenChange: vi.fn(),
  onConfirm: vi.fn(),
};

afterEach(() => {
  vi.doUnmock('@/components/ui/alert-confirm');
  vi.resetModules();
});

describe('ConfirmDialog loading', () => {
  it('renders nothing until it first opens, then shows the alert dialog', async () => {
    const { ConfirmDialog } = await import('@/components/ui/confirm-dialog');
    const { rerender, container } = render(<ConfirmDialog open={false} {...props} />);
    expect(container).toBeEmptyDOMElement();

    rerender(<ConfirmDialog open {...props} />);
    expect(await screen.findByRole('alertdialog', { name: 'Delete resume?' })).toBeInTheDocument();
  });

  it('says the part failed to load when its code does not arrive', async () => {
    vi.doMock('@/components/ui/alert-confirm', () => {
      throw new Error('ChunkLoadError');
    });
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const { ConfirmDialog } = await import('@/components/ui/confirm-dialog');
    render(<ConfirmDialog open {...props} />);

    const dialog = await screen.findByRole('dialog', { name: 'common.error' });
    expect(dialog).toHaveTextContent('common.partLoadFailed');
    expect(warn).toHaveBeenCalledWith('Confirm dialog failed to load.', expect.any(Error));
    warn.mockRestore();
  });
});
