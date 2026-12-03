import { fireEvent, screen } from '@testing-library/react';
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
 * The agent prompt dialog loads only in agent mode. Its code failing to load (a tab
 * left open across an upgrade, a dropped connection) must not take the builder down.
 * Real page, layout and toaster; MSW answers the network.
 */

vi.mock('next/navigation', async () => (await import('./support/navigation')).navigation);
vi.mock('@/components/agent/agent-prompt-dialog', () => {
  throw new Error('ChunkLoadError');
});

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

describe('builder agent prompt whose code failed to load', () => {
  it('says so in a toast and leaves the builder as it was', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    renderBuilder();

    fireEvent.click(await screen.findByRole('button', { name: en.builder.writing.improve }));

    expect(await screen.findByText(en.common.partLoadFailed)).toBeInTheDocument();
    expect(warn).toHaveBeenCalledWith('Agent prompt dialog failed to load.', expect.anything());
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: en.builder.writing.improve })).toBeEnabled();
  });
});
