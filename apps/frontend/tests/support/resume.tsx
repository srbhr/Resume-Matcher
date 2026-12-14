import { render, waitFor, type RenderResult } from '@testing-library/react';
import type { ReactElement } from 'react';
import { expect, vi } from 'vitest';

// Every template but Single column loads through next/dynamic. Loaded here first,
// each dynamic import resolves from the module cache, so the wait below is short.
import '@/components/resume/resume-two-column';
import '@/components/resume/resume-modern';
import '@/components/resume/resume-modern-two-column';
import '@/components/resume/resume-latex';
import '@/components/resume/resume-clean';
import '@/components/resume/resume-vivid';
import '@/components/resume/resume-vivid-single';
import '@/components/resume/resume-modern-deedy';
import '@/components/resume/resume-deedy';

const FELL_BACK = /template failed to load; showing Single column/;

/**
 * Renders a `<Resume>` and waits for its template to arrive. Straight after
 * render() a lazy template's resume is empty, so a check that something is
 * absent would pass on nothing.
 *
 * Fails if the template's code didn't load: the resume then shows in Single
 * column, which isn't the template under test. Only the first render after a
 * failed load logs it (later ones reuse the cached fallback), so one case per
 * test file fails, which is enough to turn the suite red.
 */
export async function renderResume(ui: ReactElement): Promise<RenderResult> {
  const consoleError = vi.spyOn(console, 'error');
  try {
    const result = render(ui);
    await waitFor(() =>
      expect(result.container.firstElementChild?.childElementCount).toBeGreaterThan(0)
    );
    const fallback = consoleError.mock.calls.find(
      ([message]) => typeof message === 'string' && FELL_BACK.test(message)
    );
    if (fallback) throw new Error(`Rendered Single column instead: ${fallback[0]}`);
    return result;
  } finally {
    consoleError.mockRestore();
  }
}
