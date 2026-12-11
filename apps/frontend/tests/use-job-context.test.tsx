import { renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useJobContext } from '@/hooks/use-job-context';

const fetchJobDescription = vi.hoisted(() => vi.fn());

vi.mock('@/lib/api/resume', () => ({ fetchJobDescription }));
vi.mock('@/hooks/use-agent-refresh', () => ({ useAgentRefresh: vi.fn() }));

describe('useJobContext', () => {
  it("shows nothing of the last resume's job while the next one loads", async () => {
    fetchJobDescription.mockResolvedValueOnce({
      content: 'Backend engineer at Acme',
      keywords: ['Python'],
      company: 'Acme',
      forced_keywords: ['FastAPI'],
    });
    const { result, rerender } = renderHook(({ id }) => useJobContext(id, true, false), {
      initialProps: { id: 'first' },
    });
    await waitFor(() => expect(result.current.jobContextStatus).toBe('available'));
    expect(result.current.jobKeywords).toEqual(['Python']);

    // The second resume's job never answers within this test.
    fetchJobDescription.mockReturnValueOnce(new Promise(() => undefined));
    rerender({ id: 'second' });

    expect(result.current.jobContextStatus).toBe('loading');
    expect(result.current.jobDescription).toBeNull();
    expect(result.current.jobKeywords).toBeNull();
    expect(result.current.jobCompany).toBeNull();
    expect(result.current.jobForcedKeywords).toEqual([]);
  });
});
