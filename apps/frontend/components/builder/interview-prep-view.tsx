'use client';

import * as React from 'react';
import { CaretDown } from '@/components/ui/icons/caret-down';
import { GeneratePrompt } from './generate-prompt';
import type {
  InterviewPrepData,
  InterviewPrepQuestion,
  InterviewPrepSkillGap,
} from '@/components/common/resume_previewer_context';
import { FadePresence } from '@/components/common/presence';
import { Alert } from '@/components/ui/alert';
import { EmptyState } from '@/components/ui/empty-state';
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from '@/components/ui/collapsible';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';
import { useTranslations } from '@/lib/i18n';
import {
  EMPTY_PRACTICE,
  practiceKeys,
  readInterviewPractice,
  writeInterviewPractice,
  type InterviewPractice,
} from '@/lib/utils/interview-practice-storage';

const LABEL = 'font-mono text-xs font-bold uppercase tracking-wider text-ink-soft';

function StringList({ items }: { items: string[] }) {
  if (!items.length) return null;
  return (
    <ul className="space-y-2">
      {items.map((item, index) => (
        <li key={`${item}-${index}`} className="flex gap-2 text-sm leading-relaxed text-ink-soft">
          <span aria-hidden="true" className="mt-2 size-1 shrink-0 bg-ink" />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

function BriefSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3 border-t border-ink pt-4">
      <h3 className={LABEL}>{title}</h3>
      {children}
    </section>
  );
}

function SkillGapList({ items }: { items: InterviewPrepSkillGap[] }) {
  const { t } = useTranslations();
  if (!items.length) return null;
  return (
    <ul className="space-y-4">
      {items.map((item, index) => (
        <li key={`${item.skill}-${index}`} className="space-y-1">
          <p className="font-mono text-sm font-bold uppercase text-ink">{item.skill}</p>
          <p className="text-sm text-ink-soft">
            <span className="font-mono text-xs font-bold uppercase text-steel">
              {t('interviewPrep.whyItMatters')}:{' '}
            </span>
            {item.why_it_matters}
          </p>
          <p className="text-sm text-ink-soft">
            <span className="font-mono text-xs font-bold uppercase text-steel">
              {t('interviewPrep.preparationSuggestion')}:{' '}
            </span>
            {item.preparation_suggestion}
          </p>
        </li>
      ))}
    </ul>
  );
}

interface InterviewBriefProps {
  /** The tailored resume's title: the role and company it was made for. */
  title: string | null;
  keywords: string[] | null;
  jobDescription: string | null;
  prep: InterviewPrepData | null;
}

/**
 * The left half of interview prep: what you are preparing for. The job (its
 * title, the keywords it asks for, the full description on request), then, once
 * generated, where you are strong, where to prepare and the points to make.
 */
export function InterviewBrief({ title, keywords, jobDescription, prep }: InterviewBriefProps) {
  const { t } = useTranslations();
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <p className={LABEL}>{t('interviewPrep.brief.preparingFor')}</p>
        <h2 className="font-serif text-xl font-bold leading-tight text-ink text-balance">
          {title || t('interviewPrep.title')}
        </h2>
      </div>

      {(keywords?.length || jobDescription) && (
        <BriefSection title={t('interviewPrep.brief.lookingFor')}>
          {keywords && keywords.length > 0 && (
            <ul className="flex flex-wrap gap-2">
              {keywords.map((keyword) => (
                <li
                  key={keyword}
                  className="border border-ink bg-white px-2 py-1 font-mono text-xs text-ink"
                >
                  {keyword}
                </li>
              ))}
            </ul>
          )}
          {jobDescription && (
            <Collapsible className="border border-ink bg-white">
              <CollapsibleTrigger className="group flex w-full items-center justify-between gap-4 px-3 py-2 text-start font-mono text-xs font-bold uppercase tracking-wider text-ink-soft hover:bg-panel focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary">
                {t('interviewPrep.brief.fullDescription')}
                <CaretDown
                  aria-hidden="true"
                  className="size-4 text-steel transition-transform group-data-open:rotate-180"
                />
              </CollapsibleTrigger>
              {/* The box is drawn inside: a closed until-found panel keeps its own box. */}
              <CollapsiblePanel hiddenUntilFound>
                <div className="max-h-80 overflow-y-auto border-t border-ink p-3 whitespace-pre-wrap text-sm leading-relaxed text-ink-soft">
                  {jobDescription}
                </div>
              </CollapsiblePanel>
            </Collapsible>
          )}
        </BriefSection>
      )}

      {prep ? (
        <>
          {prep.role_fit_analysis.length > 0 && (
            <BriefSection title={t('interviewPrep.brief.strong')}>
              <StringList items={prep.role_fit_analysis} />
            </BriefSection>
          )}
          {prep.skill_gaps.length > 0 && (
            <BriefSection title={t('interviewPrep.brief.prepare')}>
              <SkillGapList items={prep.skill_gaps} />
            </BriefSection>
          )}
          {prep.talking_points.length > 0 && (
            <BriefSection title={t('interviewPrep.brief.points')}>
              <StringList items={prep.talking_points} />
            </BriefSection>
          )}
        </>
      ) : (
        <p className="max-w-[60ch] text-sm text-ink-soft text-pretty">
          {t('interviewPrep.brief.pending')}
        </p>
      )}
    </div>
  );
}

function QuestionRow({
  item,
  id,
  practised,
  note,
  onPractised,
  onNote,
}: {
  item: InterviewPrepQuestion;
  id: string;
  practised: boolean;
  note: string;
  onPractised: (value: boolean) => void;
  onNote: (value: string) => void;
}) {
  const { t } = useTranslations();
  // Answer points stay closed so the question can be tried first.
  const [showPoints, setShowPoints] = React.useState(false);
  // Open while a note exists (stored notes load after mount) until toggled.
  const [notesOpen, setNotesOpen] = React.useState<boolean | null>(null);
  const showNotes = notesOpen ?? Boolean(note);
  return (
    <li className="space-y-3 p-4">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <p
            id={`${id}-question`}
            className={cn(
              'font-serif text-base font-bold leading-snug text-ink',
              practised && 'text-ink-soft'
            )}
          >
            {item.question}
          </p>
          {item.focus_area && (
            <p className="font-mono text-xs uppercase tracking-wide text-steel">
              {t('interviewPrep.focusArea')}: {item.focus_area}
            </p>
          )}
        </div>
        <label className="flex shrink-0 cursor-pointer items-center gap-2 font-mono text-xs uppercase tracking-wide text-ink">
          {/* Named with its question, so a list of the page's controls tells them apart. */}
          <input
            type="checkbox"
            checked={practised}
            onChange={(e) => onPractised(e.target.checked)}
            aria-labelledby={`${id}-practised ${id}-question`}
            className="size-4 accent-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
          />
          <span id={`${id}-practised`}>{t('interviewPrep.practice.practised')}</span>
        </label>
      </div>

      {/* Both buttons share a row, so each disclosure's box is display: contents and its
          panel is ordered after the buttons, at full width. */}
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {item.suggested_answer_points.length > 0 && (
          <Collapsible open={showPoints} onOpenChange={setShowPoints} className="contents">
            <CollapsibleTrigger
              aria-describedby={`${id}-question`}
              className="font-mono text-xs uppercase tracking-wide text-primary-text underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              {showPoints
                ? t('interviewPrep.practice.hidePoints')
                : t('interviewPrep.practice.showPoints')}
            </CollapsibleTrigger>
            <CollapsiblePanel className="order-last mt-2 basis-full border-s-2 border-ink ps-3">
              <p className="mb-2 font-mono text-xs font-bold uppercase text-steel">
                {t('interviewPrep.suggestedAnswerPoints')}
              </p>
              <StringList items={item.suggested_answer_points} />
            </CollapsiblePanel>
          </Collapsible>
        )}
        <Collapsible open={showNotes} onOpenChange={setNotesOpen} className="contents">
          <CollapsibleTrigger
            aria-describedby={`${id}-question`}
            className="font-mono text-xs uppercase tracking-wide text-primary-text underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            {t('interviewPrep.practice.notes')}
          </CollapsibleTrigger>
          <CollapsiblePanel className="order-last mt-2 basis-full">
            <Textarea
              aria-label={`${t('interviewPrep.practice.notesLabel')}: ${item.question}`}
              value={note}
              onChange={(e) => {
                // Keep the field open while its text is cleared.
                setNotesOpen(true);
                onNote(e.target.value);
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') e.stopPropagation();
              }}
              className="min-h-20 text-sm"
            />
          </CollapsiblePanel>
        </Collapsible>
      </div>
    </li>
  );
}

interface InterviewPrepViewProps {
  interviewPrep: InterviewPrepData | null;
  isGenerating: boolean;
  error?: string | null;
  onGenerate: () => void;
  isTailoredResume: boolean;
  canGenerate?: boolean;
  unavailableMessage?: string | null;
  /** Keys practice marks and notes in this browser; none are kept without it. */
  resumeId?: string | null;
  className?: string;
}

/**
 * The right half of interview prep: practice. Before generation, the prompt to
 * generate, on the cross field. After it, only the questions, in two groups, each
 * with its answer points closed (try first), a Practised mark and a note.
 */
/**
 * One resume's practice marks and notes, kept in this browser for the questions
 * on screen (`keys`) only, so none outlive a regenerated set. Read after mount
 * (the server render has no storage), and again when the questions change: a
 * regenerate clears the stored marks first.
 */
function useInterviewPractice(
  resumeId: string | null | undefined,
  keys: readonly string[],
  questions: unknown
) {
  const [practice, setPractice] = React.useState<InterviewPractice>(EMPTY_PRACTICE);
  const [saveFailed, setSaveFailed] = React.useState(false);

  React.useEffect(() => {
    setPractice(resumeId ? readInterviewPractice(resumeId) : EMPTY_PRACTICE);
  }, [resumeId, questions]);

  const save = (next: InterviewPractice) => {
    const kept: InterviewPractice = {
      practised: next.practised.filter((key) => keys.includes(key)),
      notes: Object.fromEntries(
        Object.entries(next.notes).filter(([key, note]) => note && keys.includes(key))
      ),
    };
    setPractice(kept);
    if (resumeId) setSaveFailed(!writeInterviewPractice(resumeId, kept));
  };

  return {
    practice,
    saveFailed,
    done: keys.filter((key) => practice.practised.includes(key)).length,
    setPractised: (key: string, value: boolean) =>
      save({
        ...practice,
        practised: value
          ? [...practice.practised.filter((k) => k !== key), key]
          : practice.practised.filter((k) => k !== key),
      }),
    setNote: (key: string, value: string) =>
      save({ ...practice, notes: { ...practice.notes, [key]: value } }),
  };
}

export function InterviewPrepView({
  interviewPrep,
  isGenerating,
  error,
  onGenerate,
  isTailoredResume,
  canGenerate = true,
  unavailableMessage,
  resumeId,
  className,
}: InterviewPrepViewProps) {
  const { t } = useTranslations();
  const groups: Array<{
    key: string;
    title: string;
    items: InterviewPrepQuestion[];
    keys: string[];
  }> = [
    {
      key: 'resume',
      title: t('interviewPrep.sections.resumeQuestions'),
      items: interviewPrep?.resume_questions ?? [],
    },
    {
      key: 'project',
      title: t('interviewPrep.sections.projectFollowUps'),
      items: interviewPrep?.project_follow_ups ?? [],
    },
  ].map((group) => ({
    ...group,
    keys: practiceKeys(
      group.key,
      group.items.map((q) => q.question)
    ),
  }));
  const allKeys = groups.flatMap((g) => g.keys);
  const { practice, saveFailed, done, setPractised, setNote } = useInterviewPractice(
    resumeId,
    allKeys,
    interviewPrep
  );

  if (!interviewPrep) {
    const ready = isTailoredResume && canGenerate;
    return (
      <div className={cn(ready && 'p-6', className)}>
        <FadePresence show={Boolean(error)}>
          <Alert tone="error" className="mb-4">
            {error}
          </Alert>
        </FadePresence>
        {isTailoredResume && !canGenerate ? (
          <EmptyState
            title={t('interviewPrep.unavailableTitle')}
            description={unavailableMessage ?? t('interviewPrep.missingContextDescription')}
          />
        ) : (
          <GeneratePrompt
            type="interview-prep"
            variant={ready ? 'field' : 'plain'}
            isGenerating={isGenerating}
            onGenerate={onGenerate}
            isTailoredResume={isTailoredResume}
          />
        )}
      </div>
    );
  }

  return (
    <div className={cn('space-y-6 p-6', className)}>
      <FadePresence show={Boolean(error)}>
        <Alert tone="error">{error}</Alert>
      </FadePresence>
      {isTailoredResume && !canGenerate && (
        <Alert tone="warning">
          {unavailableMessage ?? t('interviewPrep.missingContextDescription')}
        </Alert>
      )}

      <div className="space-y-1">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 className="font-serif text-xl font-bold text-ink">
            {t('interviewPrep.practice.title')}
          </h2>
          <p className="font-mono text-xs uppercase tracking-wide text-ink-soft tabular-nums">
            {t('interviewPrep.practice.progress', { done, total: allKeys.length })}
          </p>
        </div>
        <p className="text-xs text-steel">{t('interviewPrep.practice.localNote')}</p>
        {saveFailed && (
          <p role="status" className="text-xs text-warning-text">
            {t('interviewPrep.practice.saveFailed')}
          </p>
        )}
      </div>

      {groups
        .filter((g) => g.items.length > 0)
        .map((group) => (
          <section key={group.key} className="space-y-2">
            <h3 className={LABEL}>{group.title}</h3>
            <ul className="divide-y divide-ink border border-ink bg-white">
              {group.items.map((item, index) => {
                const key = group.keys[index];
                return (
                  <QuestionRow
                    key={key}
                    id={`interview-${group.key}-${index}`}
                    item={item}
                    practised={practice.practised.includes(key)}
                    note={practice.notes[key] ?? ''}
                    onPractised={(value) => setPractised(key, value)}
                    onNote={(value) => setNote(key, value)}
                  />
                );
              })}
            </ul>
          </section>
        ))}
    </div>
  );
}
