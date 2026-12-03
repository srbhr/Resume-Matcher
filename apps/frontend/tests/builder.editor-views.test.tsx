import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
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
  typeName,
} from './support/builder-page';

/**
 * The resume editor's two views (Content, Design), the Save button that shows only while
 * there is something to save, and the preview's sections as links into the editor.
 * Real page, layout and toaster; MSW answers the network.
 */

vi.mock('next/navigation', async () => (await import('./support/navigation')).navigation);

const server = startMsw();
let scrollTo: ReturnType<typeof vi.fn>;

beforeEach(() => {
  installDomShims();
  localStorage.clear();
  route.search = 'id=a';
  // jsdom has no layout, so no Element.scrollTo: record where the editor is asked to go.
  scrollTo = vi.fn();
  Object.defineProperty(HTMLElement.prototype, 'scrollTo', { configurable: true, value: scrollTo });
  server.use(
    ...backgroundHandlers(),
    http.get(`${API}/resumes`, () => HttpResponse.json(resumeBody(SERVER_RESUME))),
    http.patch(`${API}/resumes/:id`, async ({ request }) =>
      HttpResponse.json(resumeBody(await request.json()))
    ),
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
  delete (HTMLElement.prototype as { scrollTo?: unknown }).scrollTo;
});

const tab = (name: string) => screen.getByRole('tab', { name });
const CONTENT = en.builder.leftPanel.contentView;
const DESIGN = en.builder.leftPanel.designView;

async function loaded() {
  await screen.findByDisplayValue('Ada Lovelace');
}

describe('builder editor views', () => {
  it('opens on Content; Design shows the template and formatting instead', async () => {
    renderBuilder();
    await loaded();
    const views = screen.getByRole('tablist', { name: en.builder.leftPanel.editorPanel });
    expect(within(views).getAllByRole('tab')).toHaveLength(2);
    expect(tab(CONTENT)).toHaveAttribute('aria-selected', 'true');
    expect(nameField()).toBeVisible();

    fireEvent.click(tab(DESIGN));
    expect(
      await screen.findByRole('radiogroup', { name: en.builder.formatting.template })
    ).toBeVisible();
    expect(nameField()).not.toBeVisible();

    fireEvent.click(tab(CONTENT));
    expect(nameField()).toBeVisible();
    expect(
      screen.queryByRole('radiogroup', { name: en.builder.formatting.template })
    ).not.toBeInTheDocument();
  });

  it('keeps a half-done edit in the form while Design is open', async () => {
    renderBuilder();
    await loaded();
    fireEvent.click(
      screen.getAllByRole('button', { name: en.builder.sectionHeader.renameSection })[0]
    );
    const rename = screen.getByDisplayValue(en.resume.sections.summary);
    fireEvent.change(rename, { target: { value: 'Profile' } });

    fireEvent.click(tab(DESIGN));
    await screen.findByRole('radiogroup', { name: en.builder.formatting.template });
    fireEvent.click(tab(CONTENT));

    expect(screen.getByDisplayValue('Profile')).toBeVisible();
  });
});

describe('builder Save button', () => {
  it('shows only while there is something to save', async () => {
    renderBuilder();
    await loaded();
    expect(screen.queryByRole('button', { name: en.builder.autoSave.saveNow })).toBeNull();

    typeName('Ada Byron');
    expect(screen.getByRole('button', { name: en.builder.autoSave.saveNow })).toBeEnabled();
  });

  it('hands focus on to Download once a pressed Save is done', async () => {
    renderBuilder();
    await loaded();
    typeName('Ada Byron');
    const save = screen.getByRole('button', { name: en.builder.autoSave.saveNow });
    save.focus();
    fireEvent.click(save);

    await waitFor(() =>
      expect(screen.getByRole('button', { name: en.common.download })).toHaveFocus()
    );
    expect(screen.queryByRole('button', { name: /save/i })).toBeNull();
  });
});

describe('builder preview sections', () => {
  // The editor's field holds the same words, so look only inside the preview.
  const summaryInPreview = async (tab: string) => {
    const panel = await screen.findByRole('tabpanel', { name: tab });
    return (await within(panel).findAllByText(SERVER_RESUME.summary))[0];
  };

  it('a click on a section in the preview opens it in the editor', async () => {
    renderBuilder();
    await loaded();
    fireEvent.click(tab(DESIGN));
    await screen.findByRole('radiogroup', { name: en.builder.formatting.template });

    fireEvent.click(await summaryInPreview(en.builder.previewTabs.resume));

    expect(tab(CONTENT)).toHaveAttribute('aria-selected', 'true');
    const section = document.querySelector('[data-section-id="summary"]');
    const pane = document.getElementById('editor-panel-content')?.parentElement?.parentElement;
    expect(pane).toContainElement(section as HTMLElement);
    expect(scrollTo).toHaveBeenCalledTimes(1);
    // The editor pane scrolls, not the page around it.
    expect(scrollTo.mock.contexts[0]).toBe(pane);
  });

  it('does nothing on the Writing tab, which shows the same preview', async () => {
    renderBuilder();
    await loaded();
    fireEvent.click(tab(DESIGN));
    await screen.findByRole('radiogroup', { name: en.builder.formatting.template });
    fireEvent.click(tab(en.builder.previewTabs.writing));

    fireEvent.click(await summaryInPreview(en.builder.previewTabs.writing));
    fireEvent.click(tab(en.builder.previewTabs.resume));

    expect(await screen.findByRole('tab', { name: DESIGN })).toHaveAttribute(
      'aria-selected',
      'true'
    );
    expect(scrollTo).not.toHaveBeenCalled();
  });
});
