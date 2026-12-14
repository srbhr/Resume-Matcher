import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { Dropdown } from '@/components/ui/dropdown';
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog';

// vitest.setup.ts gives Dropdown its loaded form (ui-sdk's Select);
// tests/dropdown-loading.test.tsx covers the native select it paints first.

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

const OPTIONS = [
  { id: 'a', label: 'Alpha' },
  { id: 'b', label: 'Beta' },
  { id: 'c', label: 'Gamma' },
];

function Harness({
  initial = 'a',
  placeholder,
  onChange,
}: {
  initial?: string;
  placeholder?: string;
  onChange?: (value: string) => void;
}) {
  const [value, setValue] = useState(initial);
  return (
    <Dropdown
      label="Stage"
      options={OPTIONS}
      value={value}
      onChange={(next) => {
        setValue(next);
        onChange?.(next);
      }}
      placeholder={placeholder}
    />
  );
}

const trigger = () => screen.getByRole('combobox', { name: 'Stage' });
const open = () => {
  trigger().focus();
  fireEvent.keyDown(trigger(), { key: 'ArrowDown' });
  return screen.getByRole('listbox');
};

describe('Dropdown', () => {
  it('is a combobox named by its label that shows the chosen option, closed', () => {
    render(<Harness initial="b" />);
    expect(trigger()).toHaveTextContent('Beta');
    expect(trigger()).toHaveAttribute('aria-expanded', 'false');
  });

  it('shows the placeholder and selects nothing when the value matches no option', () => {
    render(<Harness initial="" placeholder="Move to…" />);
    expect(trigger()).toHaveTextContent('Move to…');
    open();
    const selected = screen
      .getAllByRole('option')
      .filter((option) => option.getAttribute('aria-selected') === 'true');
    expect(selected).toHaveLength(0);
  });

  it('opens on the chosen option, moves with the arrows, and chooses with Enter', async () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);
    open();
    const alpha = screen.getByRole('option', { name: 'Alpha' });
    await waitFor(() => expect(alpha).toHaveFocus());
    expect(alpha).toHaveAttribute('aria-selected', 'true');

    fireEvent.keyDown(alpha, { key: 'ArrowDown' });
    const beta = screen.getByRole('option', { name: 'Beta' });
    await waitFor(() => expect(beta).toHaveFocus());
    fireEvent.keyDown(beta, { key: 'Enter' });

    expect(onChange).toHaveBeenCalledExactlyOnceWith('b');
    await waitFor(() => expect(screen.queryByRole('listbox')).not.toBeInTheDocument());
    expect(trigger()).toHaveTextContent('Beta');
    expect(trigger()).toHaveFocus();
  });

  it('chooses an option clicked', async () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);
    open();
    fireEvent.click(screen.getByRole('option', { name: 'Gamma' }));
    expect(onChange).toHaveBeenCalledExactlyOnceWith('c');
    await waitFor(() => expect(trigger()).toHaveTextContent('Gamma'));
  });

  it('closes on Escape without choosing, and returns focus to the trigger', async () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);
    open();
    const alpha = screen.getByRole('option', { name: 'Alpha' });
    await waitFor(() => expect(alpha).toHaveFocus());
    fireEvent.keyDown(alpha, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('listbox')).not.toBeInTheDocument());
    expect(trigger()).toHaveFocus();
    expect(onChange).not.toHaveBeenCalled();
  });

  it('chooses by typing on the closed trigger, like a native select', () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);
    trigger().focus();
    fireEvent.keyDown(trigger(), { key: 'g' });
    expect(onChange).toHaveBeenCalledExactlyOnceWith('c');
  });

  it('closes only the list on Escape inside a dialog', async () => {
    const onOpenChange = vi.fn();
    render(
      <Dialog open onOpenChange={onOpenChange}>
        <DialogContent>
          <DialogTitle>Add application</DialogTitle>
          <Harness />
        </DialogContent>
      </Dialog>
    );
    open();
    const alpha = screen.getByRole('option', { name: 'Alpha' });
    await waitFor(() => expect(alpha).toHaveFocus());
    fireEvent.keyDown(alpha, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('listbox')).not.toBeInTheDocument());
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole('dialog', { name: 'Add application' })).toBeInTheDocument();
  });

  it('lists option descriptions, keeping them out of the chosen label', () => {
    render(
      <Dropdown
        label="Stage"
        options={[{ id: 'a', label: 'Alpha', description: 'First stage' }]}
        value="a"
        onChange={vi.fn()}
      />
    );
    expect(trigger()).toHaveTextContent(/^Alpha$/);
    open();
    expect(within(screen.getByRole('option')).getByText('First stage')).toBeInTheDocument();
  });

  it('is described by its description', () => {
    render(
      <Dropdown
        label="Stage"
        description="Where the application stands."
        options={OPTIONS}
        value="a"
        onChange={vi.fn()}
      />
    );
    expect(trigger()).toHaveAccessibleDescription('Where the application stands.');
  });

  it('keeps a hidden label as the name', () => {
    render(<Dropdown label="Stage" hideLabel options={OPTIONS} value="a" onChange={vi.fn()} />);
    expect(screen.getByText('Stage')).toHaveClass('sr-only');
    expect(trigger()).toBeInTheDocument();
  });

  it('without a label, is named by its placeholder', () => {
    render(<Dropdown options={OPTIONS} value="" placeholder="Move to" onChange={vi.fn()} />);
    expect(screen.getByRole('combobox', { name: 'Move to' })).toBeInTheDocument();
  });

  it('is 40px tall, or 32px at size sm to match the small keys beside it', () => {
    const { unmount } = render(<Harness />);
    expect(trigger()).toHaveClass('h-10');
    unmount();
    render(<Dropdown label="Stage" size="sm" options={OPTIONS} value="a" onChange={vi.fn()} />);
    expect(trigger()).toHaveClass('h-8');
    expect(trigger()).not.toHaveClass('h-10');
  });

  it('cannot be opened or changed while disabled', () => {
    const onChange = vi.fn();
    render(<Dropdown label="Stage" options={OPTIONS} value="a" onChange={onChange} disabled />);
    expect(trigger()).toBeDisabled();
    fireEvent.click(trigger());
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });
});
