import { fireEvent, screen, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import type dynamicType from 'next/dynamic';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { startMsw } from './support/msw';
import { installDomShims, removeDomShims } from './support/dom-shims';
import {
  API,
  SERVER_RESUME,
  backgroundHandlers,
  en,
  nameField,
  renderBuilder,
  resumeBody,
  route,
} from './support/builder-page';

/**
 * Switching the editor view or a preview tab whose code hasn't loaded yet. In the App
 * Router, `next/dynamic` is Next's app-dynamic, which suspends while a part's code loads;
 * vitest would resolve the Pages Router version, which paints nothing instead. Each part
 * arrives 30ms late here, as a fetched chunk does in the browser.
 */

vi.mock('next/navigation', async () => (await import('./support/navigation')).navigation);
vi.mock('next/dynamic', async () => {
  const appDynamic = (await import('next/dist/shared/lib/app-dynamic'))
    .default as typeof dynamicType;
  const late: typeof dynamicType = (loader, options) =>
    appDynamic(
      () =>
        new Promise((resolve) => setTimeout(resolve, 30)).then(() =>
          (loader as () => Promise<never>)()
        ),
      options
    );
  return { default: late };
});

const server = startMsw();

beforeEach(() => {
  installDomShims();
  localStorage.clear();
  route.search = 'id=a';
  server.use(
    ...backgroundHandlers(),
    http.get(`${API}/resumes`, () => HttpResponse.json(resumeBody(SERVER_RESUME)))
  );
});

afterEach(() => {
  removeDomShims();
});

const tab = (name: string) => screen.getByRole('tab', { name });

async function loaded() {
  await screen.findByDisplayValue('Ada Lovelace');
}

describe('builder tab switch while the code loads', () => {
  it('keeps the builder on screen, then opens the Design view', async () => {
    renderBuilder();
    await loaded();

    fireEvent.click(tab(en.builder.leftPanel.designView));

    expect(screen.queryAllByText(en.common.loading)).toHaveLength(0);
    expect(nameField()).toBeVisible();
    expect(
      await screen.findByRole('radiogroup', { name: en.builder.formatting.template })
    ).toBeVisible();
    expect(nameField()).not.toBeVisible();
  });

  it('keeps the builder on screen, then opens the preview tab', async () => {
    renderBuilder();
    await loaded();
    const writing = tab(en.builder.previewTabs.writing);

    fireEvent.click(writing);

    expect(screen.queryAllByText(en.common.loading)).toHaveLength(0);
    expect(nameField()).toBeVisible();
    await waitFor(() => expect(writing).toHaveAttribute('aria-selected', 'true'));
  });

  it('fades each pane in as its tab opens (panel-swap, globals.css)', async () => {
    renderBuilder();
    await loaded();
    fireEvent.click(tab(en.builder.previewTabs.writing));

    await waitFor(() => expect(screen.getByRole('tabpanel')).toHaveClass('panel-swap'));
    expect(
      document.getElementById('builder-editor-heading')?.closest('.panel-swap')
    ).not.toBeNull();
  });
});
