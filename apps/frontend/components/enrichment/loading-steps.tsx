'use client';

import { SpinnerGap } from '@/components/ui/icons/spinner-gap';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { WorkingRow } from '@/components/progress/progress-steps';
import { MagnifyingGlass } from '@/components/ui/icons/magnifying-glass';
import { StatusIndicator } from '@/components/ui/status-indicator';
import { useTranslations } from '@/lib/i18n';

export function AnalyzingStep() {
  const { t } = useTranslations();
  return (
    <WorkingRow
      icon={MagnifyingGlass}
      motion="look"
      label={t('enrichment.loading.analyzingTitle')}
      description={t('enrichment.loading.analyzingDescription')}
    />
  );
}

export function GeneratingStep() {
  const { t } = useTranslations();
  return (
    <WorkingRow
      label={t('enrichment.loading.generatingTitle')}
      description={t('enrichment.loading.generatingDescription')}
    />
  );
}

export function ApplyingStep() {
  const { t } = useTranslations();
  return (
    <WorkingRow
      label={t('enrichment.loading.applyingTitle')}
      description={t('enrichment.loading.applyingDescription')}
    />
  );
}

interface CompleteStepProps {
  onClose: () => void | Promise<void>;
  updatedCount?: number;
  refreshFailed?: boolean;
  isRefreshing?: boolean;
}

export function CompleteStep({
  onClose,
  updatedCount,
  refreshFailed = false,
  isRefreshing = false,
}: CompleteStepProps) {
  const { t } = useTranslations();
  const hasUpdatedCount = updatedCount !== undefined;
  return (
    <div className="flex flex-col items-start gap-4 py-6">
      <StatusIndicator tone="ready">{t('enrichment.complete.title')}</StatusIndicator>
      <p className="max-w-[60ch] text-sm text-ink-soft text-pretty">
        {hasUpdatedCount
          ? updatedCount === 1
            ? t('enrichment.complete.updatedCountSingular', { count: updatedCount })
            : t('enrichment.complete.updatedCountPlural', { count: updatedCount })
          : t('enrichment.complete.updatedFallback')}
      </p>
      {refreshFailed && (
        <Alert
          tone="warning"
          className="max-w-md"
          title={t('enrichment.complete.refreshFailedTitle')}
        >
          {t('enrichment.complete.refreshFailed')}
        </Alert>
      )}
      <Button onClick={onClose} disabled={isRefreshing}>
        {isRefreshing && <SpinnerGap aria-hidden="true" className="animate-spin" />}
        {isRefreshing
          ? t('enrichment.complete.refreshing')
          : refreshFailed
            ? t('enrichment.complete.retryRefresh')
            : t('enrichment.complete.doneButton')}
      </Button>
    </div>
  );
}

interface NoImprovementsStepProps {
  onClose: () => void;
  summary?: string;
}

export function NoImprovementsStep({ onClose, summary }: NoImprovementsStepProps) {
  const { t } = useTranslations();
  return (
    <div className="flex flex-col items-start gap-4 py-6">
      <StatusIndicator tone="ready">{t('enrichment.noImprovements.title')}</StatusIndicator>
      <p className="max-w-[60ch] text-sm text-ink-soft text-pretty">
        {summary || t('enrichment.noImprovements.defaultDescription')}
      </p>
      <Button onClick={onClose}>{t('common.close')}</Button>
    </div>
  );
}

interface ErrorStepProps {
  error: string;
  onRetry: () => void;
  onClose: () => void;
}

export function ErrorStep({ error, onRetry, onClose }: ErrorStepProps) {
  const { t } = useTranslations();
  return (
    <div className="flex flex-col items-start gap-4 py-6">
      <StatusIndicator tone="error">{t('enrichment.error.title')}</StatusIndicator>
      <Alert tone="error" className="max-w-md">
        {error}
      </Alert>
      <div className="flex gap-3">
        <Button variant="outline" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button onClick={onRetry}>{t('common.retry')}</Button>
      </div>
    </div>
  );
}
