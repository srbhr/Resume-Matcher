import React from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import QueuePage from '@/app/(default)/queue/page';
import { QueueItemInProgressError, type QueueItem } from '@/lib/api/resume';
import { DEFAULT_TEMPLATE_SETTINGS } from '@/lib/types/template-settings';
import { readTailorLength, writeTailorLength } from '@/lib/utils/tailor-length-settings';

const listResumes = vi.fn();
const fetchQueue = vi.fn();
const addJob = vi.fn();
const removeItem = vi.fn();
const clearItems = vi.fn();
const retryItem = vi.fn();
const parseMetadata = vi.fn();

const translate = (key: string, params?: Record<string, string | number>) =>
  params ? `${key}:${Object.values(params).join(',')}` : key;

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: translate, locale: 'en' }) }));
const systemStatus = vi.hoisted(() => ({ loading: false }));
vi.mock('@/lib/context/status-cache', () => ({
  useStatusCache: () => ({
    status: systemStatus.loading ? null : { llm_configured: true },
    isLoading: systemStatus.loading,
    incrementJobs: vi.fn(),
  }),
}));
vi.mock('@/lib/api/config', () => ({
  fetchPromptConfig: vi.fn().mockResolvedValue({
    default_prompt_id: 'keywords',
    prompt_options: [{ id: 'keywords' }, { id: 'nudge' }],
  }),
}));
const followProgress = vi.hoisted(() => vi.fn(() => () => undefined));
vi.mock('@/lib/api/progress', () => ({ followProgress }));
vi.mock('@/lib/api/resume', () => ({
  fetchResumeList: (...args: unknown[]) => listResumes(...args),
  fetchJobQueue: (...args: unknown[]) => fetchQueue(...args),
  addJobToQueue: (...args: unknown[]) => addJob(...args),
  deleteQueueItem: (...args: unknown[]) => removeItem(...args),
  clearQueueItems: (...args: unknown[]) => clearItems(...args),
  retryQueueItem: (...args: unknown[]) => retryItem(...args),
  parseJobMetadata: (...args: unknown[]) => parseMetadata(...args),
  toPageFitSettings: (settings: { template: string; pageSize: string }) => ({
    template: settings.template,
    pageSize: settings.pageSize,
  }),
  QueueItemInProgressError: class QueueItemInProgressError extends Error {},
}));

const JOB_DESCRIPTION =
  'Job Title: Staff Engineer\nCompany: Acme\nBuild payment systems with Python and Postgres.';

const item = (id: string, status: QueueItem['status'], extra: Partial<QueueItem> = {}) =>
  ({
    item_id: id,
    resume_id: 'm1',
    job_description_snippet: `${id} snippet`,
    role: `${id} role`,
    company: 'Acme',
    job_req_id: '',
    status,
    tailored_resume_id: null,
    title: null,
    job_id: null,
    error: null,
    rate_limit_seconds: 5,
    created_at: '2026-10-01T10:00:00Z',
    updated_at: '2026-10-01T10:00:00Z',
    ...extra,
  }) satisfies QueueItem;

beforeEach(() => {
  vi.clearAllMocks();
  // Drop queued one-off results a failed test may leave behind.
  for (const fn of [
    listResumes,
    fetchQueue,
    addJob,
    removeItem,
    clearItems,
    retryItem,
    parseMetadata,
  ]) {
    fn.mockReset();
  }
  // A test that reports progress must not leave its reporter for the next one.
  followProgress.mockReset().mockImplementation(() => () => undefined);
  localStorage.clear();
  systemStatus.loading = false;
  listResumes.mockResolvedValue([
    {
      resume_id: 'm1',
      title: 'Backend track',
      filename: 'cv.pdf',
      is_master: true,
      is_default_master: true,
      processing_status: 'ready',
      created_at: '2026-01-01',
      updated_at: '2026-01-01',
      parent_id: null,
    },
  ]);
  fetchQueue.mockResolvedValue([]);
  parseMetadata.mockResolvedValue({ role: '', company: '', job_req_id: '' });
});

describe('queue page', () => {
  it('shows each item with a translated status, its failure and a link to the result', async () => {
    fetchQueue.mockResolvedValue([
      item('done', 'completed', { tailored_resume_id: 't1', title: 'Staff @ Acme' }),
      item('broken', 'failed', { error: 'timeout' }),
      item('odd', 'failed', { error: 'something unexpected' }),
    ]);
    render(<QueuePage />);

    const done = (await screen.findByText('Staff @ Acme')).closest('li')!;
    expect(within(done).getByText('queue.status.completed')).toBeTruthy();
    expect(
      within(done).getByRole('link', { name: 'queue.monitor.viewResume' }).getAttribute('href')
    ).toBe('/resumes/t1');
    const broken = screen.getByText('broken role').closest('li')!;
    expect(within(broken).getByText('queue.errors.item.timeout')).toBeTruthy();
    const odd = screen.getByText('odd role').closest('li')!;
    expect(within(odd).getByText('queue.errors.item.failed')).toBeTruthy();
  });

  it('says which details the user typed when it queues the job', async () => {
    parseMetadata.mockResolvedValue({ role: 'Staff Engineer', company: 'Acme', job_req_id: '' });
    addJob.mockResolvedValue(item('new', 'pending'));
    render(<QueuePage />);
    await screen.findByText(/Backend track/);
    fireEvent.change(screen.getByLabelText('queue.form.jobDescriptionLabel'), {
      target: { value: JOB_DESCRIPTION },
    });
    await waitFor(() =>
      expect((screen.getByLabelText('jobInput.role') as HTMLInputElement).value).toBe(
        'Staff Engineer'
      )
    );
    // Retyped to what was detected: still the user's.
    fireEvent.change(screen.getByLabelText('jobInput.company'), { target: { value: 'Acme B' } });
    fireEvent.change(screen.getByLabelText('jobInput.company'), { target: { value: 'Acme' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'queue.form.submit' }));
    });

    const sent = addJob.mock.calls[0];
    expect([sent[3], sent[4], sent[8]]).toEqual(['Staff Engineer', 'Acme', ['company']]);
  });

  it('fills detected details and queues the job with the chosen settings', async () => {
    parseMetadata.mockResolvedValue({ role: 'Staff Engineer', company: 'Acme', job_req_id: '' });
    addJob.mockResolvedValue(item('new', 'pending'));
    render(<QueuePage />);
    await screen.findByText(/Backend track/);

    fireEvent.change(screen.getByLabelText('queue.form.jobDescriptionLabel'), {
      target: { value: JOB_DESCRIPTION },
    });
    await waitFor(() =>
      expect((screen.getByLabelText('jobInput.role') as HTMLInputElement).value).toBe(
        'Staff Engineer'
      )
    );
    expect(parseMetadata).toHaveBeenCalledWith(JOB_DESCRIPTION);
    fireEvent.change(screen.getByLabelText('jobInput.jobId'), {
      target: { value: 'REQ-1' },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'queue.form.submit' }));
    });

    expect(addJob).toHaveBeenCalledWith(
      'm1',
      JOB_DESCRIPTION,
      5,
      'Staff Engineer',
      'Acme',
      'REQ-1',
      'keywords',
      { pageFit: { template: 'swiss-single', pageSize: 'A4' }, maxPages: 2 },
      // Both were detected, so neither is sent as the user's.
      []
    );
    expect(await screen.findByText('queue.form.added')).toBeTruthy();
    expect(screen.getByText('new role')).toBeTruthy();
    expect(
      (screen.getByLabelText('queue.form.jobDescriptionLabel') as HTMLTextAreaElement).value
    ).toBe('');
  });

  it('puts focus back in the description after adding, for the next posting', async () => {
    addJob.mockResolvedValue(item('new', 'pending'));
    render(<QueuePage />);
    await screen.findByText(/Backend track/);
    const field = screen.getByLabelText('queue.form.jobDescriptionLabel');
    fireEvent.change(field, { target: { value: JOB_DESCRIPTION } });
    const submit = screen.getByRole('button', { name: 'queue.form.submit' });
    submit.focus();

    await act(async () => {
      fireEvent.click(submit);
    });

    await screen.findByText('queue.form.added');
    expect(field).not.toBeDisabled();
    expect(field).toHaveFocus();
  });

  it('says the master resumes did not load, instead of "no master" and an empty queue', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    listResumes.mockRejectedValue(new Error('offline'));
    render(<QueuePage />);

    expect(await screen.findByText('queue.errors.resumesLoadFailed')).toBeInTheDocument();
  });

  it('refuses a description too short to tailor without calling the API', async () => {
    render(<QueuePage />);
    await screen.findByText(/Backend track/);
    fireEvent.change(screen.getByLabelText('queue.form.jobDescriptionLabel'), {
      target: { value: 'Too short' },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'queue.form.submit' }));
    });
    expect(screen.getByText('tailor.errors.jobDescriptionTooShort')).toBeTruthy();
    expect(addJob).not.toHaveBeenCalled();
  });
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe('queue reads', () => {
  it('waits for the master resume before the first read', async () => {
    const masters = deferred<unknown[]>();
    listResumes.mockReturnValue(masters.promise);
    render(<QueuePage />);
    await act(async () => {});
    expect(fetchQueue).not.toHaveBeenCalled();

    await act(async () =>
      masters.resolve([
        {
          resume_id: 'm1',
          title: 'Backend track',
          is_master: true,
          is_default_master: true,
          processing_status: 'ready',
        },
      ])
    );
    await waitFor(() => expect(fetchQueue).toHaveBeenCalled());
    expect(fetchQueue.mock.calls.every(([resumeId]) => resumeId === 'm1')).toBe(true);
  });

  it('ignores a read that a newer read superseded', async () => {
    const slow = deferred<QueueItem[]>();
    fetchQueue
      .mockReturnValueOnce(slow.promise)
      .mockResolvedValueOnce([item('fresh', 'completed')]);
    render(<QueuePage />);
    await waitFor(() => expect(fetchQueue).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'queue.monitor.refresh' }));
    expect(await screen.findByText('fresh role')).toBeTruthy();
    await act(async () => slow.resolve([item('stale', 'completed')]));

    expect(screen.queryByText('stale role')).toBeNull();
    expect(screen.getByText('fresh role')).toBeTruthy();
  });

  it('does not restore an item deleted while an older read was in flight', async () => {
    fetchQueue.mockResolvedValueOnce([item('a', 'completed'), item('b', 'completed')]);
    render(<QueuePage />);
    const row = (await screen.findByText('a role')).closest('li')!;

    const inFlight = deferred<QueueItem[]>();
    fetchQueue.mockReturnValueOnce(inFlight.promise);
    fireEvent.click(screen.getByRole('button', { name: 'queue.monitor.refresh' }));
    removeItem.mockResolvedValue(undefined);
    await act(async () => {
      fireEvent.click(within(row).getByRole('button', { name: 'queue.monitor.remove' }));
    });
    expect(screen.queryByText('a role')).toBeNull();

    await act(async () => inFlight.resolve([item('a', 'completed'), item('b', 'completed')]));
    expect(screen.queryByText('a role')).toBeNull();
    expect(screen.getByText('b role')).toBeTruthy();
  });
});

const masterRow = (id: string, title: string, isDefault = false) => ({
  resume_id: id,
  title,
  filename: `${id}.pdf`,
  is_master: true,
  is_default_master: isDefault,
  processing_status: 'ready',
  created_at: '2026-01-01',
  updated_at: '2026-01-01',
  parent_id: null,
});

/** Master, intensity and cooldown are folded behind "Change"; open them once. */
const openSettings = () => {
  const change = screen.queryByRole('button', { name: 'tailor.changeOptions' });
  if (change?.getAttribute('aria-expanded') === 'false') fireEvent.click(change);
};

const chooseMaster = (title: string) => {
  openSettings();
  fireEvent.click(screen.getByRole('combobox', { name: /tailor\.selectResume/ }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp(title) }));
};

describe('without a master resume', () => {
  it.each([
    ['has none', () => listResumes.mockResolvedValue([])],
    ['cannot be loaded', () => listResumes.mockRejectedValue(new Error('offline'))],
  ])('never reads or clears the unfiltered queue when the resume list %s', async (_, setup) => {
    setup();
    vi.spyOn(console, 'error').mockImplementation(() => {});
    render(<QueuePage />);

    expect(await screen.findByText('queue.monitor.emptyTitle')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'queue.monitor.refresh' }));
    await act(async () => {});

    expect(fetchQueue).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: 'queue.monitor.clearAll' })).toBeNull();
    expect(clearItems).not.toHaveBeenCalled();
  });
});

describe('switching master resumes', () => {
  beforeEach(() => {
    listResumes.mockResolvedValue([
      masterRow('m1', 'Backend track', true),
      masterRow('m2', 'Design track'),
    ]);
  });

  it('drops the previous master rows at once instead of leaving them actionable', async () => {
    const second = deferred<QueueItem[]>();
    fetchQueue.mockImplementation((id: string) =>
      id === 'm1' ? Promise.resolve([item('first', 'completed')]) : second.promise
    );
    render(<QueuePage />);
    await screen.findByText('first role');

    chooseMaster('Design track');

    expect(screen.queryByText('first role')).toBeNull();
    expect(screen.queryByRole('button', { name: 'queue.monitor.clearAll' })).toBeNull();
    expect(screen.getByText('common.loading')).toBeTruthy();
    expect(fetchQueue).toHaveBeenLastCalledWith('m2');
    await act(async () => second.resolve([item('second', 'completed')]));
    expect(screen.getByText('second role')).toBeTruthy();
  });

  it('ignores a read for the previous master that lands after the switch', async () => {
    const slow = deferred<QueueItem[]>();
    fetchQueue.mockImplementation((id: string) =>
      id === 'm1' ? slow.promise : Promise.resolve([item('second', 'completed')])
    );
    render(<QueuePage />);
    await waitFor(() => expect(fetchQueue).toHaveBeenCalledWith('m1'));

    chooseMaster('Design track');
    expect(await screen.findByText('second role')).toBeTruthy();
    await act(async () => slow.resolve([item('stale', 'completed')]));

    expect(screen.queryByText('stale role')).toBeNull();
    expect(screen.getByText('second role')).toBeTruthy();
  });

  it('keeps the new master rows when a clear for the previous one finishes late', async () => {
    const cleared = deferred<void>();
    clearItems.mockReturnValue(cleared.promise);
    fetchQueue.mockImplementation((id: string) =>
      Promise.resolve([item(id === 'm1' ? 'first' : 'second', 'completed')])
    );
    render(<QueuePage />);
    await screen.findByText('first role');

    fireEvent.click(screen.getByRole('button', { name: 'queue.monitor.clearAll' }));
    chooseMaster('Design track');
    expect(await screen.findByText('second role')).toBeTruthy();
    await act(async () => cleared.resolve());

    expect(clearItems).toHaveBeenCalledWith('m1');
    expect(screen.getByText('second role')).toBeTruthy();
  });
});

describe('queue list states', () => {
  it('shows loading, not "empty", while the first read is pending', async () => {
    const first = deferred<QueueItem[]>();
    fetchQueue.mockReturnValueOnce(first.promise);
    render(<QueuePage />);
    await waitFor(() => expect(fetchQueue).toHaveBeenCalled());
    expect(screen.getByText('common.loading')).toBeTruthy();
    expect(screen.queryByText('queue.monitor.emptyTitle')).toBeNull();

    await act(async () => first.resolve([]));
    expect(screen.getByText('queue.monitor.emptyTitle')).toBeTruthy();
  });

  it('reports a failed read instead of an empty queue, and retries', async () => {
    fetchQueue
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce([item('back', 'completed')]);
    render(<QueuePage />);

    expect(await screen.findByText('queue.errors.loadFailed')).toBeTruthy();
    expect(screen.queryByText('queue.monitor.emptyTitle')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'common.retry' }));
    expect(await screen.findByText('back role')).toBeTruthy();
    expect(screen.queryByText('queue.errors.loadFailed')).toBeNull();
  });
});

describe('queue polling', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  const flush = () => act(async () => {});
  const advance = (ms: number) =>
    act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });

  it('polls on one steady interval while items are active and stops when none are', async () => {
    vi.useFakeTimers();
    // Reads that take a second: re-creating the interval per snapshot would delay each tick.
    const slowRead = (items: QueueItem[]) => () =>
      new Promise<QueueItem[]>((resolve) => setTimeout(() => resolve(items), 1000));
    fetchQueue
      .mockResolvedValueOnce([item('a', 'pending')])
      .mockImplementationOnce(slowRead([item('a', 'processing')]))
      .mockImplementationOnce(slowRead([item('a', 'processing')]))
      .mockImplementation(slowRead([item('a', 'completed')]));
    render(<QueuePage />);
    await flush();
    await flush();
    expect(fetchQueue).toHaveBeenCalledTimes(1);

    // Each read lands a second after its tick; the next tick stays 2.5s after the last.
    await advance(2500);
    expect(fetchQueue).toHaveBeenCalledTimes(2);
    await advance(1000);
    await advance(1500);
    expect(fetchQueue).toHaveBeenCalledTimes(3);
    await advance(1000);
    await advance(1500);
    expect(fetchQueue).toHaveBeenCalledTimes(4);
    await advance(1000); // the completed snapshot lands
    await advance(25_000);
    expect(fetchQueue).toHaveBeenCalledTimes(4);
  });

  it('stops polling after a failed read until the user retries', async () => {
    vi.useFakeTimers();
    fetchQueue
      .mockResolvedValueOnce([item('a', 'processing')])
      .mockRejectedValueOnce(new TypeError('Failed to fetch'));
    render(<QueuePage />);
    await flush();
    await flush();
    await advance(2500);
    expect(fetchQueue).toHaveBeenCalledTimes(2);
    expect(screen.getByText('queue.errors.loadFailed')).toBeTruthy();

    await advance(60_000);
    expect(fetchQueue).toHaveBeenCalledTimes(2);
  });
});

it('shows how far the running job is, and follows no other', async () => {
  followProgress.mockImplementation(((_id: string, onUpdate: (progress: unknown) => void) => {
    onUpdate({ stage: 'refine_resume', details: [], seenAt: {} });
    return () => undefined;
  }) as never);
  fetchQueue.mockResolvedValue([item('a', 'processing'), item('b', 'pending')]);
  render(<QueuePage />);
  const row = (await screen.findByText('a role')).closest('li')!;
  expect(await within(row).findByText('progress.steps.write')).toBeTruthy();
  // No length options: the job chooses no bullets, so that step is not counted.
  expect(within(row).getByText('progress.count:2,4')).toBeTruthy();
  expect(followProgress.mock.calls.map(([id]: unknown[]) => id)).toEqual(['a']);
});

it('counts the bullet step for a job queued with length options', async () => {
  followProgress.mockImplementation(((_id: string, onUpdate: (progress: unknown) => void) => {
    onUpdate({ stage: 'select_bullets', details: [], seenAt: {} });
    return () => undefined;
  }) as never);
  fetchQueue.mockResolvedValue([item('a', 'processing', { selects_bullets: true })]);
  render(<QueuePage />);
  const row = (await screen.findByText('a role')).closest('li')!;
  expect(await within(row).findByText('progress.steps.choose')).toBeTruthy();
  expect(within(row).getByText('progress.count:2,5')).toBeTruthy();
});

describe('queue actions', () => {
  it('explains a failed delete and keeps the item', async () => {
    fetchQueue.mockResolvedValue([item('a', 'failed')]);
    removeItem.mockRejectedValue(new Error('Failed to delete queue item (500)'));
    render(<QueuePage />);
    const row = (await screen.findByText('a role')).closest('li')!;
    await act(async () => {
      fireEvent.click(within(row).getByRole('button', { name: 'queue.monitor.remove' }));
    });
    expect(screen.getByText('queue.errors.deleteFailed')).toBeTruthy();
    expect(screen.getByText('a role')).toBeTruthy();
  });

  it('says when the job started tailoring and refreshes its row', async () => {
    fetchQueue
      .mockResolvedValueOnce([item('a', 'pending')])
      .mockResolvedValue([item('a', 'processing')]);
    removeItem.mockRejectedValue(new QueueItemInProgressError('busy'));
    render(<QueuePage />);
    const row = (await screen.findByText('a role')).closest('li')!;
    await act(async () => {
      fireEvent.click(within(row).getByRole('button', { name: 'queue.monitor.remove' }));
    });
    expect(screen.getByText('queue.errors.deleteInProgress')).toBeTruthy();
    // The row's own status, not the count strip's label of the same name.
    await waitFor(() =>
      expect(
        within(screen.getByText('a role').closest('li')!).getByText('queue.status.processing')
      ).toBeTruthy()
    );
  });

  it('explains a failed clear and keeps the list', async () => {
    fetchQueue.mockResolvedValue([item('a', 'completed')]);
    clearItems.mockRejectedValue(new Error('Failed to clear queue (500)'));
    render(<QueuePage />);
    await screen.findByText('a role');
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'queue.monitor.clearCompleted' }));
    });
    expect(screen.getByText('queue.errors.clearFailed')).toBeTruthy();
    expect(screen.getByText('a role')).toBeTruthy();
  });
});

describe('a failed job', () => {
  it.each([
    'model_output',
    'model_unreachable',
    'model_auth',
    'model_rate_limited',
    'model_rejected',
    'model_setup',
  ])('says why the model failed (%s), in the words the upload page uses', async (code) => {
    fetchQueue.mockResolvedValue([item('a', 'failed', { error: code })]);
    render(<QueuePage />);
    const row = (await screen.findByText('a role')).closest('li')!;
    expect(within(row).getByText(`processingErrors.${code}`)).toBeTruthy();
  });

  it('goes back in line on Retry, and the page polls it again', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      fetchQueue.mockResolvedValue([item('a', 'failed', { error: 'timeout' })]);
      retryItem.mockResolvedValue(item('a', 'pending'));
      render(<QueuePage />);
      const row = (await screen.findByText('a role')).closest('li')!;
      const reads = fetchQueue.mock.calls.length;
      await act(async () => {
        fireEvent.click(within(row).getByRole('button', { name: 'common.retry' }));
      });
      expect(retryItem).toHaveBeenCalledWith('a');
      const waiting = screen.getByText('a role').closest('li')!;
      expect(within(waiting).getByText('queue.status.pending')).toBeTruthy();
      expect(within(waiting).queryByText('queue.errors.item.timeout')).toBeNull();
      expect(within(waiting).queryByRole('button', { name: 'common.retry' })).toBeNull();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(2600);
      });
      expect(fetchQueue.mock.calls.length).toBeGreaterThan(reads);
    } finally {
      vi.useRealTimers();
    }
  });

  it('says a retry failed, and reads the queue again for what the row is now', async () => {
    fetchQueue
      .mockResolvedValueOnce([item('a', 'failed')])
      .mockResolvedValue([item('a', 'completed')]);
    retryItem.mockRejectedValue(new Error('Only a failed item can be retried.'));
    render(<QueuePage />);
    const row = (await screen.findByText('a role')).closest('li')!;
    await act(async () => {
      fireEvent.click(within(row).getByRole('button', { name: 'common.retry' }));
    });
    expect(screen.getByText('queue.errors.retryFailed')).toBeTruthy();
    await waitFor(() =>
      expect(
        within(screen.getByText('a role').closest('li')!).getByText('queue.status.completed')
      ).toBeTruthy()
    );
  });

  it('offers no Retry on a job that is waiting, running or done', async () => {
    fetchQueue.mockResolvedValue([
      item('w', 'pending'),
      item('r', 'processing'),
      item('d', 'completed'),
    ]);
    render(<QueuePage />);
    await screen.findByText('w role');
    expect(screen.queryByRole('button', { name: 'common.retry' })).toBeNull();
  });
});

describe('a finished job', () => {
  const selection = {
    max_per_entry: 3,
    max_pages: 1,
    bullets_before: 14,
    bullets_after: 9,
    trimmed_for_fit: 0,
    scoring: 'llm' as const,
    page_fit: 'over' as const,
    final_pages: 2,
    final_check: 'ok' as const,
  };

  it('says how many bullets it kept and that it still ran over the page limit', async () => {
    fetchQueue.mockResolvedValue([item('a', 'completed', { bullet_selection: selection })]);
    render(<QueuePage />);
    const row = (await screen.findByText('a role')).closest('li')!;
    expect(
      within(row).getByText('tailor.selectionSummary:9,14,3 · tailor.pageFit.over')
    ).toBeTruthy();
  });

  it('says nothing about length when the job was queued without a limit', async () => {
    fetchQueue.mockResolvedValue([item('a', 'completed', { bullet_selection: null })]);
    render(<QueuePage />);
    const row = (await screen.findByText('a role')).closest('li')!;
    expect(within(row).queryByText(/tailor\./)).toBeNull();
  });
});

describe('detected job details', () => {
  const field = (label: string) => screen.getByLabelText(label) as HTMLInputElement;
  const describeJob = (text: string) =>
    fireEvent.change(screen.getByLabelText('queue.form.jobDescriptionLabel'), {
      target: { value: text },
    });

  it("replaces the previous job's details but keeps what the user typed", async () => {
    parseMetadata
      .mockResolvedValueOnce({ role: 'Staff Engineer', company: 'Acme', job_req_id: 'R1' })
      .mockResolvedValueOnce({ role: 'Designer', company: '', job_req_id: '' });
    render(<QueuePage />);
    await screen.findByText(/Backend track/);

    describeJob(JOB_DESCRIPTION);
    await waitFor(() => expect(field('jobInput.company').value).toBe('Acme'));
    fireEvent.change(field('jobInput.role'), { target: { value: 'My title' } });

    describeJob('Product Designer\nWe are a small studio hiring a designer to join us.');
    await waitFor(() => expect(parseMetadata).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(field('jobInput.company').value).toBe(''));
    expect(field('jobInput.jobId').value).toBe('');
    expect(field('jobInput.role').value).toBe('My title');
  });
});

describe('cooldown', () => {
  it.each([
    ['300', 60],
    ['-5', 0],
    ['', 0],
    ['12.5', 12.5],
  ])('keeps %s within the 0-60 seconds the backend accepts', async (typed, expected) => {
    addJob.mockResolvedValue(item('new', 'pending'));
    render(<QueuePage />);
    await screen.findByText(/Backend track/);
    openSettings();
    fireEvent.change(screen.getByLabelText('queue.form.cooldownLabel'), {
      target: { value: typed },
    });
    expect((screen.getByLabelText('queue.form.cooldownLabel') as HTMLInputElement).value).toBe(
      String(expected)
    );
    fireEvent.change(screen.getByLabelText('queue.form.jobDescriptionLabel'), {
      target: { value: JOB_DESCRIPTION },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'queue.form.submit' }));
    });
    expect(addJob.mock.calls[0][2]).toBe(expected);
  });
});

describe('clearing', () => {
  it("clears only the selected master resume's jobs", async () => {
    fetchQueue.mockResolvedValue([item('a', 'completed'), item('b', 'failed')]);
    clearItems.mockResolvedValue(undefined);
    render(<QueuePage />);
    await screen.findByText('a role');
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'queue.monitor.clearCompleted' }));
    });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'queue.monitor.clearAll' }));
    });
    expect(clearItems.mock.calls).toEqual([['m1', 'completed'], ['m1']]);
  });
});

describe('provider status', () => {
  it('says it is checking, not that a key is missing, while the status loads', async () => {
    systemStatus.loading = true;
    render(<QueuePage />);
    await screen.findByText(/Backend track/);
    const add = screen.getByRole('button', { name: 'common.checking' });
    expect(add).toBeDisabled();
    expect(screen.queryByText('tailor.configureApiKeyFirst')).toBeNull();
  });
});

describe('the queue at a glance', () => {
  it('counts waiting, running, done and failed jobs in one strip', async () => {
    fetchQueue.mockResolvedValue([
      item('a', 'pending'),
      item('b', 'pending'),
      item('c', 'processing'),
      item('d', 'completed'),
    ]);
    render(<QueuePage />);
    await screen.findByText('a role');
    const strip = document.querySelector('dl') as HTMLElement;
    const count = (status: string) =>
      within(strip).getByText(`queue.status.${status}`).nextElementSibling?.textContent;
    expect(count('pending')).toBe('2');
    expect(count('processing')).toBe('1');
    expect(count('completed')).toBe('1');
    expect(count('failed')).toBe('0');
    // One display, a lamp per state, and unlit digits in front of each number: drawn,
    // not text, so they are never read out.
    expect(strip).toHaveClass('display-panel');
    const lamps = strip.querySelectorAll('.led[data-on]');
    expect(lamps).toHaveLength(4);
    // Each lamp in its state's colour, and the name beside it says the state.
    expect(lamps[0]).toHaveClass('bg-steel');
    expect(lamps[3]).toHaveClass('bg-destructive');
    const pending = within(strip).getByText('queue.status.pending').nextElementSibling;
    expect(pending).toHaveAttribute('data-ghost', '88');
  });

  it('numbers waiting jobs from the oldest, though the list runs newest first', async () => {
    // The API lists newest first.
    fetchQueue.mockResolvedValue([
      item('newest', 'pending', { created_at: '2026-10-03T10:00:00Z' }),
      item('running', 'processing', { created_at: '2026-10-02T10:00:00Z' }),
      item('oldest', 'pending', { created_at: '2026-10-01T10:00:00Z' }),
    ]);
    render(<QueuePage />);
    const row = async (name: string) => (await screen.findByText(`${name} role`)).closest('li')!;
    expect((await row('oldest')).firstElementChild).toHaveTextContent('01');
    expect((await row('newest')).firstElementChild).toHaveTextContent('02');
    // A running job has no place in line.
    expect((await row('running')).firstElementChild).toHaveTextContent('');
  });

  it('folds master, intensity and cooldown to one line until asked', async () => {
    render(<QueuePage />);
    const summary = await screen.findByText(/Backend track/);
    expect(summary).toHaveTextContent('tailor.promptOptions.keywords.label');
    expect(screen.queryByLabelText('queue.form.cooldownLabel')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'tailor.changeOptions' }));
    expect(screen.getByLabelText('queue.form.cooldownLabel')).toBeInTheDocument();
  });

  async function addTheJob() {
    addJob.mockResolvedValue(item('new', 'pending'));
    fireEvent.change(screen.getByLabelText('queue.form.jobDescriptionLabel'), {
      target: { value: JOB_DESCRIPTION },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'queue.form.submit' }));
    });
    return addJob.mock.calls[0][7];
  }

  it('queues the job with the page limit and bullets per role chosen under Change', async () => {
    render(<QueuePage />);
    const summary = await screen.findByText(/Backend track/);
    openSettings();
    fireEvent.click(screen.getByRole('combobox', { name: /tailor\.length\.pageLimitLabel/ }));
    fireEvent.click(screen.getByRole('option', { name: 'tailor.length.pageLimitOptions.1' }));
    fireEvent.click(screen.getByRole('combobox', { name: /tailor\.length\.bulletsLabel/ }));
    fireEvent.click(screen.getByRole('option', { name: 'tailor.length.bulletOptions.3' }));

    expect(summary).toHaveTextContent('tailor.length.pageLimitOptions.1');
    expect(summary).toHaveTextContent('tailor.length.bulletsLabel: tailor.length.bulletOptions.3');
    expect(await addTheJob()).toEqual({
      maxBulletsPerEntry: 3,
      pageFit: { template: 'swiss-single', pageSize: 'A4' },
      maxPages: 1,
    });
    // The Tailor page starts from the same choice.
    expect(readTailorLength()).toEqual({ maxPages: 1, maxBulletsPerEntry: 3 });
  });

  it('starts from the Tailor page choice and fits pages the way the master is formatted', async () => {
    writeTailorLength({ maxPages: 3, maxBulletsPerEntry: null });
    listResumes.mockResolvedValue([
      {
        ...masterRow('m1', 'Backend track', true),
        template_settings: { ...DEFAULT_TEMPLATE_SETTINGS, pageSize: 'LETTER' },
      },
    ]);
    render(<QueuePage />);
    await screen.findByText(/Backend track/);

    expect(await addTheJob()).toEqual({
      pageFit: { template: 'swiss-single', pageSize: 'LETTER' },
      maxPages: 3,
    });
  });

  it('queues the job with no length options when no limit or cap is chosen', async () => {
    writeTailorLength({ maxPages: null, maxBulletsPerEntry: null });
    render(<QueuePage />);
    await screen.findByText(/Backend track/);

    expect(await addTheJob()).toEqual({});
  });

  it('teaches the empty queue on the flow field', async () => {
    render(<QueuePage />);
    const title = await screen.findByText('queue.monitor.emptyTitle');
    expect(screen.getByText('queue.monitor.emptyDescription')).toBeInTheDocument();
    // A white plate over the field of arrows.
    expect(title.parentElement).toHaveClass('bg-white');
    expect(title.parentElement?.parentElement?.querySelector('svg')).not.toBeNull();
  });
});
