import { renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useJobContext } from '@/hooks/use-job-context';

const fetchJobDescription = vi.hoisted(() => vi.fn());

vi.mock('@/lib/api/resume', () => ({ fetchJobDescription }));
vi.mock('@/hooks/use-agent-refresh', () => ({ useAgentRefresh: vi.fn() }));

const ACME = {
  content: 'Backend engineer at Acme',
  keywords: ['Python'],
  company: 'Acme',
  forced_keywords: ['FastAPI'],
};

type Seen = { id: string | null; tailored: boolean } & ReturnType<typeof useJobContext>;

/** The hook, with what it returned on every render, including the first for new props. */
function renderJobContext(id: string | null, tailored = true) {
  const seen: Seen[] = [];
  const view = renderHook(
    (props: { id: string | null; tailored: boolean }) => {
      const value = useJobContext(props.id, props.tailored, false);
      seen.push({ ...props, ...value });
      return value;
    },
    { initialProps: { id, tailored } }
  );
  return { ...view, seen };
}

describe('useJobContext', () => {
  beforeEach(() => {
    fetchJobDescription.mockReset();
  });

  it("never renders the last resume's job for the next one", async () => {
    fetchJobDescription.mockResolvedValueOnce(ACME);
    const { result, rerender, seen } = renderJobContext('first');
    await waitFor(() => expect(result.current.jobContextStatus).toBe('available'));
    expect(result.current).toMatchObject({
      jobDescription: ACME.content,
      jobKeywords: ['Python'],
      jobCompany: 'Acme',
      jobForcedKeywords: ['FastAPI'],
    });

    // The second resume's job never answers within this test.
    fetchJobDescription.mockReturnValueOnce(new Promise(() => undefined));
    rerender({ id: 'second', tailored: true });

    const forSecond = seen.filter((render) => render.id === 'second');
    expect(forSecond.length).toBeGreaterThan(0);
    for (const render of forSecond) {
      expect(render).toMatchObject({
        jobContextStatus: 'loading',
        jobDescription: null,
        jobKeywords: null,
        jobCompany: null,
        jobForcedKeywords: [],
      });
    }
  });

  it('shows no job for a resume that is not tailored', async () => {
    fetchJobDescription.mockResolvedValueOnce(ACME);
    const { result, rerender, seen } = renderJobContext('first');
    await waitFor(() => expect(result.current.jobContextStatus).toBe('available'));

    rerender({ id: 'master', tailored: false });

    for (const render of seen.filter((r) => r.id === 'master')) {
      expect(render).toMatchObject({ jobContextStatus: 'idle', jobKeywords: null });
    }
    expect(fetchJobDescription).toHaveBeenCalledTimes(1);
  });

  it('reports a job that could not be loaded as missing', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    fetchJobDescription.mockRejectedValueOnce(new Error('404'));
    const { result } = renderJobContext('old');

    await waitFor(() => expect(result.current.jobContextStatus).toBe('missing'));
    expect(result.current.jobDescription).toBeNull();
  });

  it('ignores an answer that arrives after the resume changed', async () => {
    let answerFirst: (job: typeof ACME) => void = () => undefined;
    fetchJobDescription.mockReturnValueOnce(
      new Promise<typeof ACME>((resolve) => (answerFirst = resolve))
    );
    const { result, rerender } = renderJobContext('first');

    fetchJobDescription.mockReturnValueOnce(new Promise(() => undefined));
    rerender({ id: 'second', tailored: true });
    answerFirst(ACME);
    await Promise.resolve();

    expect(result.current.jobContextStatus).toBe('loading');
    expect(result.current.jobKeywords).toBeNull();
  });
});
