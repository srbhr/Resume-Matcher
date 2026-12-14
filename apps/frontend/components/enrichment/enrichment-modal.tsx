'use client';

import { useEffect, useId, useRef, useState } from 'react';
import { X } from '@/components/ui/icons/x';
import { Button } from '@/components/ui/button';
import { useEnrichmentWizard } from '@/hooks/use-enrichment-wizard';
import { useTranslations } from '@/lib/i18n';
import { useOperationOwner } from '@/hooks/use-operation-owner';
import {
  AnalyzingStep,
  GeneratingStep,
  ApplyingStep,
  CompleteStep,
  NoImprovementsStep,
  ErrorStep,
} from './loading-steps';
import { QuestionStep } from './question-step';
import { PreviewStep } from './preview-step';

interface EnrichmentModalProps {
  resumeId: string;
  isOpen: boolean;
  onClose: () => void;
  onComplete: () => Promise<boolean>;
}

export function EnrichmentModal({ resumeId, isOpen, onClose, onComplete }: EnrichmentModalProps) {
  const { t } = useTranslations();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [refreshFailed, setRefreshFailed] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const { begin, isCurrent, invalidate } = useOperationOwner(resumeId);

  const {
    state,
    startAnalysis,
    setAnswer,
    nextQuestion,
    prevQuestion,
    generateEnhancements,
    applyChanges,
    reset,
    retry,
    currentQuestion,
    currentItem,
    isLastQuestion,
    isFirstQuestion,
    totalQuestions,
  } = useEnrichmentWizard(resumeId);

  // Handle dialog open/close
  useEffect(() => {
    if (isOpen) {
      dialogRef.current?.showModal();
      document.body.style.overflow = 'hidden';
      // Start analysis when modal opens
      if (state.step === 'idle') {
        void startAnalysis();
      }
    } else {
      dialogRef.current?.close();
      document.body.style.overflow = 'auto';
    }

    const dialog = dialogRef.current;
    return () => {
      document.body.style.overflow = 'auto';
      if (dialog?.open) {
        dialog.close();
      }
    };
  }, [isOpen, state.step, startAnalysis]);

  useEffect(() => {
    if (!isOpen) {
      invalidate();
      reset();
      setRefreshFailed(false);
      setIsRefreshing(false);
    }
  }, [isOpen, invalidate, reset]);

  // Handle close
  const handleClose = () => {
    // Keep the acknowledged apply observable until its refresh settles.
    if (isRefreshing) return;
    invalidate();
    setRefreshFailed(false);
    setIsRefreshing(false);
    reset();
    onClose();
  };

  // Handle complete
  const handleComplete = async () => {
    const token = begin();
    if (token === null) return;
    setRefreshFailed(false);
    setIsRefreshing(true);
    try {
      const refreshed = await onComplete();
      if (!isCurrent(token) || !refreshed) return;
      reset();
    } catch {
      if (isCurrent(token)) setRefreshFailed(true);
    } finally {
      if (isCurrent(token)) setIsRefreshing(false);
    }
  };

  // Handle backdrop click
  const handleBackdropClick = (e: React.MouseEvent) => {
    if (e.target === dialogRef.current) {
      // Only allow closing in certain states
      if (['idle', 'complete', 'error', 'no-improvements'].includes(state.step)) {
        handleClose();
      }
    }
  };

  // Handle ESC key
  const handleCancel = (e: React.SyntheticEvent<HTMLDialogElement, Event>) => {
    // Prevent closing during loading states
    if (isRefreshing || ['analyzing', 'generating', 'applying'].includes(state.step)) {
      e.preventDefault();
    } else {
      handleClose();
    }
  };

  // Handle finish questions - generate enhancements
  const handleFinishQuestions = () => {
    void generateEnhancements();
  };

  if (!isOpen) return null;

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 w-full h-full p-0 m-0 max-w-none max-h-none bg-transparent border-none"
      onClick={handleBackdropClick}
      onCancel={handleCancel}
    >
      {/* Backdrop */}
      <div className="absolute inset-0 bg-overlay" />

      {/* Modal container - 80% viewport with padding */}
      <div className="absolute inset-0 flex items-center justify-center p-4 sm:p-8">
        <div className="relative w-full h-full max-w-[1200px] bg-white border border-ink shadow-sw-lg flex flex-col overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between px-6 py-4 border-b border-ink bg-paper">
            <h2
              id={titleId}
              className="font-serif text-2xl font-bold uppercase leading-tight tracking-tight text-balance text-ink"
            >
              {t('enrichment.title')}
            </h2>
            {/* Only show close button in non-loading states */}
            {!['analyzing', 'generating', 'applying'].includes(state.step) && (
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={handleClose}
                disabled={isRefreshing}
                aria-label={t('common.close')}
                title={t('common.close')}
              >
                <X aria-hidden="true" />
              </Button>
            )}
          </div>

          {/* Content */}
          <div className="flex-1 overflow-hidden p-6">{renderStep()}</div>
        </div>
      </div>
    </dialog>
  );

  function renderStep() {
    switch (state.step) {
      case 'idle':
      case 'analyzing':
        return <AnalyzingStep />;

      case 'questions':
        if (!currentQuestion) {
          return <AnalyzingStep />;
        }
        return (
          <QuestionStep
            question={currentQuestion}
            item={currentItem}
            answer={state.answers[currentQuestion.question_id] || ''}
            questionNumber={state.currentQuestionIndex + 1}
            totalQuestions={totalQuestions}
            onAnswer={(answer) => setAnswer(currentQuestion.question_id, answer)}
            onNext={nextQuestion}
            onPrev={prevQuestion}
            onFinish={handleFinishQuestions}
            isFirst={isFirstQuestion}
            isLast={isLastQuestion}
          />
        );

      case 'generating':
        return <GeneratingStep />;

      case 'preview':
        return (
          <PreviewStep
            enhancements={state.preview}
            errors={state.itemErrors}
            onApply={applyChanges}
            onCancel={handleClose}
          />
        );

      case 'applying':
        return <ApplyingStep />;

      case 'complete':
        return (
          <CompleteStep
            onClose={handleComplete}
            updatedCount={state.preview.length}
            refreshFailed={refreshFailed}
            isRefreshing={isRefreshing}
          />
        );

      case 'no-improvements':
        return (
          <NoImprovementsStep onClose={handleClose} summary={state.analysisSummary || undefined} />
        );

      case 'error':
        return (
          <ErrorStep
            error={state.error || t('enrichment.error.unexpected')}
            onRetry={retry}
            onClose={handleClose}
          />
        );

      default:
        return null;
    }
  }
}
