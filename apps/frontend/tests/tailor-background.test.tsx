import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import TailorPage from '@/app/(default)/tailor/page';
import { changeUnitKeys } from '@/lib/tailor/change-units';
import { clearRun } from '@/lib/tailor/run';
import type { Progress } from '@/lib/api/progress';

const api = vi.hoisted(() => ({
  upload: vi.fn(),
  preview: vi.fn(),
  confirm: vi.fn(),
  keywords: vi.fn(),
  push: vi.fn(),
  jobs: vi.fn(),
  follow: vi.fn(),
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn(), dismiss: vi.fn() },
}));
const router = { push: api.push };
const t = (key: string, params?: Record<string, unknown>) =>
  params ? `${key} ${JSON.stringify(params)}` : key;
vi.mock('next/navigation', () => ({ useRouter: () => router }));
vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t }) }));
vi.mock('@/components/ui/toast', () => ({ toast: api.toast }));
vi.mock('@/lib/api/progress', () => ({ newProgressId: () => 'run-1', followProgress: api.follow }));
vi.mock('@/lib/api/resume', () => ({
  uploadJobDescriptions: api.upload,
  previewImproveResume: api.preview,
  confirmImproveResume: api.confirm,
  applyKeywords: api.keywords,
  fetchResumeList: async () => [
    { resume_id: 'master', is_master: true, is_default_master: true, processing_status: 'ready' },
  ],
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
    status: { llm_configured: true },
    isLoading: false,
    incrementJobs: api.jobs,
    incrementImprovements: vi.fn(),
    incrementResumes: vi.fn(),
  }),
}));
vi.mock('@/components/tailor/ats-score-card', () => ({ ATSScoreCard: () => null }));
vi.mock('@/components/tailor/keyword-forcing-panel', () => ({
  MAX_FORCED_KEYWORDS: 10,
  KeywordForcingPanel: ({
    onApply,
  }: {
    onApply: (keywords: { keyword: string; attested: boolean }[], addToMaster: boolean) => void;
  }) => (
    <button onClick={() => onApply([{ keyword: 'Kafka', attested: true }], true)}>Add Kafka</button>
  ),
}));
vi.mock('@/components/tailor/diff-preview-modal', () => ({
  DiffPreviewModal: ({
    onConfirm,
    onClose,
    saving,
    keywordPanel,
    initialUndone,
    onUndoneChange,
  }: {
    onConfirm: (r: unknown[]) => void;
    onClose: () => void;
    saving?: Progress | null;
    keywordPanel?: React.ReactNode;
    initialUndone?: readonly string[];
    onUndoneChange?: (undone: string[]) => void;
  }) => (
    <div role="dialog" aria-label="review">
      {keywordPanel}
      <p>undone: {initialUndone?.join(' ') || 'none'}</p>
      <button onClick={() => onUndoneChange?.(['summary line'])}>Undo summary</button>
      <button onClick={() => onUndoneChange?.(UNDONE)}>Undo two</button>
      <button onClick={() => onConfirm([])}>Accept</button>
      <button onClick={onClose}>Close</button>
      <output>{saving?.details.map((d) => `${d.key}:${d.state}`).join(' ')}</output>
    </div>
  ),
}));

const JOB = 'A software engineer role building useful tools with Python and SQL.';
const change = (text: string) => ({
  field_path: 'summary',
  field_type: 'summary',
  change_type: 'modified',
  original_value: 'old',
  new_value: text,
  confidence: 'medium',
});
/** Two undone changes, by unit key: the first is still in the preview after keywords. */
const CHANGES = [change('kept after keywords'), change('gone after keywords')];
const UNDONE = changeUnitKeys(CHANGES as never);
const preview = {
  request_id: 'r',
  data: {
    job_id: 'job',
    preview_id: 'preview',
    resume_id: null,
    resume_preview: { personalInfo: { name: 'Ada' } },
    improvements: [],
    diff_summary: { total_changes: 1 },
    detailed_changes: [],
  },
};
let finish: (value: typeof preview) => void;
let fail: (error: Error) => void;
let report: (progress: Progress) => void;
const stopFollowing = vi.fn();

beforeEach(() => {
  vi.clearAllMocks();
  clearRun();
  localStorage.clear();
  api.upload.mockResolvedValue('job');
  api.preview.mockReturnValue(
    new Promise((resolve, reject) => {
      finish = resolve;
      fail = reject;
    })
  );
  api.follow.mockImplementation((_id: string, onUpdate: typeof report) => {
    report = onUpdate;
    return stopFollowing;
  });
});

async function openPage() {
  const view = render(<TailorPage />);
  await act(async () => {});
  return view;
}
async function start() {
  const view = await openPage();
  fireEvent.change(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' }), {
    target: { value: JOB },
  });
  await act(async () => screen.getByRole('button', { name: 'tailor.generateTailored' }).click());
  return view;
}
const review = () => screen.queryByRole('dialog', { name: 'review' });

describe('a tailoring run and leaving the page', () => {
  it('folds the job away while it runs, and shows the live findings', async () => {
    await start();
    expect(screen.queryByRole('textbox', { name: 'tailor.pasteJobDescription' })).toBeNull();
    act(() =>
      report({
        stage: 'select_bullets',
        details: [{ key: 'bullets_kept', count: 14, total: 22 }],
        seenAt: {},
      })
    );
    expect(
      screen.getByText('progress.details.bullets_kept {"count":14,"total":22}')
    ).toBeInTheDocument();
    await act(async () => finish(preview));
    expect(review()).toBeInTheDocument();
    expect(api.toast.success).not.toHaveBeenCalled();
  });

  it('keeps running in the background and says when the review is ready', async () => {
    const view = await start();
    fireEvent.click(screen.getByRole('button', { name: 'progress.background.button' }));
    expect(api.push).toHaveBeenCalledWith('/dashboard');
    expect(api.toast.info).toHaveBeenCalledTimes(1);
    view.unmount();
    expect(stopFollowing).not.toHaveBeenCalled();

    await act(async () => finish(preview));
    expect(api.toast.success).toHaveBeenCalledTimes(1);
    const { action } = api.toast.success.mock.calls[0][1];
    action.onClick();
    expect(api.push).toHaveBeenLastCalledWith('/tailor');

    // Back on the page: the review opens with nothing generated again.
    await openPage();
    expect(review()).toBeInTheDocument();
    expect(api.preview).toHaveBeenCalledTimes(1);
    expect(api.toast.dismiss).toHaveBeenCalled();
  });

  it('still says the review is ready when the run ends before the page has closed', async () => {
    await start();
    fireEvent.click(screen.getByRole('button', { name: 'progress.background.button' }));
    // The dashboard has not replaced this page yet.
    await act(async () => finish(preview));
    expect(api.toast.success).toHaveBeenCalledTimes(1);
  });

  it('saves the keywords worked in before leaving, after coming back', async () => {
    const score = { overall_score: 60, missing_keywords: ['Kafka'], injectable_keywords: [] };
    const scored = { ...preview, data: { ...preview.data, ats_score: score } };
    const withKafka = {
      request_id: 'r2',
      data: {
        ...scored.data,
        preview_id: 'preview with Kafka',
        forced_keywords: ['Kafka'],
        keyword_placements: [{ keyword: 'Kafka', paths: ['additional.technicalSkills'] }],
      },
    };
    api.keywords.mockResolvedValue(withKafka);
    api.confirm.mockReturnValue(new Promise(() => undefined));
    const view = await start();
    await act(async () => finish(scored as never));
    await act(async () => screen.getByRole('button', { name: 'Add Kafka' }).click());
    view.unmount();

    await openPage();
    fireEvent.click(screen.getByRole('button', { name: 'Accept' }));
    expect(api.confirm.mock.calls[0][0]).toMatchObject({
      preview_id: 'preview with Kafka',
      forced_keywords: ['Kafka'],
      master_skills_to_add: ['Kafka'],
    });
  });

  it('opens the review with the changes undone before leaving still undone', async () => {
    const view = await start();
    await act(async () => finish(preview));
    expect(screen.getByText('undone: none')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Undo summary' }));
    view.unmount();

    await openPage();
    expect(screen.getByText('undone: summary line')).toBeInTheDocument();
  });

  it('forgets an undone change that working keywords in removed', async () => {
    const score = { overall_score: 60, missing_keywords: ['Kafka'], injectable_keywords: [] };
    const scored = { ...preview, data: { ...preview.data, ats_score: score } };
    api.keywords.mockResolvedValue({
      request_id: 'r2',
      data: { ...scored.data, preview_id: 'with Kafka', detailed_changes: [CHANGES[0]] },
    });
    const view = await start();
    await act(async () => finish(scored as never));
    fireEvent.click(screen.getByRole('button', { name: 'Undo two' }));
    await act(async () => screen.getByRole('button', { name: 'Add Kafka' }).click());
    view.unmount();

    await openPage();
    expect(screen.getByText(`undone: ${UNDONE[0]}`)).toBeInTheDocument();
  });

  it('shows the same run on coming back before it ends, however the page was left', async () => {
    const view = await start();
    view.unmount();
    await openPage();
    expect(screen.getByRole('region', { name: 'progress.title' })).toBeInTheDocument();
    await act(async () => finish(preview));
    expect(review()).toBeInTheDocument();
    expect(api.toast.success).not.toHaveBeenCalled();
  });

  it('says so when a run left behind fails, and keeps the pasted job', async () => {
    const view = await start();
    view.unmount();
    const logged = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    await act(async () => fail(new Error('Preview offline')));
    logged.mockRestore();
    expect(api.toast.error).toHaveBeenCalledTimes(1);
    await openPage();
    expect(screen.getByRole('textbox', { name: 'tailor.pasteJobDescription' })).toHaveValue(JOB);
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'tailor.generateTailored' })).toBeEnabled();
  });

  it('does not bring a closed review back', async () => {
    const view = await start();
    await act(async () => finish(preview));
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    view.unmount();
    await openPage();
    expect(review()).toBeNull();
  });
});

describe('saving an accepted resume', () => {
  it('shows the extras as they are written, and tells which ones failed', async () => {
    let save!: (value: unknown) => void;
    api.confirm.mockReturnValue(new Promise((resolve) => (save = resolve)));
    await start();
    await act(async () => finish(preview));
    fireEvent.click(screen.getByRole('button', { name: 'Accept' }));
    expect(api.confirm.mock.calls[0][0].progress_id).toBe('run-1');
    act(() =>
      report({
        stage: 'write_extras',
        details: [{ key: 'cover_letter', state: 'running' }],
        seenAt: {},
      })
    );
    expect(screen.getByRole('status')).toHaveTextContent('cover_letter:running');

    await act(async () =>
      save({
        request_id: 'c',
        data: {
          job_id: 'job',
          resume_id: 'tailored',
          warnings: ['OUTREACH_FAILED: Outreach generation failed', 'Something else'],
        },
      })
    );
    expect(api.push).toHaveBeenLastCalledWith('/resumes/tailored');
    expect(api.toast.warning).toHaveBeenCalledTimes(1);
    expect(api.toast.warning.mock.calls[0][0]).toContain('progress.details.outreach');
    expect(api.toast.warning.mock.calls[0][0]).not.toContain('Something else');
  });

  it('stays quiet when every extra was written', async () => {
    api.confirm.mockResolvedValue({ data: { job_id: 'job', resume_id: 'tailored' } });
    await start();
    await act(async () => finish(preview));
    await act(async () => screen.getByRole('button', { name: 'Accept' }).click());
    expect(api.toast.warning).not.toHaveBeenCalled();
  });
});
