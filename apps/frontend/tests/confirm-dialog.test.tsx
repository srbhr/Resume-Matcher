import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog';

// vitest.setup.ts gives ConfirmDialog its loaded dialog (ui-sdk's AlertDialog), so it
// opens in the same render; tests/confirm-dialog-loading.test.tsx covers the loading.

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({
    t: (key: string) => key,
  }),
}));

const renderDialog = (props: Partial<React.ComponentProps<typeof ConfirmDialog>> = {}) => {
  const handlers = { onOpenChange: vi.fn(), onConfirm: vi.fn(), onCancel: vi.fn() };
  render(
    <ConfirmDialog
      open
      title="Delete resume?"
      description="It goes for good."
      {...handlers}
      {...props}
    />
  );
  return handlers;
};

describe('ConfirmDialog', () => {
  it('contains long descriptions within a scrollable flex column', () => {
    const description = `Download failed: ${'unbroken-error-token-'.repeat(30)}`;
    renderDialog({ description });

    const descriptionElement = screen.getByText(description);
    expect(descriptionElement).toHaveClass(
      'max-h-60',
      'overflow-y-auto',
      'whitespace-pre-wrap',
      '[overflow-wrap:anywhere]'
    );
    expect(descriptionElement.parentElement).toHaveClass('min-w-0', 'flex-1');
  });

  it('is an alert dialog named by its question and described by its consequence', () => {
    renderDialog();
    const dialog = screen.getByRole('alertdialog', { name: 'Delete resume?' });
    expect(dialog).toHaveAccessibleDescription('It goes for good.');
  });

  it('starts on Cancel, the least destructive answer', async () => {
    renderDialog({ variant: 'danger', confirmLabel: 'Delete' });
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'common.cancel' })).toHaveFocus()
    );
  });

  it('starts on the answer when there is only one', async () => {
    renderDialog({ showCancelButton: false, confirmLabel: 'OK' });
    await waitFor(() => expect(screen.getByRole('button', { name: 'OK' })).toHaveFocus());
  });

  it('confirms, then closes', () => {
    const { onConfirm, onOpenChange, onCancel } = renderDialog({ confirmLabel: 'Delete' });
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onConfirm).toHaveBeenCalledWith();
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onCancel).not.toHaveBeenCalled();
  });

  it('leaves closing to the caller when closeOnConfirm is false', () => {
    const { onConfirm, onOpenChange } = renderDialog({
      confirmLabel: 'Delete',
      closeOnConfirm: false,
    });
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onOpenChange).not.toHaveBeenCalled();
  });

  it('cancels, then closes', () => {
    const { onConfirm, onOpenChange, onCancel } = renderDialog();
    fireEvent.click(screen.getByRole('button', { name: 'common.cancel' }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it('shows an error under the question', () => {
    renderDialog({ errorMessage: 'Could not delete.' });
    expect(screen.getByRole('alertdialog')).toHaveTextContent('Could not delete.');
  });

  // Dialog is a native modal <dialog>: anything outside it is inert in a browser.
  describe('over an open Dialog', () => {
    const renderOverDialog = () => {
      const onDialogChange = vi.fn();
      const onConfirmChange = vi.fn();
      const ui = (confirmOpen: boolean, dialogOpen = true) => (
        <Dialog open={dialogOpen} onOpenChange={onDialogChange}>
          <DialogContent>
            <DialogTitle>Upload resume</DialogTitle>
          </DialogContent>
          <ConfirmDialog
            open={confirmOpen}
            onOpenChange={onConfirmChange}
            title="Delete resume?"
            description="It goes for good."
            onConfirm={vi.fn()}
          />
        </Dialog>
      );
      const { rerender } = render(ui(false));
      rerender(ui(true));
      return { onDialogChange, onConfirmChange, closeDialog: () => rerender(ui(true, false)) };
    };

    it('renders inside the dialog, so it can be used', () => {
      renderOverDialog();
      const dialog = screen.getByRole('dialog', { name: 'Upload resume' });
      expect(dialog).toContainElement(screen.getByRole('alertdialog'));
    });

    it('stays when the dialog closes under it, moved out to the page', async () => {
      const { closeDialog } = renderOverDialog();
      closeDialog();
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      const confirm = screen.getByRole('alertdialog', { name: 'Delete resume?' });
      expect(confirm.closest('dialog')).toBeNull();
    });

    it('closes alone on Escape', () => {
      const { onDialogChange, onConfirmChange } = renderOverDialog();
      fireEvent.keyDown(screen.getByRole('button', { name: 'common.cancel' }), { key: 'Escape' });
      expect(onConfirmChange).toHaveBeenCalledWith(false);
      expect(onDialogChange).not.toHaveBeenCalled();
    });
  });

  describe('dismissal', () => {
    it('shows the Close button by default, and it closes without cancelling', () => {
      const { onOpenChange, onCancel } = renderDialog();
      fireEvent.click(screen.getByRole('button', { name: 'common.close' }));
      expect(onOpenChange).toHaveBeenCalledWith(false);
      expect(onCancel).not.toHaveBeenCalled();
    });

    it('closes on Escape', () => {
      const { onOpenChange } = renderDialog();
      fireEvent.keyDown(screen.getByRole('button', { name: 'common.cancel' }), { key: 'Escape' });
      expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    it('never closes on a press outside, as an alert dialog', () => {
      const { onOpenChange } = renderDialog();
      fireEvent.pointerDown(document.body);
      fireEvent.click(document.body);
      expect(onOpenChange).not.toHaveBeenCalled();
    });

    it('hides the Close button while cancel is disabled', () => {
      renderDialog({ cancelDisabled: true });
      expect(screen.queryByRole('button', { name: 'common.close' })).not.toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'common.cancel' })).toBeDisabled();
    });

    it('hides the Close button when dismissible is false', () => {
      renderDialog({ dismissible: false });
      expect(screen.queryByRole('button', { name: 'common.close' })).not.toBeInTheDocument();
    });

    it('ignores Escape when dismissible is false', () => {
      const { onOpenChange } = renderDialog({ dismissible: false });
      fireEvent.keyDown(screen.getByRole('button', { name: 'common.cancel' }), { key: 'Escape' });
      expect(onOpenChange).not.toHaveBeenCalled();
      expect(screen.getByRole('alertdialog')).toBeInTheDocument();
    });
  });
});
