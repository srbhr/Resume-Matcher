import { createRef } from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

// The real Hint: a native title until ui-sdk's Tooltip has loaded (the other specs get
// the loaded Tooltip from vitest.setup.ts).
vi.unmock('@/components/ui/hint');

/** Holds the Tooltip's code back until `arrive()`, or fails it with `fail()`. */
function gateTooltip() {
  let arrive!: () => void;
  let fail!: () => void;
  const gate = new Promise<void>((resolve, reject) => {
    arrive = resolve;
    fail = () => reject(new Error('ChunkLoadError'));
  });
  vi.doMock('@/components/ui/tooltip', async () => {
    await gate;
    return vi.importActual<typeof import('@/components/ui/tooltip')>('@/components/ui/tooltip');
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

async function renderHint(ref?: React.Ref<HTMLButtonElement>) {
  const { Hint } = await import('@/components/ui/hint');
  return render(
    <Hint label="Delete section">
      <button ref={ref} type="button" aria-label="Delete section">
        <svg aria-hidden="true" />
      </button>
    </Hint>
  );
}

const control = () => screen.getByRole('button', { name: 'Delete section' });

afterEach(() => {
  vi.doUnmock('@/components/ui/tooltip');
  vi.resetModules();
  vi.restoreAllMocks();
});

describe('Hint loading', () => {
  it('shows the native title before the Tooltip arrives, and passes the ref through', async () => {
    gateTooltip();
    const ref = createRef<HTMLButtonElement>();
    await renderHint(ref);
    expect(control()).toHaveAttribute('title', 'Delete section');
    expect(ref.current).toBe(control());
    expect(screen.queryByRole('tooltip', { hidden: true })).not.toBeInTheDocument();
  });

  it("becomes ui-sdk's Tooltip once its code arrives, named once", async () => {
    const gate = gateTooltip();
    const ref = createRef<HTMLButtonElement>();
    await renderHint(ref);
    await gate.arrive();
    await waitFor(() => expect(control()).not.toHaveAttribute('title'));
    expect(screen.getByRole('tooltip', { hidden: true })).toHaveTextContent('Delete section');
    expect(control()).not.toHaveAccessibleDescription();
    expect(ref.current).toBe(control());
  });

  it('waits while focus is on the control, then swaps', async () => {
    const gate = gateTooltip();
    await renderHint();
    const button = control();
    button.focus();
    await gate.arrive();
    // Give the code time to land: the swap would have happened by now.
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(control()).toBe(button);
    expect(button).toHaveFocus();
    expect(button).toHaveAttribute('title', 'Delete section');

    await act(async () => button.blur());
    await waitFor(() => expect(control()).not.toHaveAttribute('title'));
  });

  it('draws a hint added after the code arrived as the Tooltip from the start', async () => {
    const gate = gateTooltip();
    const { unmount } = await renderHint();
    await gate.arrive();
    await waitFor(() => expect(control()).not.toHaveAttribute('title'));
    unmount();

    await renderHint();
    expect(control()).not.toHaveAttribute('title');
  });

  it('keeps the native title when the code never arrives', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const gate = gateTooltip();
    await renderHint();
    await gate.fail();
    expect(control()).toHaveAttribute('title', 'Delete section');
    expect(warn).toHaveBeenCalledWith(
      'Tooltip failed to load; keeping the native title.',
      expect.any(Error)
    );
  });
});

it('keeps disabled controls hint-free before loading and on load failure', async () => {
  const gate = gateTooltip();
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
  const { Hint } = await import('@/components/ui/hint');
  render(
    <Hint label="Delete section">
      <button disabled>Delete section</button>
    </Hint>
  );
  expect(control()).not.toHaveAttribute('title');
  await gate.fail();
  await waitFor(() => expect(warn).toHaveBeenCalled());
  expect(control()).not.toHaveAttribute('title');
});
