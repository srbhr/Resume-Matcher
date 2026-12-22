import { act, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

afterEach(() => {
  vi.resetModules();
  vi.doUnmock('@/components/progress/progress-steps');
});

describe('WorkingRow', () => {
  it('says what is running before its animated row has loaded, then shows that row', async () => {
    const { WorkingRow } = await import('@/components/progress/working-row');
    render(<WorkingRow label="Writing the letter" description="About a minute" />);

    // Straight away, in words only: no clock yet.
    const row = screen.getByRole('status');
    expect(row).toHaveTextContent('Writing the letter');
    expect(row).toHaveTextContent('About a minute');
    expect(row).not.toHaveTextContent('0:00');

    await act(async () => {
      await import('@/components/progress/progress-steps');
    });
    expect(await screen.findByText('0:00')).toBeInTheDocument();
    expect(screen.getAllByRole('status')).toHaveLength(1);
  });

  it('keeps saying what is running when the animated row fails to load', async () => {
    vi.doMock('@/components/progress/progress-steps', () => {
      throw new Error('chunk gone');
    });
    const warned = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const { WorkingRow } = await import('@/components/progress/working-row');
    render(<WorkingRow label="Writing the letter" />);

    await vi.waitFor(() => expect(warned).toHaveBeenCalled());
    await act(async () => undefined);
    expect(screen.getByRole('status')).toHaveTextContent('Writing the letter');
    warned.mockRestore();
  });
});
