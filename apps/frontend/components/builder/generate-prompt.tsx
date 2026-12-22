'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/ui/empty-state';
import { WorkingRow } from '@/components/progress/working-row';
import { useTranslations } from '@/lib/i18n';

export interface GeneratePromptProps {
  /** Type of content to generate */
  type: 'cover-letter' | 'outreach' | 'interview-prep';
  /** Whether generation is in progress */
  isGenerating: boolean;
  /** Callback to trigger generation */
  onGenerate: () => void;
  /** Whether this is a tailored resume (has job context) */
  isTailoredResume: boolean;
  /** field: the prompt on a plate over the cross field, a surface waiting for work */
  variant?: 'plain' | 'field';
  /** Additional class names */
  className?: string;
}

/** What each one says while it is written: `progress.working.{key}`. */
const WORKING_KEY = {
  'cover-letter': 'coverLetter',
  outreach: 'outreach',
  'interview-prep': 'interviewPrep',
} as const;

export function GeneratePrompt({
  type,
  isGenerating,
  onGenerate,
  isTailoredResume,
  variant = 'plain',
  className,
}: GeneratePromptProps) {
  const { t } = useTranslations();
  // The working row takes the Generate key's place, so a failed request would leave
  // keyboard focus nowhere: it goes back to the key that returns.
  const generateRef = React.useRef<HTMLButtonElement>(null);
  const wasGenerating = React.useRef(false);
  React.useEffect(() => {
    if (wasGenerating.current && !isGenerating && document.activeElement === document.body) {
      generateRef.current?.focus();
    }
    wasGenerating.current = isGenerating;
  }, [isGenerating]);
  const isOutreach = type === 'outreach';
  const isInterviewPrep = type === 'interview-prep';
  const title = isInterviewPrep
    ? t('interviewPrep.title')
    : isOutreach
      ? t('outreach.title')
      : t('coverLetter.title');

  // Show a different message if resume is not tailored
  if (!isTailoredResume) {
    return (
      <EmptyState
        className={className}
        title={t('builder.generatePrompt.notAvailableTitle', { title })}
        description={t('builder.generatePrompt.notAvailableDescription', { title })}
        action={
          <p className="font-mono text-xs uppercase tracking-wider text-ink-soft">
            {t('builder.generatePrompt.goToDashboard')}
          </p>
        }
      />
    );
  }

  return (
    <EmptyState
      variant={variant}
      className={className}
      title={t('builder.generatePrompt.generateTitle', { title })}
      description={
        isInterviewPrep
          ? t('builder.generatePrompt.interviewPrepDescription')
          : isOutreach
            ? t('builder.generatePrompt.outreachDescription')
            : t('builder.generatePrompt.coverLetterDescription')
      }
      action={
        <div className="flex flex-col items-start gap-3">
          {isGenerating ? (
            <WorkingRow label={t(`progress.working.${WORKING_KEY[type]}`)} />
          ) : (
            <Button ref={generateRef} onClick={onGenerate}>
              {t('builder.generatePrompt.generateButton', { title })}
            </Button>
          )}
          <p className="font-mono text-xs text-steel">
            {isInterviewPrep
              ? t('builder.generatePrompt.interviewPrepFooter')
              : isOutreach
                ? t('builder.generatePrompt.outreachFooter')
                : t('builder.generatePrompt.coverLetterFooter')}
          </p>
        </div>
      }
    />
  );
}
