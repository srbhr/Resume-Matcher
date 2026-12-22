import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { followProgress, type Progress } from '@/lib/api/progress';

class FakeEventSource {
  static last: FakeEventSource;
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  private done: () => void = () => undefined;
  constructor(readonly url: string) {
    FakeEventSource.last = this;
  }
  addEventListener(_type: 'done', listener: () => void) {
    this.done = listener;
  }
  close() {
    this.closed = true;
  }
  send(data: unknown) {
    this.onmessage?.({ data: typeof data === 'string' ? data : JSON.stringify(data) });
  }
  finish() {
    this.done();
  }
}

beforeEach(() => {
  vi.useFakeTimers({ now: 1_000 });
  vi.stubGlobal('EventSource', FakeEventSource);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('followProgress', () => {
  it('passes on each step’s findings and remembers when a stage was first seen', () => {
    const updates: Progress[] = [];
    followProgress('run 1', (progress) => updates.push(progress));
    const source = FakeEventSource.last;
    expect(source.url).toMatch(/\/resumes\/improve\/progress\/run%201$/);

    source.send({ stage: 'load_job_keywords', details: [] });
    vi.setSystemTime(4_000);
    source.send({ stage: 'load_job_keywords', details: [{ key: 'keywords_found', count: 24 }] });
    vi.setSystemTime(9_000);
    source.send({ stage: 'select_bullets', details: [{ key: 'keywords_found', count: 24 }] });

    expect(updates.at(-1)).toEqual({
      stage: 'select_bullets',
      details: [{ key: 'keywords_found', count: 24 }],
      seenAt: { load_job_keywords: 1_000, select_bullets: 9_000 },
    });
  });

  it('drops a detail no view could draw, and keeps the rest', () => {
    const updates: Progress[] = [];
    followProgress('p', (progress) => updates.push(progress));
    FakeEventSource.last.send({
      stage: 'write_extras',
      details: [null, 'title', { count: 2 }, { key: 'cover_letter', state: 'done' }],
    });
    expect(updates.at(-1)?.details).toEqual([{ key: 'cover_letter', state: 'done' }]);
  });

  it('skips a malformed update and stops listening when the work is done', () => {
    const onUpdate = vi.fn();
    followProgress('p', onUpdate);
    const source = FakeEventSource.last;
    source.send('not json');
    source.send({ stage: 3 });
    expect(onUpdate).not.toHaveBeenCalled();
    // An older server sends the stage alone.
    source.send({ stage: 'select_bullets' });
    expect(onUpdate).toHaveBeenLastCalledWith(expect.objectContaining({ details: [] }));
    source.finish();
    expect(source.closed).toBe(true);
  });
});
