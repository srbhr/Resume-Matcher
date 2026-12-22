import { act, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ExtrasProgress, ProgressSteps, WorkingRow } from '@/components/progress/progress-steps';
import { queueSteps, TAILOR_STEPS, WRITING_STEPS } from '@/components/progress/steps';
import type { Progress } from '@/lib/api/progress';

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      params ? `${key} ${JSON.stringify(params)}` : key,
  }),
}));

const START = 100_000;
const progress = (stage: string, rest: Partial<Progress> = {}): Progress => ({
  stage,
  details: [],
  seenAt: {},
  ...rest,
});
const steps = () => screen.getAllByRole('listitem').filter((li) => li.dataset.state);

beforeEach(() => vi.useFakeTimers({ now: START + 12_000 }));
afterEach(() => vi.useRealTimers());

describe('ProgressSteps', () => {
  it('shows what is finished, what is running and what is ahead', () => {
    render(
      <ProgressSteps
        title="Working"
        steps={TAILOR_STEPS}
        progress={progress('generate_resume_diffs')}
        startedAt={START}
      />
    );
    expect(steps().map((li) => li.dataset.state)).toEqual(['done', 'done', 'current', 'ahead']);
    expect(steps()[2]).toHaveAttribute('aria-current', 'step');
    expect(steps()[2]).toHaveTextContent('progress.steps.write');
    expect(screen.getByText('progress.count {"current":3,"total":4}')).toBeInTheDocument();
    expect(screen.getByText('0:12')).toBeInTheDocument();
  });

  it('opens the running step to its real findings, and folds a finished one to one line', () => {
    render(
      <ProgressSteps
        title="Working"
        steps={TAILOR_STEPS}
        progress={progress('select_bullets', {
          details: [
            { key: 'keywords_found', count: 24 },
            { key: 'skills_planned', count: 0 },
            { key: 'bullets_kept', count: 14, total: 22 },
          ],
          seenAt: { load_job_keywords: START + 500, select_bullets: START + 6_000 },
        })}
        startedAt={START}
      />
    );
    const [read, choose] = steps();
    expect(read).toHaveTextContent('progress.details.keywords_found {"count":24}');
    // From the start of the run to the next step's first sign.
    expect(within(read).getByText('0:06')).toBeInTheDocument();
    expect(read.querySelector('.step-body')).toHaveAttribute('inert');
    expect(choose.querySelector('.step-body')).not.toHaveAttribute('inert');
    expect(choose).toHaveTextContent('progress.now.select_bullets');
    expect(choose).not.toHaveTextContent('skills_planned');
    expect(choose).toHaveTextContent('progress.details.bullets_kept {"count":14,"total":22}');
  });

  it('ends with the user’s own turn when the result needs a review', () => {
    const { rerender } = render(
      <ProgressSteps title="W" steps={TAILOR_STEPS} progress={null} startedAt={START} needsReview />
    );
    const last = screen.getAllByRole('listitem').at(-1)!;
    expect(last).toHaveTextContent('progress.review');
    expect(last).toHaveTextContent('progress.needsYou');
    rerender(<ProgressSteps title="W" steps={TAILOR_STEPS} progress={null} startedAt={START} />);
    expect(screen.queryByText('progress.review')).toBeNull();
  });

  it('starts on the first step, keeps counting time, and explains a slow run', () => {
    render(
      <ProgressSteps title="W" steps={TAILOR_STEPS} progress={null} startedAt={START + 12_000} />
    );
    expect(steps()[0].dataset.state).toBe('current');
    expect(screen.queryByText('progress.slow')).toBeNull();
    act(() => vi.advanceTimersByTime(65_000));
    expect(screen.getByText('1:05')).toBeInTheDocument();
    expect(screen.getByText('progress.slow')).toBeInTheDocument();
  });

  it('shows Improve writing as its own two steps', () => {
    render(
      <ProgressSteps
        title="W"
        steps={WRITING_STEPS}
        progress={progress('rewrite_writing', { details: [{ key: 'weak_lines', count: 6 }] })}
        startedAt={START}
      />
    );
    expect(steps().map((li) => li.dataset.state)).toEqual(['done', 'current']);
    expect(steps()[0]).toHaveTextContent('progress.details.weak_lines {"count":6}');
  });
});

it('WorkingRow shows one request with the time so far', () => {
  render(<WorkingRow label="Writing the letter" motion="write" />);
  expect(screen.getByRole('status')).toHaveTextContent('Writing the letter');
  act(() => vi.advanceTimersByTime(3_000));
  expect(screen.getByText('0:03')).toBeInTheDocument();
});

describe('ExtrasProgress', () => {
  const written = [
    { key: 'title', state: 'done' },
    { key: 'cover_letter', state: 'done' },
  ] as Progress['details'];

  it('says the resume is being saved once the extras are written', () => {
    render(<ExtrasProgress progress={progress('save_resume', { details: written })} />);
    expect(steps().map((li) => [li.dataset.state, li.textContent])).toEqual([
      ['done', 'progress.details.title (progress.state.done)'],
      ['done', 'progress.details.cover_letter (progress.state.done)'],
      ['current', 'progress.now.save_resume'],
    ]);
  });

  it('has no saving line while the extras are still being written', () => {
    const details = [...written, { key: 'outreach', state: 'running' }] as Progress['details'];
    render(<ExtrasProgress progress={progress('write_extras', { details })} />);
    expect(steps().map((li) => [li.dataset.state, li.textContent])).toEqual([
      ['done', 'progress.details.title (progress.state.done)'],
      ['done', 'progress.details.cover_letter (progress.state.done)'],
      ['current', 'progress.details.outreach (progress.state.current)'],
    ]);
    expect(screen.queryByText('progress.now.save_resume')).toBeNull();
  });
});

describe('a queued job’s steps', () => {
  const ids = (selectsBullets: boolean) => queueSteps(selectsBullets).map((step) => step.id);

  it('has no bullet step unless the job has length options', () => {
    expect(ids(false)).toEqual(['read', 'write', 'check', 'extras']);
    expect(ids(true)).toEqual(['read', 'choose', 'write', 'check', 'extras']);
  });
});
