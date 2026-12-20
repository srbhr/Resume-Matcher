'use client';

import { useState, useEffect, useId, useMemo, useRef } from 'react';
import { Warning } from '@/components/ui/icons/warning';
import { X } from '@/components/ui/icons/x';
import { CaretDown } from '@/components/ui/icons/caret-down';
import { CaretRight } from '@/components/ui/icons/caret-right';
import { SpinnerGap } from '@/components/ui/icons/spinner-gap';
import { Button } from '@/components/ui/button';
import { Alert } from '@/components/ui/alert';
import { PanelHeader } from '@/components/ui/panel-header';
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
import { locatePath, splitByKeywords } from '@/lib/utils/resume-paths';

interface DiffPreviewModalProps {
  isOpen: boolean;
  isConfirming?: boolean;
  onClose: () => void;
  onReject: () => void;
  /** Saves the preview without the changes the user undid. */
  onConfirm: (rejected: ResumeFieldDiff[]) => void;
  diffSummary?: ResumeDiffSummary;
  detailedChanges?: ResumeFieldDiff[];
  errorMessage?: string;
  selectionSummary?: BulletSelectionSummary | null;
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
}

export function DiffPreviewModal({
  isOpen,
  isConfirming = false,
  onClose,
  onReject,
  onConfirm,
  diffSummary,
  detailedChanges,
  errorMessage,
  selectionSummary,
  heavyMode = false,
  keywordPanel,
  placements,
  resume,
  scoreChange,
  actionsDisabled = false,
}: DiffPreviewModalProps) {
  const { t } = useTranslations();
  const [expandedSections, setExpandedSections] = useState<Set<string>>(
    new Set(['summary', 'skills', 'descriptions', 'experience'])
  );

  // Changes the user undid, by unit key. A refreshed list (keywords applied) keeps
  // the choices whose changes are still in it.
  const unitKeys = useMemo(() => changeUnitKeys(detailedChanges ?? []), [detailedChanges]);
  const [undone, setUndone] = useState<ReadonlySet<string>>(() => new Set());
  const [undoneFor, setUndoneFor] = useState(detailedChanges);
  if (undoneFor !== detailedChanges) {
    setUndoneFor(detailedChanges);
    setUndone((previous) => new Set([...previous].filter((key) => unitKeys.includes(key))));
  }

  // Elapsed timer while confirming
  const [elapsed, setElapsed] = useState(0);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (isConfirming) {
      setElapsed(0);
      intervalRef.current = setInterval(() => setElapsed((s) => s + 1), 1000);
    } else {
      if (intervalRef.current) clearInterval(intervalRef.current);
      setElapsed(0);
    }
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [isConfirming]);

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
  const selectionLine = selectionSummary
    ? formatSelectionSummary(selectionSummary, t, rejected.length > 0)
    : null;
  const keptCount = detailedChanges.length - rejected.length;
  const counts = keptSummary(diffSummary, rejected);
  const keptOf = (list: typeof items) => list.filter((item) => !undone.has(item.unit)).length;
  const toggleUndo = (unit: string) =>
    setUndone((previous) => {
      const next = new Set(previous);
      if (!next.delete(unit)) next.add(unit);
      return next;
    });
  const renderChanges = (list: typeof items) =>
    list.map((item) => (
      <ChangeItem
        key={item.id}
        change={item.change}
        highlight={highlighted}
        undone={undone.has(item.unit)}
        onToggleUndo={canUndo(item.change) ? () => toggleUndo(item.unit) : undefined}
        undoDisabled={isConfirming || actionsDisabled}
      />
    ));

  // Group changes by type
  const ofType = (type: ResumeFieldDiff['field_type']) =>
    items.filter((item) => item.change.field_type === type);
  const summaryChanges = ofType('summary');
  const skillChanges = ofType('skill');
  const descChanges = ofType('description');
  const certChanges = ofType('certification');
  const experienceChanges = ofType('experience');
  const educationChanges = ofType('education');
  const projectChanges = ofType('project');
  const languageChanges = ofType('language');
  const awardChanges = ofType('award');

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
          <DialogTitle>{t('tailor.diffModal.title')}</DialogTitle>
          <p className="font-mono text-xs text-ink-soft">
            {'// '}
            {t('tailor.diffModal.subtitle')}
          </p>
          {heavyMode && (
            <p className="mt-1 w-fit border border-ink bg-ink px-2 py-1 font-mono text-xs uppercase tracking-wider text-white">
              {t('tailor.diffModal.heavyTag')}
            </p>
          )}
        </DialogHeader>

        <DialogBody className="space-y-4">
          {/* Summary cards */}
          <div className="border-2 border-ink bg-white p-4">
            <PanelHeader level="h3" title={t('tailor.diffModal.summary')} />

            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
              <StatCard
                label={t('tailor.diffModal.skillsAdded')}
                value={counts.skills_added}
                variant="success"
              />
              <StatCard
                label={t('tailor.diffModal.skillsRemoved')}
                value={counts.skills_removed}
                variant="warning"
              />
              <StatCard
                label={t('tailor.diffModal.certificationsAdded')}
                value={counts.certifications_added}
                variant="info"
              />
              <StatCard
                label={t('tailor.diffModal.descriptionsModified')}
                value={counts.descriptions_modified}
                variant="info"
              />
              <StatCard
                label={t('tailor.diffModal.highRiskChanges')}
                value={counts.high_risk_changes}
                variant={counts.high_risk_changes > 0 ? 'danger' : 'success'}
              />
            </div>

            {selectionLine && (
              <p className="mt-4 font-mono text-xs uppercase tracking-wider text-ink-soft">
                {selectionLine}
              </p>
            )}

            {counts.high_risk_changes > 0 && (
              <Alert
                tone="warning"
                className="mt-4"
                title={t('tailor.diffModal.warningTitle', {
                  count: counts.high_risk_changes,
                })}
              >
                {t('tailor.diffModal.warningMessage')}
              </Alert>
            )}

            {heavyMode && (
              <Alert tone="warning" className="mt-4">
                {t('tailor.heavyWarning')}
              </Alert>
            )}
          </div>

          {placements && placements.length > 0 && (
            <KeywordPlacementList
              placements={placements}
              resume={resume}
              scoreChange={scoreChange}
            />
          )}

          {keywordPanel}

          {/* Detailed changes list */}
          <div className="space-y-4">
            {/* Summary changes */}
            {summaryChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.summaryChanges')}
                count={summaryChanges.length}
                kept={keptOf(summaryChanges)}
                isExpanded={expandedSections.has('summary')}
                onToggle={() => toggleSection('summary')}
              >
                {renderChanges(summaryChanges)}
              </ChangeSection>
            )}

            {/* Skill changes */}
            {skillChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.skillChanges')}
                count={skillChanges.length}
                kept={keptOf(skillChanges)}
                isExpanded={expandedSections.has('skills')}
                onToggle={() => toggleSection('skills')}
              >
                {renderChanges(skillChanges)}
              </ChangeSection>
            )}

            {/* Experience changes */}
            {experienceChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.experienceChanges')}
                count={experienceChanges.length}
                kept={keptOf(experienceChanges)}
                isExpanded={expandedSections.has('experience')}
                onToggle={() => toggleSection('experience')}
              >
                {renderChanges(experienceChanges)}
              </ChangeSection>
            )}

            {/* Description changes */}
            {descChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.descriptionChanges')}
                count={descChanges.length}
                kept={keptOf(descChanges)}
                isExpanded={expandedSections.has('descriptions')}
                onToggle={() => toggleSection('descriptions')}
              >
                {renderChanges(descChanges)}
              </ChangeSection>
            )}

            {/* Education changes */}
            {educationChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.educationChanges')}
                count={educationChanges.length}
                kept={keptOf(educationChanges)}
                isExpanded={expandedSections.has('education')}
                onToggle={() => toggleSection('education')}
              >
                {renderChanges(educationChanges)}
              </ChangeSection>
            )}

            {/* Project changes */}
            {projectChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.projectChanges')}
                count={projectChanges.length}
                kept={keptOf(projectChanges)}
                isExpanded={expandedSections.has('project')}
                onToggle={() => toggleSection('project')}
              >
                {renderChanges(projectChanges)}
              </ChangeSection>
            )}

            {/* Certification changes */}
            {certChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.certificationChanges')}
                count={certChanges.length}
                kept={keptOf(certChanges)}
                isExpanded={expandedSections.has('certifications')}
                onToggle={() => toggleSection('certifications')}
              >
                {renderChanges(certChanges)}
              </ChangeSection>
            )}

            {/* Language changes */}
            {languageChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.languageChanges')}
                count={languageChanges.length}
                kept={keptOf(languageChanges)}
                isExpanded={expandedSections.has('languages')}
                onToggle={() => toggleSection('languages')}
              >
                {renderChanges(languageChanges)}
              </ChangeSection>
            )}

            {/* Award changes */}
            {awardChanges.length > 0 && (
              <ChangeSection
                title={t('tailor.diffModal.awardChanges')}
                count={awardChanges.length}
                kept={keptOf(awardChanges)}
                isExpanded={expandedSections.has('awards')}
                onToggle={() => toggleSection('awards')}
              >
                {renderChanges(awardChanges)}
              </ChangeSection>
            )}
          </div>
        </DialogBody>

        {/* Pinned status: stays visible while the changes list scrolls */}
        {errorMessage && (
          <div className="shrink-0 space-y-2 border-t border-ink px-6 py-3">
            <Alert tone="error">{errorMessage}</Alert>
          </div>
        )}

        {/* Action buttons */}
        <DialogFooter className="justify-between">
          <Button variant="outline" onClick={onReject} disabled={isConfirming || actionsDisabled}>
            <X className="w-4 h-4" />
            {t('tailor.diffModal.rejectButton')}
          </Button>
          <div className="flex items-center gap-3">
            {isConfirming && elapsed > 0 && (
              <span className="font-mono text-xs tabular-nums text-ink-soft">{elapsed}s</span>
            )}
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
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Helper component: stat card
interface StatCardProps {
  label: string;
  value: number;
  variant: 'success' | 'warning' | 'danger' | 'info';
}

function StatCard({ label, value, variant }: StatCardProps) {
  const colors = {
    success: 'border-success bg-success-tint text-success',
    warning: 'border-warning bg-warning-tint text-warning-text',
    danger: 'border-destructive bg-destructive-tint text-destructive',
    info: 'border-primary bg-info-tint text-primary-text',
  };

  return (
    <div className={`border-2 p-3 ${colors[variant]}`}>
      <div className="font-mono text-2xl font-bold tabular-nums">{value}</div>
      <div className="font-mono text-xs uppercase tracking-wider mt-1">{label}</div>
    </div>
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
  return (
    <div className="border-2 border-ink bg-white">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={isExpanded}
        className="flex w-full items-center justify-between p-3 transition-colors hover:bg-panel focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
      >
        <div className="flex items-center gap-2">
          {isExpanded ? <CaretDown className="size-4" /> : <CaretRight className="size-4" />}
          <span className="font-mono text-sm font-bold uppercase tracking-wider tabular-nums">
            {title} ({kept === count ? count : `${kept}/${count}`})
          </span>
        </div>
      </button>

      {isExpanded && <div className="space-y-3 border-t-2 border-ink p-4">{children}</div>}
    </div>
  );
}

// Helper component: change item
interface ChangeItemProps {
  change: ResumeFieldDiff;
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
  highlight = [],
  undone = false,
  onToggleUndo,
  undoDisabled = false,
}: ChangeItemProps) {
  const { t } = useTranslations();
  const textId = useId();
  // Background tint + leading glyph instead of left-stripe borders.
  // Side-stripe borders are an impeccable absolute_ban (BAN 1) — the most
  // overused dashboard "design touch". The leading +/-/~ glyph carries the
  // semantic load and the bg tint reinforces it.
  const typeBackgrounds = {
    added: 'bg-success-tint',
    removed: 'bg-destructive-tint',
    modified: 'bg-info-tint',
  };

  const typeGlyphColors = {
    added: 'text-success',
    removed: 'text-destructive',
    modified: 'text-primary-text',
  };

  const typeLabels = {
    added: '+',
    removed: '-',
    modified: '~',
  };

  return (
    <div
      className={`border border-ink p-3 ${undone ? 'bg-paper' : typeBackgrounds[change.change_type]}`}
    >
      <div className="flex items-start gap-2">
        <span
          className={`font-mono text-base font-bold uppercase tracking-wider ${typeGlyphColors[change.change_type]}`}
          aria-hidden="true"
        >
          {typeLabels[change.change_type]}
        </span>
        <div id={textId} className="flex-1">
          {change.original_value && (
            <del
              className={`mb-1 block text-sm ${undone ? 'text-ink no-underline' : 'text-destructive line-through'}`}
            >
              {change.original_value}
            </del>
          )}
          {change.new_value && (
            <ins
              className={`block text-sm ${undone ? 'text-steel line-through' : 'text-ink-soft no-underline'}`}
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
        {change.change_type === 'added' && change.confidence === 'high' && (
          <Warning
            role="img"
            aria-label={t('tailor.diffModal.highRiskChanges')}
            className="size-4 shrink-0 text-warning-text"
          />
        )}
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
      </div>
    </div>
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
    <section
      aria-labelledby="keyword-placements-heading"
      className="border-2 border-primary bg-info-tint p-4"
    >
      <h3
        id="keyword-placements-heading"
        className="mb-3 font-mono text-sm font-bold uppercase tracking-wider text-primary-text"
      >
        {t('tailor.forceKeywords.placementsTitle')}
      </h3>
      {scoreChange && (
        <p className="mb-3 font-mono text-sm font-bold tabular-nums text-ink">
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
  );
}
