import { API_BASE } from './client';

/** A fresh random id for GET /resumes/improve/progress/{id}: 32 hex characters. */
export function newProgressId(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

/** Something real a step found or finished: a count, or the state of one of the extras. */
export interface ProgressDetail {
  key: string;
  count?: number;
  total?: number;
  state?: 'running' | 'done' | 'failed';
}

export interface Progress {
  /** The server's name for what it is doing now. */
  stage: string;
  details: ProgressDetail[];
  /** When this page first heard of each stage (ms since the epoch). */
  seenAt: Record<string, number>;
}

/** A row every progress view can draw: an object with its key. */
const isDetail = (detail: unknown): detail is ProgressDetail =>
  typeof detail === 'object' &&
  detail !== null &&
  typeof (detail as ProgressDetail).key === 'string';

/**
 * Follows running work live (server-sent events): a tailoring, a save, a queued job or
 * an upload. Calls `onUpdate` with everything reported so far; returns a function that
 * stops listening. Without EventSource it does nothing, and the caller still has its
 * elapsed time.
 */
export function followProgress(id: string, onUpdate: (progress: Progress) => void): () => void {
  if (typeof EventSource === 'undefined') return () => undefined;
  const source = new EventSource(`${API_BASE}/resumes/improve/progress/${encodeURIComponent(id)}`);
  const seenAt: Record<string, number> = {};
  source.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data) as { stage?: unknown; details?: unknown };
      if (typeof data.stage !== 'string') return;
      seenAt[data.stage] ??= Date.now();
      onUpdate({
        stage: data.stage,
        details: Array.isArray(data.details) ? data.details.filter(isDetail) : [],
        seenAt: { ...seenAt },
      });
    } catch {
      // A malformed event only skips one update.
    }
  };
  source.addEventListener('done', () => source.close());
  source.onerror = () => source.close();
  return () => source.close();
}
