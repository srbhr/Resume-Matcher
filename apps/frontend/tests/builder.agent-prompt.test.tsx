import { fireEvent, screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { startMsw } from './support/msw';
import { installDomShims, removeDomShims } from './support/dom-shims';
import {
  API,
  SERVER_RESUME,
  backgroundHandlers,
  en,
  renderBuilder,
  resumeBody,
  route,
} from './support/builder-page';

/**
 * In agent mode the builder hands work to the user's coding agent: a dialog with the
 * prompt to paste, whose code loads only in agent mode.
 * Real page, layout and toaster; MSW answers the network.
 */

vi.mock('next/navigation', async () => (await import('./support/navigation')).navigation);

const server = startMsw();

beforeEach(() => {
  installDomShims();
  localStorage.clear();
  route.search = 'id=a&tab=writing';
  server.use(
    ...backgroundHandlers({ agentMode: true }),
    http.get(`${API}/resumes`, () => HttpResponse.json(resumeBody(SERVER_RESUME))),
    http.post(`${API}/writing/check`, () =>
      HttpResponse.json({
        score: 100,
        before_score: null,
        findings: [],
        critic_notes: [],
        rewritten_paths: [],
        rejected_rewrites: 0,
      })
    )
  );
});

afterEach(() => {
  vi.restoreAllMocks();
  removeDomShims();
});

describe('builder agent prompt', () => {
  it('opens with the prompt for this resume, and closes', async () => {
    renderBuilder();

    fireEvent.click(await screen.findByRole('button', { name: en.builder.writing.improve }));

    const dialog = await screen.findByRole('dialog', {
      name: en.agentPrompt.improveWriting.title,
    });
    expect(dialog).toHaveTextContent('improve the writing of resume a:');
    // The corner X and the footer button are both Close.
    fireEvent.click(within(dialog).getAllByRole('button', { name: en.common.close })[1]);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
