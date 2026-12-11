import { createRef } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { Hint } from '@/components/ui/hint';
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

// vitest.setup.ts gives Hint its loaded form (ui-sdk's Tooltip);
// tests/hint-loading.test.tsx covers the native title it paints first.

// Tab to the control and wait for its tooltip. ui-sdk starts telling a Tab from a click a
// moment after the first tooltip mounts.
const openByKeyboard = async (control: HTMLElement) => {
  await new Promise((resolve) => setTimeout(resolve, 0));
  fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Tab' });
  control.focus();
  const tooltip = await screen.findByRole('tooltip');
  await waitFor(() => expect(tooltip).toHaveAttribute('data-open'));
  return tooltip;
};

// After Escape, read ui-sdk's own state: a tooltip that opened right after another one
// closes at once, and jsdom (no :popover-open) leaves it painted.
const expectClosed = (tooltip: HTMLElement) =>
  waitFor(() => expect(tooltip).toHaveAttribute('data-closed'));

describe('Hint', () => {
  it('names an icon button once, with no description and no native title', () => {
    render(
      <Hint label="Delete section">
        <button type="button" aria-label="Delete section">
          <svg aria-hidden="true" />
        </button>
      </Hint>
    );
    const button = screen.getByRole('button', { name: 'Delete section' });
    expect(button).not.toHaveAccessibleDescription();
    expect(button).not.toHaveAttribute('title');
  });

  it('describes a control that has a name of its own', () => {
    render(
      <Hint label="Two columns with a sidebar">
        <button type="button">Modern</button>
      </Hint>
    );
    const button = screen.getByRole('button', { name: 'Modern' });
    expect(button).toHaveAccessibleDescription('Two columns with a sidebar');
  });

  it('keeps a toggle’s fixed name and describes what a press does now', () => {
    render(
      <Hint label="Show section">
        <button type="button" aria-label="Hide section" aria-pressed="true">
          <svg aria-hidden="true" />
        </button>
      </Hint>
    );
    const button = screen.getByRole('button', { name: 'Hide section' });
    expect(button).toHaveAccessibleDescription('Show section');
  });

  it('shows on keyboard focus, and Escape hides it with focus left on the control', async () => {
    render(
      <Hint label="Refresh">
        <button type="button" aria-label="Refresh">
          <svg aria-hidden="true" />
        </button>
      </Hint>
    );
    const button = screen.getByRole('button', { name: 'Refresh' });
    const tooltip = await openByKeyboard(button);
    expect(tooltip).toHaveTextContent('Refresh');

    fireEvent.keyDown(button, { key: 'Escape' });
    await expectClosed(tooltip);
    expect(button).toHaveFocus();
  });

  it('closes only itself on Escape inside a dialog', async () => {
    const onOpenChange = vi.fn();
    render(
      <Dialog open onOpenChange={onOpenChange}>
        <DialogContent>
          <DialogTitle>Edit</DialogTitle>
          {/* Takes focus when the dialog opens; the test then tabs on to Remove. */}
          <input aria-label="Title" />
          <Hint label="Remove">
            <button type="button" aria-label="Remove">
              <svg aria-hidden="true" />
            </button>
          </Hint>
        </DialogContent>
      </Dialog>
    );
    const button = screen.getByRole('button', { name: 'Remove' });
    expect(screen.getByRole('textbox', { name: 'Title' })).toHaveFocus();
    const tooltip = await openByKeyboard(button);

    fireEvent.keyDown(button, { key: 'Escape' });
    await expectClosed(tooltip);
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(button).toHaveFocus();
  });

  it('keeps the control’s own handlers and ref (a drag handle’s)', () => {
    const onPointerDown = vi.fn();
    const ref = createRef<HTMLDivElement>();
    render(
      <Hint label="Drag to reorder">
        <div
          ref={ref}
          role="button"
          tabIndex={0}
          aria-label="Drag to reorder"
          onPointerDown={onPointerDown}
        />
      </Hint>
    );
    const handle = screen.getByRole('button', { name: 'Drag to reorder' });
    expect(ref.current).toBe(handle);
    fireEvent.pointerDown(handle);
    expect(onPointerDown).toHaveBeenCalledTimes(1);
  });
});
