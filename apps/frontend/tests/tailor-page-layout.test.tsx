import React from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import TailorPage from '@/app/(default)/tailor/page';
import { ATSScoreCard } from '@/components/tailor/ats-score-card';
import type { ResumeListItem } from '@/lib/api/resume';
import { clearRun } from '@/lib/tailor/run';
import { writeTailorLength } from '@/lib/utils/tailor-length-settings';

const api = vi.hoisted(() => ({
  list: vi.fn(),
  addToQueue: vi.fn(),
  upload: vi.fn(),
  parse: vi.fn(),
  push: vi.fn(),
  llmConfigured: true,
}));
const router = { push: api.push, back: vi.fn() };
const t = (key: string) => key;
vi.mock('next/navigation', () => ({ useRouter: () => router }));
vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t, locale: 'en' }) }));
vi.mock('@/components/ui/toast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('@/lib/api/resume', () => ({
  addJobToQueue: api.addToQueue,
  parseJobMetadata: api.parse,
  uploadJobDescriptions: api.upload,
  previewImproveResume: vi.fn(),
  confirmImproveResume: vi.fn(),
  fetchResumeList: api.list,
  toPageFitSettings: () => ({}),
}));
vi.mock('@/lib/api/config', () => ({
  fetchPromptConfig: async () => ({ prompt_options: [], default_prompt_id: 'keywords' }),
}));
vi.mock('@/components/common/resume_previewer_context', () => ({
  useResumePreview: () => ({ setImprovedData: vi.fn() }),
}));
vi.mock('@/lib/context/status-cache', () => ({
  useStatusCache: () => ({
    status: { llm_configured: api.llmConfigured },
    isLoading: false,
    incrementJobs: vi.fn(),
    incrementImprovements: vi.fn(),
    incrementResumes: vi.fn(),
  }),
}));

function master(id: string, isDefault: boolean, title: string): ResumeListItem {
  return {
    resume_id: id,
    filename: null,
    is_master: true,
    is_default_master: isDefault,
    parent_id: null,
    processing_status: 'ready',
    created_at: '',
    updated_at: '',
    title,
  };
}

const JOB = 'A software engineer role building useful tools with Python and SQL.';
const PICKER_NAME = /^tailor\.selectResume\b/;

beforeEach(() => {
  vi.clearAllMocks();
  clearRun();
  localStorage.clear();
  api.llmConfigured = true;
  api.list.mockResolvedValue([master('m1', true, 'DevRel')]);
  api.parse.mockResolvedValue({ role: 'Platform Engineer', company: 'Acme', job_req_id: '' });
  // Generate stops after the upload; these tests only read what was sent.
  api.upload.mockRejectedValue(new Error('stop here'));
});

async function renderPage() {
  const view = render(<TailorPage />);
  await act(async () => {});
  return view;
}

const generateButton = () => screen.getByRole('button', { name: 'tailor.generateTailored' });

describe('tailor page: a portrait card on the cross field', () => {
  it('is a full-height card on the crosses, under one compact header row', async () => {
    const { container } = await renderPage();
    const title = screen.getByRole('heading', { level: 1, name: 'tailor.heroTitle' });
    const frame = title.closest('.shadow-sw-lg') as HTMLElement;
    expect(frame).toHaveClass('max-w-[42rem]', 'md:h-full');
    // The field of crosses behind the card, from md up.
    const ground = (container.firstChild as HTMLElement).querySelector(':scope > svg');
    expect(ground).toHaveClass('md:block');
    const header = title.closest('header') as HTMLElement;
    expect(within(header).getByRole('link', { name: 'common.back' })).toHaveAttribute(
      'href',
      '/dashboard'
    );
  });

  it('has no steps strip: there is only this page and the review', async () => {
    await renderPage();
    expect(screen.queryByRole('list', { name: /steps/ })).toBeNull();
  });

  it('runs top to bottom: the job, the options, then the action bar', async () => {
    await renderPage();
    const field = screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' });
    const options = screen.getByRole('region', { name: 'tailor.optionsTitle' });
    const follows = (a: Node, b: Node) =>
      Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
    expect(follows(field, options)).toBe(true);
    expect(follows(options, generateButton())).toBe(true);
    for (const label of [
      'tailor.tailoringLabel',
      'tailor.promptLabel',
      'tailor.length.pageLimitLabel',
      'tailor.length.bulletsLabel',
    ]) {
      expect(within(options).getByText(label)).toBeInTheDocument();
    }
    // One line of help, for the chosen intensity only.
    expect(
      within(options).getByText('tailor.promptOptions.keywords.description')
    ).toBeInTheDocument();
    expect(within(options).queryByText('tailor.length.pageLimitDescription')).toBeNull();
  });

  it('offers intensity on a knob, page limit and bullets as rows of keys', async () => {
    await renderPage();
    const options = screen.getByRole('region', { name: 'tailor.optionsTitle' });
    const row = (name: string) => within(options).getByRole('radiogroup', { name });
    const intensity = within(row('tailor.promptLabel')).getAllByRole('radio');
    expect(intensity.map((key) => key.textContent)).toEqual([
      'tailor.promptOptions.nudge.label',
      'tailor.promptOptions.keywords.label',
      'tailor.promptOptions.full.label',
      'tailor.promptOptions.heavy.label',
    ]);
    // Mildest first: the pointer takes the colour of Keyword enhance, the second of four.
    expect(options.querySelector<HTMLElement>('.knob-pointer')?.dataset.level).toBe('2');
    expect(
      within(row('tailor.promptLabel')).getByRole('radio', { checked: true })
    ).toHaveTextContent('tailor.promptOptions.keywords.label');
    fireEvent.click(intensity[3]);
    expect(within(options).getByText('tailor.promptOptions.heavy.description')).toBeInTheDocument();
    expect(options.querySelector<HTMLElement>('.knob-pointer')?.dataset.level).toBe('4');
    expect(within(row('tailor.length.pageLimitLabel')).getAllByRole('radio')).toHaveLength(4);
    expect(within(row('tailor.length.bulletsLabel')).getAllByRole('radio')).toHaveLength(3);
    expect(within(options).queryByRole('combobox')).toBeNull();
  });

  it('says a page limit is an aim, and says nothing without one', async () => {
    await renderPage();
    const options = screen.getByRole('region', { name: 'tailor.optionsTitle' });
    const limits = within(options).getByRole('radiogroup', {
      name: 'tailor.length.pageLimitLabel',
    });
    fireEvent.click(within(limits).getAllByRole('radio')[0]);
    expect(within(options).getByText('tailor.length.pageLimitNote')).toBeInTheDocument();
    fireEvent.click(within(limits).getByRole('radio', { name: /none/ }));
    expect(within(options).queryByText('tailor.length.pageLimitNote')).toBeNull();
  });

  it('fills role and company from the pasted job, without an AI call', async () => {
    await renderPage();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    // Detection runs after a short debounce: wait for its result, not a fixed time.
    await waitFor(() =>
      expect(screen.getByRole('textbox', { name: 'jobInput.role' })).toHaveValue(
        'Platform Engineer'
      )
    );
    expect(screen.getByRole('textbox', { name: 'jobInput.company' })).toHaveValue('Acme');
    // From the server's heuristics, given the pasted description.
    expect(api.parse).toHaveBeenCalledWith(JOB);
  });

  it('sends a role or company the user typed with Generate, and leaves detected ones out', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    await renderPage();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    await waitFor(() =>
      expect(screen.getByRole('textbox', { name: 'jobInput.role' })).toHaveValue(
        'Platform Engineer'
      )
    );
    fireEvent.change(screen.getByRole('textbox', { name: 'jobInput.company' }), {
      target: { value: 'Acme Bank' },
    });

    await act(async () => {
      fireEvent.click(generateButton());
    });

    expect(api.upload).toHaveBeenCalledWith([JOB], 'm1', {
      role: undefined,
      company: 'Acme Bank',
    });
  });

  it('queues the detected details once detection has caught up with the text', async () => {
    api.addToQueue.mockResolvedValue({});
    await renderPage();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    await waitFor(() =>
      expect(screen.getByRole('textbox', { name: 'jobInput.company' })).toHaveValue('Acme')
    );
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'tailor.addToQueue' }));
    });
    expect(api.addToQueue).toHaveBeenCalledWith(
      'm1',
      JOB,
      undefined,
      'Platform Engineer',
      'Acme',
      undefined,
      'keywords',
      { pageFit: {}, maxPages: 2 },
      []
    );
  });

  it('says which details the user typed when it queues the job', async () => {
    api.addToQueue.mockResolvedValue({});
    await renderPage();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    await waitFor(() =>
      expect(screen.getByRole('textbox', { name: 'jobInput.company' })).toHaveValue('Acme')
    );
    fireEvent.change(screen.getByRole('textbox', { name: 'jobInput.company' }), {
      target: { value: 'Work' },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'tailor.addToQueue' }));
    });
    const sent = api.addToQueue.mock.calls[0];
    expect([sent[3], sent[4], sent[8]]).toEqual(['Platform Engineer', 'Work', ['company']]);
  });

  it('never queues the previous job’s details while detection catches up with new text', async () => {
    api.addToQueue.mockResolvedValue({});
    await renderPage();
    const field = screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' });
    fireEvent.change(field, { target: { value: JOB } });
    await waitFor(() =>
      expect(screen.getByRole('textbox', { name: 'jobInput.company' })).toHaveValue('Acme')
    );
    // A different job, sent before its own details are detected.
    const next = `${JOB} At Globex, a different employer.`;
    fireEvent.change(field, { target: { value: next } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'tailor.addToQueue' }));
    });
    expect(api.addToQueue).toHaveBeenCalledWith(
      'm1',
      next,
      undefined,
      undefined,
      undefined,
      undefined,
      'keywords',
      { pageFit: {}, maxPages: 2 },
      []
    );
  });

  async function queueJob() {
    api.addToQueue.mockResolvedValue({});
    await renderPage();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'tailor.addToQueue' }));
    });
    return api.addToQueue.mock.calls[0][7];
  }

  it('queues the job with the page limit and bullets per role chosen here', async () => {
    writeTailorLength({ maxPages: 1, maxBulletsPerEntry: 3 });
    expect(await queueJob()).toEqual({ maxBulletsPerEntry: 3, pageFit: {}, maxPages: 1 });
  });

  it('queues the job with no length options when no limit or cap is chosen', async () => {
    writeTailorLength({ maxPages: null, maxBulletsPerEntry: null });
    expect(await queueJob()).toEqual({});
  });

  it('leaves out the master row, instead of "Loading" for good, when the list fails', async () => {
    api.list.mockRejectedValue(new Error('offline'));
    localStorage.setItem('master_resume_id', 'm1');
    await renderPage();
    expect(screen.queryByText('common.loading')).toBeNull();
    expect(screen.queryByText('tailor.tailoringLabel')).toBeNull();
  });

  it('says why Generate is grey, beside it', async () => {
    await renderPage();
    expect(generateButton()).toBeDisabled();
    expect(screen.getByText('tailor.blocked.noJob')).toBeInTheDocument();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    expect(screen.queryByText('tailor.blocked.noJob')).toBeNull();
  });

  it('hands the job to the queue, then clears the field for the next one', async () => {
    api.addToQueue.mockResolvedValue({});
    await renderPage();
    const field = screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' });
    fireEvent.change(field, { target: { value: JOB } });

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'tailor.addToQueue' }));
    });

    expect(api.addToQueue).toHaveBeenCalledWith(
      'm1',
      JOB,
      undefined,
      undefined,
      undefined,
      undefined,
      'keywords',
      { pageFit: {}, maxPages: 2 },
      []
    );
    expect(field).toHaveValue('');
  });

  it('keeps the 50-character rule for the queue too', async () => {
    await renderPage();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: 'Too short' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'tailor.addToQueue' }));
    expect(api.addToQueue).not.toHaveBeenCalled();
    expect(screen.getByText('tailor.errors.jobDescriptionTooShort')).toBeInTheDocument();
  });

  it('offers the tailoring queue from the header as a link, not a nested button', async () => {
    await renderPage();
    const link = screen.getByRole('link', { name: 'nav.queue' });
    expect(link).toHaveAttribute('href', '/queue');
    expect(link.querySelector('button')).toBeNull();
  });

  it('names the single master resume being tailored', async () => {
    await renderPage();
    const line = screen.getByText('tailor.tailoringLabel').parentElement as HTMLElement;
    expect(within(line).getByText('DevRel')).toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: PICKER_NAME })).toBeNull();
  });

  it('uses the picker instead of a name line when there are several masters', async () => {
    api.list.mockResolvedValue([master('m1', false, 'DevRel'), master('m2', true, 'SWE')]);
    await renderPage();
    expect(screen.getByRole('combobox', { name: PICKER_NAME })).toHaveTextContent('SWE');
    expect(screen.queryByText('tailor.tailoringLabel')).toBeNull();
  });

  it('says the master is still loading while Generate waits for it', async () => {
    api.list.mockReturnValue(new Promise(() => {}));
    await renderPage();
    const line = screen.getByText('tailor.tailoringLabel').parentElement as HTMLElement;
    expect(within(line).getByText('common.loading')).toBeInTheDocument();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    expect(generateButton()).toBeDisabled();
  });

  it('describes what to paste under the job description field', async () => {
    await renderPage();
    const field = screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' });
    expect(field).toHaveAccessibleDescription('tailor.jobDescriptionHint');
    expect(screen.getByText('tailor.jobDescriptionHint')).toBeInTheDocument();
    // The counter stays on the field.
    expect(screen.getByText('tailor.charactersCount')).toBeInTheDocument();
  });
});

describe('tailor page: Generate enablement is unchanged', () => {
  it('is disabled while the job description is empty or blank, enabled once filled', async () => {
    await renderPage();
    expect(generateButton()).toBeDisabled();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: '   \n ' },
    });
    expect(generateButton()).toBeDisabled();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    expect(generateButton()).toBeEnabled();
  });

  it('stays enabled for a short description (the 50-character rule runs on click)', async () => {
    await renderPage();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: 'Too short' },
    });
    expect(generateButton()).toBeEnabled();
    fireEvent.click(generateButton());
    expect(screen.getByText('tailor.errors.jobDescriptionTooShort')).toBeInTheDocument();
  });

  it('is disabled and says why when no LLM is configured', async () => {
    api.llmConfigured = false;
    await renderPage();
    fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
      target: { value: JOB },
    });
    expect(screen.getByRole('button', { name: 'tailor.configureApiKeyFirst' })).toBeDisabled();
  });
});

describe('ATS score card', () => {
  it('uses the nested shadow inside the page frame', () => {
    render(
      <ATSScoreCard
        atsScore={{
          overall_score: 72.5,
          sub_scores: { keyword_match: 70, skills_coverage: 80, section_completeness: 65 },
          missing_keywords: [],
          injectable_keywords: [],
          recommendations: [],
        }}
      />
    );
    const card = screen.getByRole('region', { name: 'tailor.atsScore.title' });
    expect(card.className).toContain('shadow-sw-nested');
    expect(card.className).not.toContain('shadow-sw-default');
  });
});
