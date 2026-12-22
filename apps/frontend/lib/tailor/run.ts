import { useSyncExternalStore } from 'react';
import type { ImprovedResult } from '@/components/common/resume_previewer_context';
import { followProgress, newProgressId, type Progress } from '@/lib/api/progress';
import type { TemplateType } from '@/lib/types/template-settings';
import { changeUnitKeys } from './change-units';

/** What a run was started with: the page shows it again when the user comes back. */
export interface RunInput {
  resumeId: string;
  description: string;
  promptId: string;
  template: TemplateType;
  /** "Role, Company" while the job is folded away. */
  jobName: string;
}

export interface KeptReview {
  forcedKeywords: string[];
  masterSkillsToAdd: string[];
}

export interface TailorRun {
  input: RunInput;
  startedAt: number;
  progress: Progress | null;
  status: 'running' | 'ready' | 'failed';
  /** The preview to review, once ready. */
  result?: ImprovedResult;
  /** What the review has chosen so far and the save must send. */
  review?: KeptReview;
  /** The changes undone in the review so far, by unit key. */
  undone?: string[];
  error?: unknown;
}

/**
 * The tailoring in progress, kept outside the Tailor page so it survives leaving it. One
 * at a time; it lives in this tab's memory, so a reload or a closed tab ends it.
 */
let run: TailorRun | null = null;
const watchers = new Set<() => void>();
/** The user left the run to finish by itself, though the page may still be closing. */
let left = false;

function set(next: TailorRun | null) {
  run = next;
  watchers.forEach((watcher) => watcher());
}

/** Forget the run: its result was saved, closed or shown as an error. */
export const clearRun = () => set(null);

/** The user is leaving the page on purpose: tell them the outcome wherever they are. */
export const leaveRun = () => {
  left = true;
};

/**
 * The review moved on (keywords were worked in): coming back shows this preview, not the
 * first one, and saves the same keyword choices. Kept without a redraw, since the page that calls it already shows it.
 */
export function keepResult(result: ImprovedResult, review: KeptReview) {
  if (run?.status !== 'ready') return;
  run.result = result;
  run.review = review;
  // A change the new preview no longer has is no longer undone, as in the open review.
  const changes = new Set(changeUnitKeys(result.data?.detailed_changes ?? []));
  run.undone = run.undone?.filter((key) => changes.has(key));
}

/** A change was undone or kept again: coming back shows the review as it was left. */
export function keepUndone(undone: string[]) {
  if (run?.status === 'ready') run.undone = undone;
}

/**
 * Starts a run. `onAway` is told the outcome only when no page is watching by then, so
 * the caller can notify the user wherever they are.
 */
export async function startRun(
  input: RunInput,
  work: (progressId: string) => Promise<ImprovedResult>,
  onAway: (run: TailorRun) => void
): Promise<void> {
  const progressId = newProgressId();
  left = false;
  let mine: TailorRun = { input, startedAt: Date.now(), progress: null, status: 'running' };
  const update = (patch: Partial<TailorRun>) => {
    // A newer run took over, or this one was cleared.
    if (run !== mine) return;
    mine = { ...mine, ...patch };
    set(mine);
  };
  set(mine);
  const stop = followProgress(progressId, (progress) => update({ progress }));
  try {
    const result = await work(progressId);
    update({ status: 'ready', result });
  } catch (error) {
    console.error('Tailoring failed:', error);
    update({ status: 'failed', error });
  } finally {
    stop();
  }
  if (run === mine && (left || watchers.size === 0)) onAway(mine);
}

function watch(watcher: () => void): () => void {
  // A page is showing the run again.
  left = false;
  watchers.add(watcher);
  return () => watchers.delete(watcher);
}

/** The current run, for the page that shows it. */
export const useTailorRun = () =>
  useSyncExternalStore(
    watch,
    () => run,
    () => null
  );
