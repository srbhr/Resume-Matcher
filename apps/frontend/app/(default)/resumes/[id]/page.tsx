'use client';

import React, { useEffect, useMemo, useState, useRef, useLayoutEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { BackLink } from '@/components/ui/back-link';
import { cn } from '@/lib/utils';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { Desk } from '@/components/ui/desk';
import { Input } from '@/components/ui/input';
import { PageFrame } from '@/components/ui/page-frame';
import { PageHeader } from '@/components/ui/page-header';
import { StatusIndicator } from '@/components/ui/status-indicator';
import { toast } from '@/components/ui/toast';
import { DefaultBadge } from '@/components/common/default-badge';
import Resume, { type ResumeData } from '@/components/dashboard/resume-component';
import { PaginatedPreview } from '@/components/preview';
import {
  fetchResume,
  downloadResumePdf,
  getResumePdfUrl,
  deleteResume,
  retryProcessing,
  renameResume,
  setDefaultMasterResume,
  duplicateResume,
} from '@/lib/api/resume';
import { ApiError } from '@/lib/api/client';
import { useStatusCache } from '@/lib/context/status-cache';
import { NotePencil } from '@/components/ui/icons/note-pencil';
import { DownloadSimple } from '@/components/ui/icons/download-simple';
import { SpinnerGap } from '@/components/ui/icons/spinner-gap';
import { PencilSimple } from '@/components/ui/icons/pencil-simple';
import { Chats } from '@/components/ui/icons/chats';
import { Copy } from '@/components/ui/icons/copy';
import { EnrichmentModal } from '@/components/enrichment/enrichment-modal';
import { AgentPromptDialog } from '@/components/agent/agent-prompt-dialog';
import { useTranslations } from '@/lib/i18n';
import { processingErrorKey } from '@/lib/processing-errors';
import { withLocalizedDefaultSections } from '@/lib/utils/section-helpers';
import { isSameResumeData } from '@/lib/utils/resume-draft-storage';
import { useAgentRefresh } from '@/hooks/use-agent-refresh';
import { useResumePhoto } from '@/hooks/use-resume-photo';
import { useLanguage } from '@/lib/context/language-context';
import { downloadBlobAsFile, openUrlInNewTab, sanitizeFilename } from '@/lib/utils/download';
import { isImeComposing } from '@/lib/utils/keyboard';
import { useOperationOwner } from '@/hooks/use-operation-owner';
import { DEFAULT_TEMPLATE_SETTINGS, type TemplateSettings } from '@/lib/types/template-settings';

type ProcessingStatus = 'pending' | 'processing' | 'ready' | 'failed';

export default function ResumeViewerPage() {
  const { t } = useTranslations();
  const translationsRef = useRef(t);
  useLayoutEffect(() => {
    translationsRef.current = t;
  }, [t]);
  const { uiLanguage } = useLanguage();
  const params = useParams();
  const router = useRouter();
  const {
    status: systemStatus,
    incrementResumes,
    decrementResumes,
    setHasMasterResume,
  } = useStatusCache();
  // Agent mode: Enhance shows a prompt for the user's coding agent instead.
  const agentMode = Boolean(systemStatus?.agent_mode);
  const [resumeData, setResumeData] = useState<ResumeData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // Why the AI couldn't read this resume (lib/processing-errors), shown under the error.
  const [failureReason, setFailureReason] = useState<string | null>(null);
  const [processingStatus, setProcessingStatus] = useState<ProcessingStatus | null>(null);
  const [isMasterResume, setIsMasterResume] = useState(false);
  const [isDefaultMaster, setIsDefaultMaster] = useState(false);
  const [isSettingDefault, setIsSettingDefault] = useState(false);
  const [isDuplicating, setIsDuplicating] = useState(false);
  const [duplicateError, setDuplicateError] = useState<string | null>(null);
  const [showSetDefaultSuccessDialog, setShowSetDefaultSuccessDialog] = useState(false);
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);
  const [showDeleteSuccessDialog, setShowDeleteSuccessDialog] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [renameError, setRenameError] = useState<string | null>(null);
  const [setDefaultError, setSetDefaultError] = useState<string | null>(null);
  const [showEnrichmentModal, setShowEnrichmentModal] = useState(false);
  const [isRetrying, setIsRetrying] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [resumeTitle, setResumeTitle] = useState<string | null>(null);
  const renameBusyRef = useRef(false);
  // Bumped when a rename starts and ends: an agent check that overlapped one
  // must not put the old title back.
  const titleWritesRef = useRef(0);
  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [editingTitleValue, setEditingTitleValue] = useState('');
  const [isTailoredResume, setIsTailoredResume] = useState(false);
  // The resume's own formatting (saved in the builder), so this page and its PDF
  // match the builder. A resume never formatted shows the defaults.
  const [templateSettings, setTemplateSettings] =
    useState<TemplateSettings>(DEFAULT_TEMPLATE_SETTINGS);

  const resumeId = params?.id as string;
  const { photo } = useResumePhoto(resumeId);
  const {
    begin: beginResumeLoad,
    isCurrent: isCurrentResumeLoad,
    invalidate: invalidateResumeLoad,
  } = useOperationOwner(resumeId);
  const { begin: beginRetry, isCurrent: isCurrentRetry } = useOperationOwner(resumeId);
  const { begin: beginRename, isCurrent: isCurrentRename } = useOperationOwner(resumeId);
  const { begin: beginDownload, isCurrent: isCurrentDownload } = useOperationOwner(resumeId);
  const { begin: beginDelete, isCurrent: isCurrentDelete } = useOperationOwner(resumeId);
  const { begin: beginSetDefault, isCurrent: isCurrentSetDefault } = useOperationOwner(resumeId);
  const { begin: beginDuplicate, isCurrent: isCurrentDuplicate } = useOperationOwner(resumeId);

  const localizedResumeData = useMemo(() => {
    if (!resumeData) return null;
    return withLocalizedDefaultSections(resumeData, t);
  }, [resumeData, t]);

  useEffect(() => {
    if (!resumeId) return;
    setShowEnrichmentModal(false);
    setIsRetrying(false);
    setIsDownloading(false);
    renameBusyRef.current = false;
    setIsEditingTitle(false);
    setEditingTitleValue('');
    setRenameError(null);
    setDownloadError(null);
    setDeleteError(null);
    setShowDeleteDialog(false);
    setShowDeleteSuccessDialog(false);
    setShowSetDefaultSuccessDialog(false);
    setIsSettingDefault(false);
    setSetDefaultError(null);
    setIsDuplicating(false);
    setDuplicateError(null);
    setIsMasterResume(false);
    setIsDefaultMaster(false);
    const token = beginResumeLoad();
    if (token === null) return;

    const loadResume = async () => {
      try {
        setLoading(true);
        setError(null);
        setFailureReason(null);
        const data = await fetchResume(resumeId);
        if (!isCurrentResumeLoad(token)) return;

        // Get processing status
        const status = (data.raw_resume?.processing_status || 'pending') as ProcessingStatus;
        setProcessingStatus(status);

        // Capture title for editable display (always set to clear stale state)
        setResumeTitle(data.title ?? null);
        setIsTailoredResume(Boolean(data.parent_id));
        setIsMasterResume(Boolean(data.is_master));
        setIsDefaultMaster(Boolean(data.is_default_master));
        setTemplateSettings(data.template_settings ?? DEFAULT_TEMPLATE_SETTINGS);

        // Prioritize processed_resume if available (structured JSON)
        if (data.processed_resume) {
          setResumeData(data.processed_resume as ResumeData);
          setError(null);
        } else if (status === 'failed') {
          setError(translationsRef.current('resumeViewer.errors.processingFailed'));
          setFailureReason(processingErrorKey(data.raw_resume?.processing_error));
        } else if (status === 'processing') {
          setError(translationsRef.current('resumeViewer.errors.stillProcessing'));
        } else if (data.raw_resume?.content) {
          // Try to parse raw_resume content as JSON (for tailored resumes stored as JSON)
          try {
            const parsed = JSON.parse(data.raw_resume.content);
            setResumeData(parsed as ResumeData);
          } catch {
            setError(translationsRef.current('resumeViewer.errors.notProcessedYet'));
          }
        } else {
          setError(translationsRef.current('resumeViewer.errors.noDataAvailable'));
        }
      } catch (err) {
        if (!isCurrentResumeLoad(token)) return;
        console.error('Failed to load resume:', err);
        setError(translationsRef.current('resumeViewer.errors.failedToLoad'));
      } finally {
        if (isCurrentResumeLoad(token)) setLoading(false);
      }
    };

    void loadResume();
  }, [resumeId, beginResumeLoad, isCurrentResumeLoad]);

  // Agent mode: show what the user's coding agent saves (e.g. after Enhance)
  // without a reload. The title is left alone while the user renames it.
  const viewedIdRef = useRef(resumeId);
  useEffect(() => {
    viewedIdRef.current = resumeId;
  });
  useAgentRefresh(agentMode && !loading && Boolean(resumeData), async () => {
    const id = resumeId;
    if (!id) return;
    const titleWrites = titleWritesRef.current;
    try {
      const data = await fetchResume(id);
      if (viewedIdRef.current !== id || !data.processed_resume) return;
      const latest = data.processed_resume as ResumeData;
      setResumeData((current) => (current && isSameResumeData(current, latest) ? current : latest));
      const renamedMeanwhile = titleWritesRef.current !== titleWrites || renameBusyRef.current;
      if (!isEditingTitle && !renamedMeanwhile) setResumeTitle(data.title ?? null);
    } catch (err) {
      console.warn('Could not check for agent changes:', err);
    }
  });

  const handleRetryProcessing = async () => {
    if (!resumeId) return;
    const token = beginRetry();
    if (token === null) return;
    setIsRetrying(true);
    try {
      const result = await retryProcessing(resumeId);
      if (!isCurrentRetry(token)) return;
      setProcessingStatus(result.processing_status);
      setFailureReason(
        result.processing_status === 'failed' ? processingErrorKey(result.processing_error) : null
      );
      if (result.processing_status === 'ready') {
        // Reload the page to show the processed resume
        window.location.reload();
      } else {
        setError(
          t(
            result.processing_status === 'failed'
              ? 'resumeViewer.errors.processingFailed'
              : 'resumeViewer.errors.stillProcessing'
          )
        );
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        if (localStorage.getItem('master_resume_id') === resumeId) {
          localStorage.removeItem('master_resume_id');
          setHasMasterResume(false);
        }
        if (!isCurrentRetry(token)) return;
        setProcessingStatus(null);
        setError(t('common.resumeDeleted'));
      } else {
        if (!isCurrentRetry(token)) return;
        console.error('Retry processing failed:', err);
        setError(t('resumeViewer.errors.processingFailed'));
      }
    } finally {
      if (isCurrentRetry(token)) setIsRetrying(false);
    }
  };

  const handleSetDefault = async () => {
    const token = beginSetDefault();
    if (token === null) return;
    setIsSettingDefault(true);
    setSetDefaultError(null);
    try {
      await setDefaultMasterResume(resumeId);
      try {
        localStorage.setItem('master_resume_id', resumeId);
      } catch {
        // The server commit is authoritative; a blocked browser cache must not
        // report a completed default change as failed.
      }
      if (!isCurrentSetDefault(token)) return;
      setIsDefaultMaster(true);
      setShowSetDefaultSuccessDialog(true);
    } catch (err) {
      if (!isCurrentSetDefault(token)) return;
      console.error('Failed to set default master resume:', err);
      setSetDefaultError(t('resumeViewer.setDefaultError'));
    } finally {
      if (isCurrentSetDefault(token)) setIsSettingDefault(false);
    }
  };

  const handleDuplicate = async () => {
    const token = beginDuplicate();
    if (token === null) return;
    setIsDuplicating(true);
    setDuplicateError(null);
    try {
      const copy = await duplicateResume(resumeId);
      // The copy exists on the server even if the user has navigated away, so the
      // cached counter is bumped regardless of the operation still being current.
      incrementResumes();
      if (!isCurrentDuplicate(token)) return;
      // Stay disabled through the navigation so a second click cannot make another copy.
      router.push(`/resumes/${copy.resume_id}`);
    } catch (err) {
      if (!isCurrentDuplicate(token)) return;
      console.error('Failed to duplicate resume:', err);
      // A 409 (master limit, not ready) carries a message written for the user.
      const isConflict = (err as { status?: number } | null)?.status === 409;
      setDuplicateError(
        isConflict && err instanceof Error ? err.message : t('resumeViewer.duplicateError')
      );
      setIsDuplicating(false);
    }
  };

  const handleEdit = () => {
    router.push(`/builder?id=${resumeId}`);
  };

  const handleInterviewPrep = () => {
    router.push(`/builder?id=${resumeId}&tab=interview-prep`);
  };

  const handleTitleSave = async () => {
    if (renameBusyRef.current) return;
    const trimmed = editingTitleValue.trim();
    if (!trimmed || trimmed === resumeTitle) {
      setIsEditingTitle(false);
      return;
    }
    const token = beginRename();
    if (token === null) return;
    renameBusyRef.current = true;
    titleWritesRef.current += 1;
    setIsEditingTitle(false);
    try {
      setRenameError(null);
      await renameResume(resumeId, trimmed);
      if (!isCurrentRename(token)) return;
      setResumeTitle(trimmed);
      setIsEditingTitle(false);
    } catch (err) {
      if (!isCurrentRename(token)) return;
      console.error('Failed to rename resume:', err);
      setRenameError(t('resumeViewer.errors.failedToRename'));
    } finally {
      titleWritesRef.current += 1;
      if (isCurrentRename(token)) renameBusyRef.current = false;
    }
  };

  const handleTitleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (isImeComposing(e)) return;
    if (e.key === 'Enter') {
      void handleTitleSave();
    } else if (e.key === 'Escape') {
      setIsEditingTitle(false);
    }
  };

  // Reload resume data after enrichment
  const reloadResumeData = async (): Promise<boolean> => {
    const token = beginResumeLoad();
    if (token === null) return false;
    try {
      const data = await fetchResume(resumeId);
      if (!isCurrentResumeLoad(token)) return false;
      if (!data.processed_resume) throw new Error('Refreshed resume has no processed data');
      setResumeData(data.processed_resume as ResumeData);
      setError(null);
      return true;
    } catch (err) {
      if (!isCurrentResumeLoad(token)) return false;
      console.error('Failed to reload resume:', err);
      throw err;
    }
  };

  const handleEnrichmentComplete = async (): Promise<boolean> => {
    const refreshed = await reloadResumeData();
    if (refreshed) setShowEnrichmentModal(false);
    return refreshed;
  };

  const handleEnrichmentClose = () => {
    invalidateResumeLoad();
    setShowEnrichmentModal(false);
  };

  const handleDownload = async () => {
    const token = beginDownload();
    if (token === null) return;
    setIsDownloading(true);
    try {
      setDownloadError(null);
      const blob = await downloadResumePdf(resumeId, templateSettings, uiLanguage);
      const filename = sanitizeFilename(resumeTitle, resumeId, 'resume');
      downloadBlobAsFile(blob, filename);
      if (!isCurrentDownload(token)) return;
      toast.success(t('builder.alerts.downloadSuccess'));
    } catch (err) {
      if (!isCurrentDownload(token)) return;
      console.error('Failed to download resume:', err);
      if (err instanceof TypeError && err.message.includes('Failed to fetch')) {
        const fallbackUrl = getResumePdfUrl(resumeId, templateSettings, uiLanguage);
        const didOpen = openUrlInNewTab(fallbackUrl);
        if (!didOpen) {
          setDownloadError(t('common.popupBlocked', { url: fallbackUrl }));
        }
        return;
      }
      setDownloadError(t('resumeViewer.errors.failedToDownload'));
    } finally {
      if (isCurrentDownload(token)) setIsDownloading(false);
    }
  };

  const handleDeleteResume = async () => {
    const token = beginDelete();
    if (token === null) return;
    try {
      setDeleteError(null);
      await deleteResume(resumeId);
      // Update cached counters
      decrementResumes();
      if (localStorage.getItem('master_resume_id') === resumeId) {
        localStorage.removeItem('master_resume_id');
        setHasMasterResume(false);
      }
      if (!isCurrentDelete(token)) return;
      setShowDeleteDialog(false);
      setShowDeleteSuccessDialog(true);
    } catch (err) {
      if (!isCurrentDelete(token)) return;
      console.error('Failed to delete resume:', err);
      setDeleteError(t('resumeViewer.errors.failedToDelete'));
      setShowDeleteDialog(false);
    }
  };

  const handleDeleteSuccessConfirm = () => {
    setShowDeleteSuccessDialog(false);
    router.push('/dashboard');
  };

  // Delete-related dialogs, shared by the failed-processing error branch and the
  // main viewer branch so the "Delete & Start Over" recovery action works in the
  // error state. Previously these lived only in the main branch, so on the error
  // path the confirm dialog never mounted and the delete request was never sent.
  // (The loading branch omits them — it has no delete affordance.)
  const deleteDialogs = (
    <>
      <ConfirmDialog
        open={showDeleteDialog}
        onOpenChange={setShowDeleteDialog}
        title={
          isMasterResume ? t('confirmations.deleteMasterResumeTitle') : t('dashboard.deleteResume')
        }
        description={
          isMasterResume
            ? t('confirmations.deleteMasterResumeDescription')
            : t('confirmations.deleteResumeFromSystemDescription')
        }
        confirmLabel={t('confirmations.deleteResumeConfirmLabel')}
        cancelLabel={t('confirmations.keepResumeCancelLabel')}
        onConfirm={handleDeleteResume}
        variant="danger"
      />

      <ConfirmDialog
        open={showDeleteSuccessDialog}
        onOpenChange={setShowDeleteSuccessDialog}
        title={t('resumeViewer.deletedTitle')}
        description={
          isMasterResume
            ? t('resumeViewer.deletedDescriptionMaster')
            : t('resumeViewer.deletedDescriptionRegular')
        }
        confirmLabel={t('resumeViewer.returnToDashboard')}
        onConfirm={handleDeleteSuccessConfirm}
        variant="success"
        showCancelButton={false}
      />

      {deleteError && (
        <ConfirmDialog
          open={!!deleteError}
          onOpenChange={() => setDeleteError(null)}
          title={t('resumeViewer.deleteFailedTitle')}
          description={deleteError}
          confirmLabel={t('common.retry')}
          cancelLabel={t('common.cancel')}
          onConfirm={handleDeleteResume}
          onCancel={() => setDeleteError(null)}
          variant="danger"
        />
      )}
    </>
  );

  if (loading) {
    return (
      <PageFrame>
        <div className="flex items-center gap-3 p-8 md:p-12">
          <SpinnerGap aria-hidden="true" className="size-6 animate-spin text-primary" />
          <StatusIndicator tone="active">{t('resumeViewer.loading')}</StatusIndicator>
        </div>
      </PageFrame>
    );
  }

  if (error || !resumeData) {
    const isProcessing = processingStatus === 'processing';
    const isFailed = processingStatus === 'failed';

    return (
      <>
        <PageFrame>
          <div className="flex max-w-2xl flex-col gap-6 p-8 md:p-12">
            <Alert tone={isProcessing ? 'info' : isFailed ? 'warning' : 'error'}>
              {error || t('resumeViewer.resumeNotFound')}
              {isFailed && failureReason && <p className="mt-2">{t(failureReason)}</p>}
            </Alert>
            <div className="flex flex-wrap gap-3">
              {isFailed && (
                <>
                  <Button type="button" onClick={handleRetryProcessing} disabled={isRetrying}>
                    {isRetrying ? (
                      <>
                        <SpinnerGap aria-hidden="true" className="animate-spin" />
                        {t('common.processing')}
                      </>
                    ) : (
                      t('resumeViewer.retryProcessing')
                    )}
                  </Button>
                  <Button
                    type="button"
                    variant="outline-destructive"
                    onClick={() => setShowDeleteDialog(true)}
                  >
                    {t('resumeViewer.deleteAndStartOver')}
                  </Button>
                </>
              )}
              <Button type="button" variant="outline" onClick={() => router.push('/dashboard')}>
                {t('resumeViewer.returnToDashboard')}
              </Button>
            </div>
          </div>
        </PageFrame>
        {deleteDialogs}
      </>
    );
  }

  return (
    <PageFrame>
      {/* One compact toolbar row, as in the builder and tracker, so the sheet starts high. */}
      <PageHeader className="flex flex-wrap items-center gap-x-6 gap-y-3 px-6 py-3 md:px-6 md:py-3 no-print">
        <BackLink label={t('nav.backToDashboard')} />

        {/* Editable title (the track name for a master): up to two lines, then clipped,
            with the full title on hover. From sm, min-w keeps it readable: the actions
            wrap below it before it is squeezed. A phone's row is narrower than that. */}
        <div className="flex min-w-0 flex-1 items-center gap-2 sm:min-w-[16rem]">
          {isEditingTitle ? (
            <Input
              type="text"
              aria-label={t('resumeViewer.renameTitle')}
              value={editingTitleValue}
              onChange={(e) => setEditingTitleValue(e.target.value)}
              onBlur={handleTitleSave}
              onKeyDown={handleTitleKeyDown}
              autoFocus
              maxLength={80}
              placeholder={t('resumeViewer.titlePlaceholder')}
              className="h-10 max-w-xl font-serif text-xl font-bold"
            />
          ) : (
            <>
              <PageHeader.Title
                className={cn(
                  'min-w-0 line-clamp-2 text-xl leading-tight md:text-2xl',
                  !resumeTitle && 'text-steel'
                )}
              >
                <span title={resumeTitle || undefined}>
                  {resumeTitle || t('resumeViewer.titlePlaceholder')}
                </span>
              </PageHeader.Title>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label={t('resumeViewer.renameTitle')}
                title={t('resumeViewer.renameTitle')}
                className="shrink-0 text-steel hover:text-ink"
                onClick={() => {
                  setEditingTitleValue(resumeTitle || '');
                  setIsEditingTitle(true);
                }}
              >
                <PencilSimple aria-hidden="true" />
              </Button>
            </>
          )}
          {isDefaultMaster && (
            <DefaultBadge className="shrink-0">{t('resumeViewer.defaultBadge')}</DefaultBadge>
          )}
          {isMasterResume && !isDefaultMaster && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="shrink-0"
              onClick={handleSetDefault}
              disabled={isSettingDefault}
            >
              {t('resumeViewer.setDefault')}
            </Button>
          )}
        </div>

        {/* Edit sits above the resume itself, so it isn't repeated here. Enhance is a
            master's one primary action. */}
        <div className="ml-auto flex flex-wrap items-center gap-3">
          {isMasterResume && (
            <Button type="button" size="sm" onClick={() => setShowEnrichmentModal(true)}>
              {t('resumeViewer.enhanceResume')}
            </Button>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleDuplicate}
            disabled={isDuplicating}
          >
            <Copy aria-hidden="true" />
            {t('resumeViewer.duplicate')}
          </Button>
          {isTailoredResume && (
            <Button type="button" variant="outline" size="sm" onClick={handleInterviewPrep}>
              <Chats aria-hidden="true" />
              {t('interviewPrep.title')}
            </Button>
          )}
          {/* A master's one primary action is Enhance; elsewhere it is the download. */}
          <Button
            type="button"
            variant={isMasterResume ? 'outline' : 'default'}
            size="sm"
            onClick={handleDownload}
            disabled={isDownloading}
          >
            <DownloadSimple aria-hidden="true" />
            {isDownloading ? t('common.generating') : t('resumeViewer.downloadResume')}
          </Button>
        </div>
      </PageHeader>

      {/* The sheet lies on a drafting desk; only buttons and backed labels sit on it. */}
      <div className="relative isolate px-8 py-6 md:px-12 md:py-8">
        <Desk className="-z-10" />
        {/* Resume Viewer */}
        <div className="flex justify-center pb-4">
          <div className="no-print w-full max-w-[250mm]">
            <PaginatedPreview
              resumeData={localizedResumeData || resumeData}
              settings={templateSettings}
              photo={photo}
              variant="page"
              action={
                <Button type="button" variant="outline" size="sm" onClick={handleEdit}>
                  <NotePencil aria-hidden="true" />
                  {t('dashboard.editResume')}
                </Button>
              }
            />
          </div>
          {/* Browser printing shows only .resume-print (globals.css), so print this copy
              instead of the paginated preview and its controls. */}
          <div className="resume-print hidden print:block">
            <Resume
              resumeData={localizedResumeData || resumeData}
              photo={photo}
              template={templateSettings.template}
              settings={templateSettings}
              additionalSectionLabels={{
                technicalSkills: t('resume.additionalLabels.technicalSkills'),
                languages: t('resume.additionalLabels.languages'),
                certifications: t('resume.additionalLabels.certifications'),
                awards: t('resume.additionalLabels.awards'),
              }}
              sectionHeadings={{
                summary: t('resume.sections.summary'),
                experience: t('resume.sections.experience'),
                education: t('resume.sections.education'),
                projects: t('resume.sections.projects'),
                certifications: t('resume.sections.certifications'),
                skills: t('resume.sections.skillsOnly'),
                languages: t('resume.sections.languages'),
                awards: t('resume.sections.awards'),
                links: t('resume.sections.links'),
                earlierExperience: t('resume.sections.earlierExperience'),
              }}
              fallbackLabels={{ name: t('resume.defaults.name') }}
            />
          </div>
        </div>

        <div className="flex pt-4 no-print">
          <Button type="button" variant="destructive" onClick={() => setShowDeleteDialog(true)}>
            {isMasterResume
              ? t('confirmations.deleteMasterResumeTitle')
              : t('dashboard.deleteResume')}
          </Button>
        </div>
      </div>

      {deleteDialogs}

      <ConfirmDialog
        open={downloadError !== null}
        onOpenChange={(open) => !open && setDownloadError(null)}
        title={t('resumeViewer.downloadFailedTitle')}
        description={downloadError ?? ''}
        confirmLabel={t('common.retry')}
        cancelLabel={t('common.cancel')}
        onConfirm={handleDownload}
        onCancel={() => setDownloadError(null)}
        variant="danger"
      />

      <ConfirmDialog
        open={renameError !== null}
        onOpenChange={(open) => !open && setRenameError(null)}
        title={t('resumeViewer.renameFailedTitle')}
        description={renameError ?? ''}
        confirmLabel={t('common.retry')}
        cancelLabel={t('common.cancel')}
        onConfirm={handleTitleSave}
        onCancel={() => setRenameError(null)}
        variant="danger"
      />

      <ConfirmDialog
        open={setDefaultError !== null}
        onOpenChange={(open) => !open && setSetDefaultError(null)}
        title={t('common.error')}
        description={setDefaultError ?? ''}
        confirmLabel={t('common.retry')}
        cancelLabel={t('common.cancel')}
        onConfirm={handleSetDefault}
        onCancel={() => setSetDefaultError(null)}
        variant="danger"
      />

      <ConfirmDialog
        open={duplicateError !== null}
        onOpenChange={(open) => !open && setDuplicateError(null)}
        title={t('common.error')}
        description={duplicateError ?? ''}
        confirmLabel={t('common.ok')}
        onConfirm={() => setDuplicateError(null)}
        variant="danger"
        showCancelButton={false}
      />

      <ConfirmDialog
        open={showSetDefaultSuccessDialog}
        onOpenChange={setShowSetDefaultSuccessDialog}
        title={t('common.success')}
        description={t('resumeViewer.setDefaultSuccess')}
        confirmLabel={t('common.ok')}
        onConfirm={() => setShowSetDefaultSuccessDialog(false)}
        variant="success"
        showCancelButton={false}
      />

      {/* Enrichment Modal - Only for master resume */}
      {isMasterResume && agentMode && (
        <AgentPromptDialog
          task={showEnrichmentModal ? 'enhance' : null}
          resumeId={resumeId}
          onClose={() => setShowEnrichmentModal(false)}
        />
      )}
      {isMasterResume && !agentMode && (
        <EnrichmentModal
          resumeId={resumeId}
          isOpen={showEnrichmentModal}
          onClose={handleEnrichmentClose}
          onComplete={handleEnrichmentComplete}
        />
      )}
    </PageFrame>
  );
}
