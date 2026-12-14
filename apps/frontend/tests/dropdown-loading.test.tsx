import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

// The real Dropdown: a native select until ui-sdk's Select has loaded (the other specs
// get the loaded Select from vitest.setup.ts).
vi.unmock('@/components/ui/dropdown');

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

const OPTIONS = [
  { id: 'a', label: 'Alpha' },
  { id: 'b', label: 'Beta' },
];

/** Holds the Select's code back until `arrive()`, or fails it with `fail()`. */
function gateSelect() {
  let arrive!: () => void;
  let fail!: () => void;
  const gate = new Promise<void>((resolve, reject) => {
    arrive = resolve;
    fail = () => reject(new Error('ChunkLoadError'));
  });
  vi.doMock('@/components/ui/select', async () => {
    await gate;
    return vi.importActual<typeof import('@/components/ui/select')>('@/components/ui/select');
  });
  return {
    arrive: () => act(async () => arrive()),
    fail: () =>
      act(async () => {
        fail();
        await gate.catch(() => undefined);
      }),
  };
}

async function renderDropdown(props: { value?: string; onChange?: (value: string) => void } = {}) {
  const { Dropdown } = await import('@/components/ui/dropdown');
  render(
    <Dropdown
      label="Stage"
      options={OPTIONS}
      value={props.value ?? 'a'}
      onChange={props.onChange ?? vi.fn()}
      placeholder="Pick a stage"
    />
  );
}

afterEach(() => {
  vi.doUnmock('@/components/ui/select');
  vi.resetModules();
  vi.restoreAllMocks();
});

describe('Dropdown loading', () => {
  it('works as a native select before the Select arrives', async () => {
    gateSelect();
    const onChange = vi.fn();
    await renderDropdown({ onChange });
    const native = screen.getByRole('combobox', { name: 'Stage' });
    expect(native.tagName).toBe('SELECT');
    expect(native).toHaveValue('a');
    fireEvent.change(native, { target: { value: 'b' } });
    expect(onChange).toHaveBeenCalledExactlyOnceWith('b');
  });

  it('paints at the size it will keep after the swap', async () => {
    gateSelect();
    const { Dropdown } = await import('@/components/ui/dropdown');
    render(<Dropdown label="Stage" size="sm" options={OPTIONS} value="a" onChange={vi.fn()} />);
    const native = screen.getByRole('combobox', { name: 'Stage' });
    expect(native.tagName).toBe('SELECT');
    expect(native).toHaveClass('h-8');
    expect(native).not.toHaveClass('h-10');
  });

  it('shows the placeholder when the value matches no option', async () => {
    gateSelect();
    await renderDropdown({ value: 'stage-that-was-removed' });
    expect(screen.getByRole('combobox', { name: 'Stage' })).toHaveDisplayValue('Pick a stage');
  });

  it('without a label, is named by its placeholder', async () => {
    gateSelect();
    const { Dropdown } = await import('@/components/ui/dropdown');
    render(<Dropdown options={OPTIONS} value="" placeholder="Move to" onChange={vi.fn()} />);
    expect(screen.getByRole('combobox', { name: 'Move to' }).tagName).toBe('SELECT');
  });

  it("becomes ui-sdk's Select once its code arrives", async () => {
    const gate = gateSelect();
    await renderDropdown({ value: 'b' });
    await gate.arrive();
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name: 'Stage' }).tagName).toBe('BUTTON')
    );
    expect(screen.getByRole('combobox', { name: 'Stage' })).toHaveTextContent('Beta');
  });

  it('waits while the native select is in use, then swaps', async () => {
    const gate = gateSelect();
    await renderDropdown();
    const native = screen.getByRole('combobox', { name: 'Stage' });
    native.focus();
    await gate.arrive();
    // Give the code time to land: the swap would have happened by now.
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.getByRole('combobox', { name: 'Stage' })).toBe(native);

    await act(async () => native.blur());
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name: 'Stage' }).tagName).toBe('BUTTON')
    );
  });

  it('keeps the native select, working, when the code never arrives', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const gate = gateSelect();
    const onChange = vi.fn();
    await renderDropdown({ onChange });
    await gate.fail();
    const native = screen.getByRole('combobox', { name: 'Stage' });
    expect(native.tagName).toBe('SELECT');
    fireEvent.change(native, { target: { value: 'b' } });
    expect(onChange).toHaveBeenCalledExactlyOnceWith('b');
    expect(warn).toHaveBeenCalledWith(
      'Select failed to load; keeping the native select.',
      expect.any(Error)
    );
  });
});
