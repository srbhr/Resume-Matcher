'use client';

import { useEffect, useState, type ReactNode } from 'react';
import { Check } from '@/components/ui/icons/check';
import { Eye } from '@/components/ui/icons/eye';
import { PencilSimple } from '@/components/ui/icons/pencil-simple';
import { X } from '@/components/ui/icons/x';
import { followProgress, type Progress, type ProgressDetail } from '@/lib/api/progress';
import { useTranslations } from '@/lib/i18n';
import { cn } from '@/lib/utils';
import { queueSteps, UPLOAD_STEPS, type ProgressStep, type StepMotion } from './steps';

type StepState = 'done' | 'current' | 'ahead' | 'failed';

/** After this many seconds the panel explains that slow models are normal. */
const SLOW_AFTER_SECONDS = 30;

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

/** Whole seconds since `startedAt`, counted from the clock so a hidden tab stays right. */
function useElapsed(startedAt: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return Math.max(0, Math.floor((now - startedAt) / 1000));
}

/** The news of one piece of work, followed for as long as the part showing it is there. */
function useFollowedProgress(id: string): Progress | null {
  const [progress, setProgress] = useState<Progress | null>(null);
  useEffect(() => followProgress(id, setProgress), [id]);
  return progress;
}

/** The running step. A stage no step covers, or no news yet, is the first one. */
const currentStep = (steps: ProgressStep[], progress: Progress | null) =>
  Math.max(0, progress ? steps.findIndex((step) => step.stages.includes(progress.stage)) : 0);

/** How long a finished step took: from its first sign, or the start, to the next step's. */
function secondsTaken(
  steps: ProgressStep[],
  index: number,
  progress: Progress | null,
  startedAt: number
): number | null {
  const firstSign = (from: number) =>
    Math.min(
      ...steps
        .slice(from)
        .flatMap((step) => step.stages)
        .map((stage) => progress?.seenAt[stage] ?? Infinity)
    );
  const start = index === 0 ? startedAt : firstSign(index);
  const taken = (firstSign(index + 1) - start) / 1000;
  return Number.isFinite(taken) ? Math.max(0, taken) : null;
}

/** The round mark of one step: its icon, moving while it runs, then a tick. */
function StepMark({
  state,
  icon: Icon,
  motion,
}: Pick<ProgressStep, 'icon' | 'motion'> & { state: StepState }) {
  return (
    <span className="step-mark" data-state={state} data-motion={motion} aria-hidden="true">
      {state === 'done' ? <Check /> : state === 'failed' ? <X /> : <Icon />}
    </span>
  );
}

/** One block per step, lit as they finish. */
function StepBlocks({ count, current }: { count: number; current: number }) {
  return (
    <span aria-hidden="true" className="flex gap-1">
      {Array.from({ length: count }, (_, index) => (
        <i
          key={index}
          className="step-block"
          data-state={index < current ? 'done' : index === current ? 'current' : 'ahead'}
        />
      ))}
    </span>
  );
}

function useDetailText() {
  const { t } = useTranslations();
  return (detail: ProgressDetail) => {
    const name = `progress.details.${detail.key}`;
    if (detail.state) return t(name);
    return t(name, {
      count: detail.count ?? 0,
      ...(detail.total == null ? {} : { total: detail.total }),
    });
  };
}

interface ProgressStepsProps {
  title: string;
  steps: ProgressStep[];
  /** The latest news, or null before any arrives. */
  progress: Progress | null;
  startedAt: number;
  /** The result waits for the user, so their review is the last step. */
  needsReview?: boolean;
  /** Under the steps: what the user can do meanwhile. */
  children?: ReactNode;
}

/**
 * Work the user waits for, as steps: finished ones ticked with their time and what they
 * found, the running one open with its findings as they arrive, the rest ahead. Every
 * number comes from the server; there is no percentage and no time left, because nothing
 * knows them.
 */
export function ProgressSteps({
  title,
  steps,
  progress,
  startedAt,
  needsReview,
  children,
}: ProgressStepsProps) {
  const { t } = useTranslations();
  const detailText = useDetailText();
  const elapsed = useElapsed(startedAt);
  const current = currentStep(steps, progress);
  const now = progress && steps[current].stages.includes(progress.stage) ? progress.stage : null;

  return (
    <section
      aria-label={title}
      className="space-y-4 border border-ink bg-white p-4 shadow-sw-nested"
    >
      <header className="space-y-2">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="font-serif text-xl font-bold leading-tight text-ink">{title}</h2>
          <p className="flex shrink-0 gap-3 font-mono text-xs tabular-nums text-ink-soft">
            <span>{t('progress.count', { current: current + 1, total: steps.length })}</span>
            <span className="font-bold text-ink">{clock(elapsed)}</span>
          </p>
        </div>
        <StepBlocks count={steps.length} current={current} />
      </header>

      <ol>
        {steps.map((step, index) => {
          const state = index < current ? 'done' : index === current ? 'current' : 'ahead';
          // Nothing found isn't news.
          const found = (progress?.details ?? []).filter(
            (d) => step.details.includes(d.key) && d.count !== 0
          );
          const taken = state === 'done' ? secondsTaken(steps, index, progress, startedAt) : null;
          return (
            <li
              key={step.id}
              data-state={state}
              aria-current={state === 'current' ? 'step' : undefined}
              className="step-item"
            >
              <StepMark state={state} icon={step.icon} motion={step.motion} />
              <div className="flex min-h-8 min-w-0 items-center gap-3">
                <span
                  className={cn(
                    'shrink-0 text-sm',
                    state === 'current' ? 'font-bold text-ink' : 'text-ink-soft'
                  )}
                >
                  {t(`progress.steps.${step.id}`)}
                  <span className="sr-only"> ({t(`progress.state.${state}`)})</span>
                </span>
                {state === 'done' && (
                  <>
                    <span className="min-w-0 truncate text-xs text-steel">
                      {found.map(detailText).join(' · ')}
                    </span>
                    {taken !== null && (
                      <span className="ms-auto font-mono text-xs tabular-nums text-steel">
                        {clock(taken)}
                      </span>
                    )}
                  </>
                )}
              </div>
              <div
                className="step-body"
                data-open={state === 'current' ? '' : undefined}
                inert={state !== 'current'}
              >
                {state !== 'done' && (
                  <ul className="step-details">
                    {found.map((detail) => (
                      <li key={detail.key} className="text-ink">
                        {detailText(detail)}
                      </li>
                    ))}
                    {state === 'current' && now && (
                      <li key={now} className="text-steel">
                        {t(`progress.now.${now}`)}
                      </li>
                    )}
                  </ul>
                )}
              </div>
            </li>
          );
        })}
        {needsReview && (
          <li className="step-item">
            <StepMark state="ahead" icon={Eye} motion="look" />
            <div className="flex min-h-8 items-center gap-3">
              <span className="text-sm text-ink-soft">{t('progress.review')}</span>
              <span className="ms-auto border border-ink bg-warning-tint px-2 py-1 font-mono text-xs font-bold text-ink">
                {t('progress.needsYou')}
              </span>
            </div>
          </li>
        )}
      </ol>

      <p aria-live="polite" className="sr-only">
        {t(`progress.steps.${steps[current].id}`)}
      </p>
      {elapsed >= SLOW_AFTER_SECONDS && (
        <p className="text-sm text-ink-soft">{t('progress.slow')}</p>
      )}
      {children}
    </section>
  );
}

/** An upload being read, followed by the id it was sent with. */
export function UploadProgress({ id }: { id: string }) {
  const { t } = useTranslations();
  const progress = useFollowedProgress(id);
  const [startedAt] = useState(() => Date.now());
  return (
    <ProgressSteps
      title={t('common.uploading')}
      steps={UPLOAD_STEPS}
      progress={progress}
      startedAt={startedAt}
    />
  );
}

/** A queued job's steps in one line, followed by its item id. */
export function QueueProgress({
  itemId,
  selectsBullets = false,
}: {
  itemId: string;
  selectsBullets?: boolean;
}) {
  const { t } = useTranslations();
  const steps = queueSteps(selectsBullets);
  const current = currentStep(steps, useFollowedProgress(itemId));
  return (
    <div className="max-w-xs space-y-1 pt-1">
      <StepBlocks count={steps.length} current={current} />
      <p className="flex justify-between gap-3 text-xs text-ink-soft">
        <span className="font-bold text-ink">{t(`progress.steps.${steps[current].id}`)}</span>
        <span className="font-mono tabular-nums">
          {t('progress.count', { current: current + 1, total: steps.length })}
        </span>
      </p>
    </div>
  );
}

/**
 * Saving an accepted resume: a row for each extra written with it. They run side by side,
 * so each has its own state instead of a place in a line.
 */
export function ExtrasProgress({ progress }: { progress: Progress | null }) {
  const { t } = useTranslations();
  const extras = (progress?.details ?? []).filter((detail) => detail.state);
  return (
    <section
      aria-label={t('progress.saving')}
      className="space-y-3 border border-ink bg-white p-4 shadow-sw-nested"
    >
      <h3 className="font-serif text-lg font-bold leading-tight text-ink">
        {t('progress.saving')}
      </h3>
      <ul className="space-y-2" aria-live="polite">
        {extras.map((extra) => {
          const state = extra.state === 'running' ? 'current' : (extra.state as StepState);
          return (
            <li key={extra.key} data-state={state} className="flex items-center gap-3">
              <StepMark state={state} icon={PencilSimple} motion="write" />
              <span className={cn('text-sm', state === 'failed' ? 'text-destructive' : 'text-ink')}>
                {t(`progress.details.${extra.key}`)}
                <span className={state === 'failed' ? undefined : 'sr-only'}>
                  {' '}
                  ({t(`progress.state.${state}`)})
                </span>
              </span>
            </li>
          );
        })}
        {progress?.stage === 'save_resume' && (
          <li data-state="current" className="flex items-center gap-3">
            <StepMark state="current" icon={Check} motion="look" />
            <span className="text-sm text-ink">{t('progress.now.save_resume')}</span>
          </li>
        )}
      </ul>
    </section>
  );
}

/** One request with no steps to show: what it does, a moving icon and the time so far. */
export function WorkingRow({
  label,
  description,
  motion = 'write',
  icon = PencilSimple,
}: {
  label: string;
  description?: string;
  motion?: StepMotion;
  icon?: ProgressStep['icon'];
}) {
  const [startedAt] = useState(() => Date.now());
  const elapsed = useElapsed(startedAt);
  return (
    <div
      role="status"
      className="flex items-center gap-3 border border-ink bg-white p-3 shadow-sw-nested"
    >
      <StepMark state="current" icon={icon} motion={motion} />
      <span className="min-w-0 text-sm">
        <span className="font-bold text-ink">{label}</span>
        {description && <span className="block text-ink-soft">{description}</span>}
      </span>
      <span aria-hidden="true" className="ms-auto font-mono text-xs tabular-nums text-ink-soft">
        {clock(elapsed)}
      </span>
    </div>
  );
}
