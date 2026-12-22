'use client';

import { useState, useId, useMemo, useRef, type ComponentType, type ReactNode } from 'react';
import { Warning } from '@/components/ui/icons/warning';
import { X } from '@/components/ui/icons/x';
import { CaretDown } from '@/components/ui/icons/caret-down';
import { CaretRight } from '@/components/ui/icons/caret-right';
import { Check } from '@/components/ui/icons/check';
import type { IconProps } from '@/components/ui/icons/icon-svg';
import { Info } from '@/components/ui/icons/info';
import { PencilSimple } from '@/components/ui/icons/pencil-simple';
import { Plus } from '@/components/ui/icons/plus';
import { SpinnerGap } from '@/components/ui/icons/spinner-gap';
import { Button } from '@/components/ui/button';
import { Alert } from '@/components/ui/alert';
import type { NoticeTone } from '@/components/ui/notice';
import { ExtrasProgress } from '@/components/progress/progress-steps';
import type { Progress } from '@/lib/api/progress';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { useTranslations } from '@/lib/i18n';
import type {
  KeywordPlacement,
  ResumeDiffSummary,
  ResumeFieldDiff,
} from '@/components/common/resume_previewer_context';
import type { ResumeData } from '@/components/dashboard/resume-component';
import type { BulletSelectionSummary } from '@/lib/api/resume';
import { canUndo, changeUnitKeys, keptSummary } from '@/lib/tailor/change-units';
import { formatSelectionSummary } from '@/lib/tailor/selection-summary';
import { refinementFailed } from '@/lib/tailor/warnings';
import { cn } from '@/lib/utils';
import { entryName, locatePath, splitByKeywords } from '@/lib/utils/resume-paths';

/** The changes by kind, in the order they are listed; the first four start open. */
const SECTIONS: { type: ResumeFieldDiff['field_type']; title: string }[] = [
  { type: 'summary', title: 'summaryChanges' },
  { type: 'skill', title: 'skillChanges' },
  { type: 'experience', title: 'experienceChanges' },
  { type: 'description', title: 'descriptionChanges' },
  { type: 'education', title: 'educationChanges' },
  { type: 'project', title: 'projectChanges' },
  { type: 'certification', title: 'certificationChanges' },
  { type: 'language', title: 'languageChanges' },
  { type: 'award', title: 'awardChanges' },
];

/** The heading of one group in the review, level with its round mark. */
const STEP_TITLE = 'flex min-h-8 items-center text-base font-bold leading-tight text-ink';

/** How many pages a rewritten result runs to, when that was measured and is too many. */
function pagesOverLimit(summary: BulletSelectionSummary | null | undefined): number | null {
  if (!summary || summary.page_fit === 'skipped' || summary.final_check === 'skipped') return null;
  const pages = summary.final_pages ?? 0;
  return pages > (summary.max_pages ?? 1) ? pages : null;
}

interface DiffPreviewModalProps {
  isOpen: boolean;
  isConfirming?: boolean;
  /** What the save in progress has reported (the extras it writes). */
  saving?: Progress | null;
  onClose: () => void;
  onReject: () => void;
  /** Saves the preview without the changes the user undid. */
  onConfirm: (rejected: ResumeFieldDiff[]) => void;
  diffSummary?: ResumeDiffSummary;
  detailedChanges?: ResumeFieldDiff[];
  errorMessage?: string;
  selectionSummary?: BulletSelectionSummary | null;
  /** What went less well while the preview was made, as the server's warning codes. */
  warnings?: string[];
  /** The preview came from Heavy rewrite: warn to review every line. */
  heavyMode?: boolean;
  /** Keyword picker shown under the summary (the ATS keyword chips). */
  keywordPanel?: React.ReactNode;
  /** Where each forced keyword landed, and the resume to name the lines. */
  placements?: KeywordPlacement[];
  resume?: ResumeData | null;
  /** ATS score before and after the last keyword apply, shown with the placements. */
  scoreChange?: { before: number; after: number } | null;
  /** Another action (applying keywords) is running: saving or rejecting must wait. */
  actionsDisabled?: boolean;
  /** Changes already undone when the review opens (a review the user came back to). */
  initialUndone?: readonly string[];
  /** Told the undone changes, by unit key, each time one is undone or kept again. */
  onUndoneChange?: (undone: string[]) => void;
}

export function DiffPreviewModal({
  isOpen,
  isConfirming = false,
  saving = null,
  onClose,
  onReject,
  onConfirm,
  diffSummary,
  detailedChanges,
  errorMessage,
  selectionSummary,
  warnings,
  heavyMode = false,
  keywordPanel,
  placements,
  resume,
  scoreChange,
  actionsDisabled = false,
  initialUndone,
  onUndoneChange,
}: DiffPreviewModalProps) {
  const { t } = useTranslations();
  // Focus starts on the content itself: on the first Undo, a small screen would open
  // scrolled past the warnings.
  const bodyRef = useRef<HTMLDivElement>(null);
  const [expandedSections, setExpandedSections] = useState<Set<string>>(
    new Set(SECTIONS.slice(0, 4).map((section) => section.type))
  );

  // Changes the user undid, by unit key. A refreshed list (keywords applied) keeps
  // the choices whose changes are still in it.
  const unitKeys = useMemo(() => changeUnitKeys(detailedChanges ?? []), [detailedChanges]);
  const [undone, setUndone] = useState<ReadonlySet<string>>(
    () => new Set(initialUndone?.filter((key) => unitKeys.includes(key)))
  );
  const [undoneFor, setUndoneFor] = useState(detailedChanges);
  if (undoneFor !== detailedChanges) {
    setUndoneFor(detailedChanges);
    setUndone((previous) => new Set([...previous].filter((key) => unitKeys.includes(key))));
  }

  if (!diffSummary || !detailedChanges) {
    return (
      <Dialog
        open={isOpen}
        onOpenChange={(open) => {
          if (!open && !isConfirming) {
            onClose();
          }
        }}
      >
        <DialogContent size="xl">
          <DialogHeader>
            <DialogTitle>{t('tailor.missingDiffDialog.title')}</DialogTitle>
          </DialogHeader>

          <DialogBody className="space-y-3">
            <Alert tone="warning">{t('tailor.missingDiffDialog.description')}</Alert>
          </DialogBody>

          <DialogFooter>
            <Button variant="outline" onClick={onClose} disabled={isConfirming}>
              {t('common.cancel')}
            </Button>
            <Button variant="warning" onClick={() => onConfirm([])} disabled={isConfirming}>
              {isConfirming ? (
                <>
                  <SpinnerGap className="w-4 h-4 animate-spin" />
                  {t('common.saving')}
                </>
              ) : (
                t('tailor.missingDiffDialog.confirmLabel')
              )}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    );
  }

  const toggleSection = (section: string) => {
    const newExpanded = new Set(expandedSections);
    if (newExpanded.has(section)) {
      newExpanded.delete(section);
    } else {
      newExpanded.add(section);
    }
    setExpandedSections(newExpanded);
  };

  const highlighted = placements?.filter((p) => p.paths.length > 0).map((p) => p.keyword) ?? [];

  const items = detailedChanges.map((change, index) => ({
    change,
    unit: unitKeys[index],
    id: `${unitKeys[index]}/${index}`,
  }));
  const rejected = items.filter((item) => undone.has(item.unit)).map((item) => item.change);
  // An undone change makes the page count unknown again.
  const overPages = rejected.length > 0 ? null : pagesOverLimit(selectionSummary);
  const selectionLine = selectionSummary
    ? formatSelectionSummary(
        overPages ? { ...selectionSummary, page_fit: 'skipped' } : selectionSummary,
        t,
        rejected.length > 0
      )
    : null;
  const keptCount = detailedChanges.length - rejected.length;
  const counts = keptSummary(diffSummary, rejected);
  const keptOf = (list: typeof items) => list.filter((item) => !undone.has(item.unit)).length;
  const toggleUndo = (unit: string) => {
    const next = new Set(undone);
    if (!next.delete(unit)) next.add(unit);
    setUndone(next);
    onUndoneChange?.([...next]);
  };
  const renderChanges = (list: typeof items, withKind = false) => (
    <ul className="divide-y divide-hairline">
      {list.map((item) => (
        <ChangeItem
          key={item.id}
          change={item.change}
          kind={
            withKind
              ? t(
                  `tailor.diffModal.${SECTIONS.find((s) => s.type === item.change.field_type)!.title}`
                )
              : entryName(resume, item.change.field_path)
          }
          highlight={highlighted}
          undone={undone.has(item.unit)}
          onToggleUndo={canUndo(item.change) ? () => toggleUndo(item.unit) : undefined}
          undoDisabled={isConfirming || actionsDisabled}
        />
      ))}
    </ul>
  );

  // The server marks an added skill or entry the master doesn't show as high confidence risk.
  const toCheck = items.filter((item) => item.change.confidence === 'high');
  const notes = [
    heavyMode && t('tailor.heavyWarning'),
    overPages &&
      t('tailor.diffModal.overLimit', { pages: overPages, max: selectionSummary?.max_pages ?? 1 }),
    refinementFailed(warnings) && t('tailor.diffModal.refinementFailed'),
  ].filter((note): note is string => Boolean(note));

  const totals: { label: string; value: number; tone: NoticeTone }[] = [
    { label: 'toCheck', value: counts.high_risk_changes, tone: 'warning' as const },
    { label: 'skillsAdded', value: counts.skills_added, tone: 'success' as const },
    { label: 'certificationsAdded', value: counts.certifications_added, tone: 'success' as const },
    { label: 'descriptionsModified', value: counts.descriptions_modified, tone: 'info' as const },
    { label: 'skillsRemoved', value: counts.skills_removed, tone: 'error' as const },
  ].filter((total) => total.value > 0);

  const sections = SECTIONS.map(({ type, title }) => ({
    type,
    title,
    list: items.filter((item) => item.change.field_type === type && !toCheck.includes(item)),
  })).filter((section) => section.list.length > 0);
  // The bar under the title: how much of the result is kept, by share. Orange is kept
  // but wants a look, green is kept, grey is undone.
  const checkKept = keptOf(toCheck);
  const meter = [
    { state: 'check', size: checkKept },
    { state: 'done', size: keptCount - checkKept },
    { state: 'ahead', size: rejected.length },
  ].filter((part) => part.size > 0);

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open && !isConfirming) {
          onClose();
        }
      }}
    >
      <DialogContent size="xl" initialFocusRef={bodyRef}>
        <DialogHeader>
          <DialogTitle>{t('tailor.diffModal.title')}</DialogTitle>
          <p className="text-sm text-ink-soft text-pretty">{t('tailor.diffModal.subtitle')}</p>
        </DialogHeader>

        <DialogBody className="p-0">
          {/* The review is the last step of the work that made it: the progress panel's
              bar, then one round mark per group down one line. */}
          <div ref={bodyRef} tabIndex={-1} className="outline-none">
            {(meter.length > 0 || totals.length > 0 || selectionLine || heavyMode) && (
              <div className="space-y-3 border-b border-hairline px-6 py-4">
                {meter.length > 0 && (
                  <span aria-hidden="true" className="flex gap-1">
                    {meter.map(({ state, size }) => (
                      <i
                        key={state}
                        className="step-block"
                        data-state={state}
                        style={{ flexGrow: size }}
                      />
                    ))}
                  </span>
                )}
                <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
                  {totals.length > 0 && (
                    <ul
                      aria-label={t('tailor.diffModal.summary')}
                      className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-ink"
                    >
                      {totals.map(({ label, value, tone }) => (
                        <li key={label} className="flex items-center gap-2">
                          <span
                            aria-hidden="true"
                            className="tone-mark"
                            data-size="dot"
                            data-tone={tone}
                          />
                          <span>
                            <b className="tabular-nums">{value}</b> {t(`tailor.diffModal.${label}`)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                  {selectionLine && (
                    <p className="font-mono text-xs uppercase tracking-wider text-ink-soft">
                      {selectionLine}
                    </p>
                  )}
                  {heavyMode && (
                    <p className="ms-auto font-mono text-xs font-bold uppercase tracking-wider text-ink">
                      {t('tailor.diffModal.heavyTag')}
                    </p>
                  )}
                </div>
              </div>
            )}

            <ol className="p-6">
              {(toCheck.length > 0 || notes.length > 0) && (
                <ReviewStep
                  mark={
                    <span aria-hidden="true" className="tone-mark" data-tone="warning">
                      <Warning className="size-4" />
                    </span>
                  }
                >
                  <section aria-labelledby="check-first-heading" className="space-y-2">
                    <h3 id="check-first-heading" className={STEP_TITLE}>
                      {t('tailor.diffModal.checkTitle')}
                    </h3>
                    {notes.map((note) => (
                      <p key={note} className="text-sm text-ink text-pretty">
                        {note}
                      </p>
                    ))}
                    {toCheck.length > 0 && (
                      <p className="text-sm text-ink text-pretty">
                        {t('tailor.diffModal.checkMessage')}
                      </p>
                    )}
                    {toCheck.length > 0 && renderChanges(toCheck, true)}
                  </section>
                </ReviewStep>
              )}

              {placements && placements.length > 0 && (
                <KeywordPlacementList
                  placements={placements}
                  resume={resume}
                  scoreChange={scoreChange}
                />
              )}

              {keywordPanel && (
                <ReviewStep
                  mark={
                    <span aria-hidden="true" className="step-mark">
                      <Plus />
                    </span>
                  }
                >
                  {keywordPanel}
                </ReviewStep>
              )}

              {sections.map(({ type, title, list }) => (
                <ChangeSection
                  key={type}
                  title={t(`tailor.diffModal.${title}`)}
                  count={list.length}
                  kept={keptOf(list)}
                  isExpanded={expandedSections.has(type)}
                  onToggle={() => toggleSection(type)}
                >
                  {renderChanges(list)}
                </ChangeSection>
              ))}
            </ol>
          </div>
        </DialogBody>

        {/* Pinned status: stays visible while the changes list scrolls */}
        {isConfirming && (
          <div className="shrink-0 border-t border-ink px-6 py-3">
            <ExtrasProgress progress={saving} />
          </div>
        )}
        {errorMessage && (
          <div className="shrink-0 space-y-2 border-t border-ink px-6 py-3">
            <Alert tone="error">{errorMessage}</Alert>
          </div>
        )}

        {/* Action buttons */}
        <DialogFooter className="flex-wrap justify-between max-sm:*:grow">
          <Button variant="outline" onClick={onReject} disabled={isConfirming || actionsDisabled}>
            <X className="w-4 h-4" />
            {t('tailor.diffModal.rejectButton')}
          </Button>
          <Button
            variant="success"
            onClick={() => onConfirm(rejected)}
            disabled={
              isConfirming || actionsDisabled || (detailedChanges.length > 0 && keptCount === 0)
            }
          >
            {isConfirming ? (
              <>
                <SpinnerGap className="w-4 h-4 animate-spin" />
                {t('common.saving')}
              </>
            ) : rejected.length > 0 ? (
              t('tailor.diffModal.saveKept', { count: keptCount })
            ) : (
              t('tailor.diffModal.confirmButton')
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** One group of the review: a round mark on the line, then what the group holds. */
function ReviewStep({
  mark,
  kept = false,
  children,
}: {
  mark: ReactNode;
  /** Something in the group is kept: the line below it is solid. */
  kept?: boolean;
  children: ReactNode;
}) {
  return (
    <li className="step-item" data-state={kept ? 'done' : undefined}>
      {mark}
      <div className="min-w-0">{children}</div>
    </li>
  );
}

// Helper component: collapsible change section
interface ChangeSectionProps {
  title: string;
  count: number;
  /** How many of the section's changes Save keeps. */
  kept: number;
  isExpanded: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}

function ChangeSection({ title, count, kept, isExpanded, onToggle, children }: ChangeSectionProps) {
  const Caret = isExpanded ? CaretDown : CaretRight;
  return (
    <ReviewStep
      kept={kept > 0}
      mark={
        // Green once the section keeps a change; an outline when every one is undone.
        <span aria-hidden="true" className="step-mark" data-state={kept > 0 ? 'done' : undefined}>
          <Check />
        </span>
      }
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={isExpanded}
        className="flex min-h-8 w-full items-center gap-3 text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-white"
      >
        <span className="text-base font-bold leading-tight text-ink">{title}</span>{' '}
        <span className="text-xs tabular-nums text-steel">
          ({kept === count ? count : `${kept}/${count}`})
        </span>
        <Caret aria-hidden="true" className="ms-auto size-4 shrink-0 text-steel" />
      </button>

      {isExpanded && children}
    </ReviewStep>
  );
}

/** The mark in front of a change: that it needs checking, or else what happened to it. */
const CHANGE_MARK: Record<
  ResumeFieldDiff['change_type'] | 'check',
  { icon: ComponentType<IconProps>; tone: NoticeTone }
> = {
  check: { icon: Warning, tone: 'warning' },
  added: { icon: Plus, tone: 'success' },
  removed: { icon: X, tone: 'error' },
  modified: { icon: PencilSimple, tone: 'info' },
};

// Helper component: change item
interface ChangeItemProps {
  change: ResumeFieldDiff;
  /** What it is a change to, where the section around it doesn't say. */
  kind?: string;
  /** Keywords to mark in the new text (forced keywords). */
  highlight?: string[];
  /** The user undid this change: the master's text stays. */
  undone?: boolean;
  /** Toggles Undo; absent when this change can't be undone on its own. */
  onToggleUndo?: () => void;
  undoDisabled?: boolean;
}

function ChangeItem({
  change,
  kind,
  highlight = [],
  undone = false,
  onToggleUndo,
  undoDisabled = false,
}: ChangeItemProps) {
  const { t } = useTranslations();
  const textId = useId();
  const { icon: Icon, tone } =
    CHANGE_MARK[change.confidence === 'high' ? 'check' : change.change_type];
  const removed = change.change_type === 'removed';

  return (
    <li className="flex items-start gap-3 py-3">
      <span
        aria-hidden="true"
        className="tone-mark"
        data-size="sm"
        data-tone={undone ? 'off' : tone}
      >
        <Icon className="size-3" />
      </span>
      <div id={textId} className="min-w-0 flex-1 space-y-1 text-sm">
        {kind && <p className="text-xs text-steel">{kind}</p>}
        {change.original_value && (
          <del
            className={cn(
              'block',
              undone
                ? 'text-ink no-underline'
                : cn('line-through', removed ? 'text-destructive' : 'text-steel')
            )}
          >
            {change.original_value}
          </del>
        )}
        {change.new_value && (
          <ins
            className={cn('block', undone ? 'text-steel line-through' : 'text-ink no-underline')}
          >
            {splitByKeywords(change.new_value, highlight).map((part, i) =>
              part.match ? (
                <mark key={i} className="bg-primary px-1 text-white">
                  {part.text}
                </mark>
              ) : (
                <span key={i}>{part.text}</span>
              )
            )}
          </ins>
        )}
      </div>
      {onToggleUndo && (
        <Button
          variant="outline"
          size="sm"
          aria-pressed={undone}
          aria-describedby={textId}
          onClick={onToggleUndo}
          disabled={undoDisabled}
          className="shrink-0"
        >
          {t('tailor.diffModal.undo')}
        </Button>
      )}
    </li>
  );
}

// Helper component: where each forced keyword landed
function KeywordPlacementList({
  placements,
  resume,
  scoreChange,
}: {
  placements: KeywordPlacement[];
  resume?: ResumeData | null;
  scoreChange?: { before: number; after: number } | null;
}) {
  const { t } = useTranslations();
  const where = (path: string) => {
    const location = locatePath(resume, path);
    if (location.kind === 'summary') return t('tailor.forceKeywords.where.summary');
    if (location.kind === 'skills') return t('tailor.forceKeywords.where.skills');
    if (location.kind === 'bullet')
      return t('tailor.forceKeywords.where.bullet', { entry: location.entry, line: location.line });
    return path;
  };
  return (
    <ReviewStep
      mark={
        <span aria-hidden="true" className="tone-mark" data-tone="info">
          <Info className="size-4" />
        </span>
      }
    >
      <section aria-labelledby="keyword-placements-heading" className="space-y-2">
        <h3 id="keyword-placements-heading" className={STEP_TITLE}>
          {t('tailor.forceKeywords.placementsTitle')}
        </h3>
        {scoreChange && (
          <p className="font-mono text-sm font-bold tabular-nums text-ink">
            {t('tailor.forceKeywords.scoreChange', {
              before: scoreChange.before.toFixed(1),
              after: scoreChange.after.toFixed(1),
            })}
          </p>
        )}
        <ul className="space-y-2">
          {placements.map((placement) => (
            <li key={placement.keyword} className="flex flex-wrap items-baseline gap-2 text-sm">
              <mark className="bg-primary px-1 font-mono text-xs text-white">
                {placement.keyword}
              </mark>
              <span className="text-ink">
                {placement.paths.length > 0
                  ? placement.paths.map(where).join(' · ')
                  : t('tailor.forceKeywords.nowhere')}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </ReviewStep>
  );
}
