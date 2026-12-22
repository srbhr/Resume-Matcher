'use client';

import React, { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
  DialogClose,
} from '@/components/ui/dialog';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { StatusIndicator } from '@/components/ui/status-indicator';
import { UploadSimple } from '@/components/ui/icons/upload-simple';
import { FileIcon } from '@/components/ui/icons/file-icon';
import { X } from '@/components/ui/icons/x';
import { useFileUpload, formatBytes } from '@/hooks/use-file-upload';
import { ApiError, getUploadUrl } from '@/lib/api/client';
import { newProgressId } from '@/lib/api/progress';
import { useTranslations } from '@/lib/i18n';
import { processingErrorKey } from '@/lib/processing-errors';
import { deleteResume, retryProcessing } from '@/lib/api/resume';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { UploadProgress } from '@/components/progress/progress-steps';

interface ResumeUploadDialogProps {
  trigger?: React.ReactNode;
  onUploadComplete?: (resumeId: string) => void;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /** The caller makes this upload the default master (e.g. it replaces a deleted default). */
  becomesDefault?: boolean;
}

const ACCEPTED_FILE_TYPES = [
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document', // .docx
  // By extension too: browsers report no MIME type when the OS has no mapping
  // (e.g. .docx on Windows without Office).
  '.pdf',
  '.docx',
  // Legacy .doc is not accepted: the server cannot convert it.
];
const MAX_FILE_SIZE = 4 * 1024 * 1024; // 4MB

export function ResumeUploadDialog({
  trigger,
  onUploadComplete,
  open: controlledOpen,
  onOpenChange,
  becomesDefault = false,
}: ResumeUploadDialogProps) {
  const { t } = useTranslations();
  const [internalOpen, setInternalOpen] = useState(false);
  const [uploadFeedback, setUploadFeedback] = useState<{
    type: 'success' | 'error' | 'pending';
    message: string;
  } | null>(null);
  const [failedResumeId, setFailedResumeId] = useState<string | null>(null);
  const [failedIsMaster, setFailedIsMaster] = useState(false);
  const [isRetryingProcessing, setIsRetryingProcessing] = useState(false);
  const [isDeletingResume, setIsDeletingResume] = useState(false);
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);
  const recoveryOwnerRef = useRef(0);
  const recoveryBusyRef = useRef(false);
  const closeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isControlled = controlledOpen !== undefined;
  const isOpen = isControlled ? controlledOpen : internalOpen;
  const setIsOpen = (nextOpen: boolean) => {
    if (!isControlled) {
      setInternalOpen(nextOpen);
    }
    onOpenChange?.(nextOpen);
  };

  // Each upload has its own id, sent with it and followed while it runs.
  const [uploadId, setUploadId] = useState('');
  const uploadUrl = useCallback(() => {
    const id = newProgressId();
    setUploadId(id);
    return `${getUploadUrl()}?progress_id=${id}`;
  }, []);

  const clearScheduledClose = useCallback(() => {
    if (closeTimerRef.current !== null) {
      clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  }, []);

  useLayoutEffect(
    () => () => {
      recoveryOwnerRef.current += 1;
      recoveryBusyRef.current = false;
      clearScheduledClose();
    },
    [clearScheduledClose]
  );

  const handleUploadSuccess = ({
    resumeId,
    fileId,
    message,
  }: {
    resumeId: string;
    fileId?: string;
    message: string;
  }) => {
    setUploadFeedback({ type: 'success', message });
    setFailedResumeId(null);

    // Close dialog after a short delay to show success state
    clearScheduledClose();
    closeTimerRef.current = setTimeout(() => {
      closeTimerRef.current = null;
      setIsOpen(false);
      setUploadFeedback(null);
      setFailedResumeId(null);
      if (fileId) {
        removeFile(fileId); // Clear file for next time
      }
    }, 1500);
    onUploadComplete?.(resumeId);
  };

  const rejectionMessage = useCallback(
    (file: File, reason: 'size' | 'type') => {
      const params = { name: file.name };
      if (reason === 'size') return t('dashboard.uploadDialog.fileTooLarge', params);
      return file.name.toLowerCase().endsWith('.doc')
        ? t('dashboard.uploadDialog.legacyDoc', params)
        : t('dashboard.uploadDialog.wrongFileType', params);
    },
    [t]
  );

  const [
    { files, isDragging, errors, isUploadingGlobal },
    {
      getInputProps,
      openFileDialog,
      removeFile,
      clearFiles,
      handleDragEnter,
      handleDragLeave,
      handleDragOver,
      handleDrop,
    },
  ] = useFileUpload({
    maxSize: MAX_FILE_SIZE,
    accept: ACCEPTED_FILE_TYPES.join(','),
    rejectionMessage,
    multiple: false,
    uploadUrl,
    onUploadSuccess: (uploadedFile, response) => {
      const data = response as {
        resume_id?: string;
        processing_status?: 'pending' | 'processing' | 'ready' | 'failed';
        processing_error?: string | null;
        is_master?: boolean;
        is_default_master?: boolean;
      };
      if (data.resume_id) {
        const processingFailed = data.processing_status === 'failed';
        // Every upload is now a master; only the default one "becomes the master".
        const successMessage = !data.is_master
          ? t('dashboard.uploadDialog.success')
          : data.is_default_master === false && !becomesDefault
            ? t('dashboard.uploadDialog.successMasterTrack')
            : t('dashboard.uploadDialog.successMaster');
        if (processingFailed) {
          // Keep dialog open on failure so users can retry processing. Say why it
          // failed when the backend knows: a small model needs different advice
          // from a refused API key.
          const reason = processingErrorKey(data.processing_error);
          setUploadFeedback({
            type: 'error',
            message: reason ? t(reason) : t('dashboard.uploadDialog.parsingFailedKeepOpen'),
          });
          setFailedResumeId(data.resume_id);
          setFailedIsMaster(data.is_master === true);
          return;
        }
        handleUploadSuccess({
          resumeId: data.resume_id,
          fileId: uploadedFile.id,
          message: successMessage,
        });
      } else {
        setFailedResumeId(null);
        setUploadFeedback({
          type: 'error',
          message: t('dashboard.uploadDialog.successMissingId'),
        });
      }
    },
    onUploadError: (_file, errorMsg, metadata) => {
      setFailedResumeId(metadata?.resume_id ?? null);
      setFailedIsMaster(metadata?.is_master ?? false);
      setUploadFeedback({
        type: 'error',
        message: errorMsg || t('dashboard.uploadDialog.failed'),
      });
    },
    onFilesChange: (currentFiles) => {
      recoveryOwnerRef.current += 1;
      recoveryBusyRef.current = false;
      setIsRetryingProcessing(false);
      setIsDeletingResume(false);
      setShowDeleteDialog(false);
      clearScheduledClose();
      if (currentFiles.length === 0) {
        setUploadFeedback(null);
        setFailedResumeId(null);
      }
    },
  });

  const clearFilesRef = useRef(clearFiles);
  const wasOpenRef = useRef(isOpen);

  useEffect(() => {
    clearFilesRef.current = clearFiles;
  }, [clearFiles]);

  useLayoutEffect(() => {
    if (wasOpenRef.current && !isOpen) {
      recoveryOwnerRef.current += 1;
      recoveryBusyRef.current = false;
      setIsRetryingProcessing(false);
      setIsDeletingResume(false);
      setShowDeleteDialog(false);
      clearScheduledClose();
      clearFilesRef.current();
      setUploadFeedback(null);
      setFailedResumeId(null);
    }
    wasOpenRef.current = isOpen;
  }, [clearScheduledClose, isOpen]);

  const currentFile = files[0];
  const isRecovering = isRetryingProcessing || isDeletingResume;
  const displayErrors = uploadFeedback?.type === 'error' ? [uploadFeedback.message] : errors;
  const preventDropzoneInteraction = (e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    e.stopPropagation();
  };
  const canBrowse = !currentFile && !isRecovering;
  const dropzoneTitleId = useId();
  const dropzoneHintId = useId();
  const handleDropzoneKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      openFileDialog();
    }
  };

  const handleRetryProcessing = async () => {
    if (!failedResumeId || recoveryBusyRef.current) return;
    const owner = ++recoveryOwnerRef.current;
    recoveryBusyRef.current = true;
    const resumeIdToRetry = failedResumeId;
    const fileIdToRemove = currentFile?.id;
    setIsRetryingProcessing(true);
    try {
      const result = await retryProcessing(resumeIdToRetry);
      if (owner !== recoveryOwnerRef.current) return;
      if (result.processing_status !== 'ready') {
        const reason = processingErrorKey(result.processing_error);
        setUploadFeedback(
          result.processing_status === 'failed'
            ? { type: 'error', message: reason ? t(reason) : t('dashboard.retryFailed') }
            : { type: 'pending', message: t(`dashboard.status.${result.processing_status}`) }
        );
        return;
      }

      handleUploadSuccess({
        resumeId: resumeIdToRetry,
        fileId: fileIdToRemove,
        message: t('dashboard.retrySuccess'),
      });
    } catch (err) {
      if (owner !== recoveryOwnerRef.current) return;
      console.error('Retry processing failed:', err);
      if (err instanceof ApiError && err.status === 404) {
        clearFiles();
        setFailedResumeId(null);
        setUploadFeedback({ type: 'error', message: t('common.resumeDeleted') });
        return;
      }
      setUploadFeedback({ type: 'error', message: t('dashboard.retryFailed') });
    } finally {
      if (owner === recoveryOwnerRef.current) {
        recoveryBusyRef.current = false;
        setIsRetryingProcessing(false);
      }
    }
  };

  const handleDeleteSavedUpload = async () => {
    if (!failedResumeId || recoveryBusyRef.current) return;
    const owner = ++recoveryOwnerRef.current;
    recoveryBusyRef.current = true;
    const resumeIdToDelete = failedResumeId;
    setIsDeletingResume(true);
    try {
      await deleteResume(resumeIdToDelete);
      if (owner !== recoveryOwnerRef.current) return;
      clearFiles();
      setUploadFeedback({ type: 'error', message: t('common.resumeDeleted') });
    } catch (err) {
      if (owner !== recoveryOwnerRef.current) return;
      console.error('Failed to delete saved upload:', err);
      if (err instanceof ApiError && err.status === 404) {
        clearFiles();
        setUploadFeedback({ type: 'error', message: t('common.resumeDeleted') });
        return;
      }
      setUploadFeedback({ type: 'error', message: t('dashboard.errors.deleteFailed') });
    } finally {
      if (owner === recoveryOwnerRef.current) {
        recoveryBusyRef.current = false;
        setIsDeletingResume(false);
      }
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        {trigger || (
          <Button type="button">
            <UploadSimple aria-hidden="true" />
            {t('dashboard.uploadResume')}
          </Button>
        )}
      </DialogTrigger>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>{t('dashboard.uploadResume')}</DialogTitle>
        </DialogHeader>

        <DialogBody>
          <div
            className={`
                            relative transition-colors
                            ${isUploadingGlobal ? 'text-start' : 'border-2 border-dashed p-8 text-center'}
                            focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-white
                            ${isDragging ? 'border-primary bg-info-tint' : 'border-steel hover:border-ink hover:bg-white'}
                            ${currentFile ? 'bg-white border-solid border-ink' : ''}
                            ${canBrowse ? 'cursor-pointer' : 'cursor-default'}
                            ${isRecovering ? 'opacity-70' : ''}
                        `}
            // The empty drop zone is the file picker's keyboard entry point too.
            role={canBrowse ? 'button' : undefined}
            tabIndex={canBrowse ? 0 : undefined}
            aria-labelledby={canBrowse ? dropzoneTitleId : undefined}
            aria-describedby={canBrowse ? dropzoneHintId : undefined}
            onKeyDown={canBrowse ? handleDropzoneKeyDown : undefined}
            onClick={canBrowse ? openFileDialog : undefined}
            onDragEnter={isRecovering ? preventDropzoneInteraction : handleDragEnter}
            onDragLeave={isRecovering ? preventDropzoneInteraction : handleDragLeave}
            onDragOver={isRecovering ? preventDropzoneInteraction : handleDragOver}
            onDrop={isRecovering ? preventDropzoneInteraction : handleDrop}
          >
            <input {...getInputProps()} />

            {isUploadingGlobal ? (
              <UploadProgress key={uploadId} id={uploadId} />
            ) : currentFile ? (
              <div className="flex items-center justify-between gap-4">
                <div className="flex items-center gap-3 text-start overflow-hidden">
                  <div className="w-10 h-10 border border-ink bg-paper flex items-center justify-center shrink-0">
                    <FileIcon aria-hidden="true" className="w-5 h-5 text-ink" />
                  </div>
                  <div className="min-w-0">
                    <p className="font-bold text-sm truncate max-w-[200px]">
                      {currentFile.file.name}
                    </p>
                    <p className="font-mono text-xs text-steel tabular-nums">
                      {formatBytes(currentFile.file.size)}
                    </p>
                  </div>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  disabled={isRecovering}
                  onClick={(e) => {
                    e.stopPropagation();
                    removeFile(currentFile.id);
                  }}
                  className="text-destructive hover:bg-destructive-tint"
                  aria-label={t('a11y.removeFile')}
                  title={t('a11y.removeFile')}
                >
                  <X aria-hidden="true" className="w-5 h-5" />
                </Button>
              </div>
            ) : (
              <div className="flex flex-col items-center py-4">
                <div className="w-12 h-12 border border-ink bg-white shadow-sw-nested flex items-center justify-center mb-4">
                  <UploadSimple aria-hidden="true" className="w-6 h-6 text-ink" />
                </div>
                <p id={dropzoneTitleId} className="font-bold text-lg mb-1">
                  {t('dashboard.uploadDialog.dropzoneTitle')}
                </p>
                <p id={dropzoneHintId} className="font-mono text-xs text-steel uppercase">
                  {t('dashboard.uploadDialog.dropzoneSubtitle')}
                </p>
              </div>
            )}
          </div>

          {/* Feedback Messages */}
          {displayErrors.length > 0 && (
            <Alert tone="error" className="mt-4">
              {displayErrors.map((err, i) => (
                <p key={i}>{err}</p>
              ))}
            </Alert>
          )}

          {uploadFeedback?.type === 'pending' && (
            <Alert tone="info" className="mt-4">
              {uploadFeedback.message}
            </Alert>
          )}

          {uploadFeedback?.type === 'success' && (
            <Alert tone="success" className="mt-4">
              <StatusIndicator tone="ready" live={false}>
                {uploadFeedback.message}
              </StatusIndicator>
            </Alert>
          )}
        </DialogBody>

        <DialogFooter className="flex-wrap">
          {failedResumeId && uploadFeedback?.type !== 'success' && (
            <Button
              type="button"
              variant="outline"
              onClick={handleRetryProcessing}
              disabled={isRecovering}
            >
              {isRetryingProcessing
                ? t('dashboard.retryingProcessing')
                : t('dashboard.retryProcessing')}
            </Button>
          )}
          {failedResumeId && uploadFeedback?.type !== 'success' && (
            <Button
              type="button"
              variant="destructive"
              disabled={isRecovering}
              onClick={() => setShowDeleteDialog(true)}
            >
              {t('dashboard.deleteResume')}
            </Button>
          )}
          {uploadFeedback?.type === 'error' && files.length > 0 && (
            <Button
              type="button"
              variant="outline"
              disabled={isRecovering}
              onClick={() => {
                if (files[0]) removeFile(files[0].id);
                setUploadFeedback(null);
                setFailedResumeId(null);
              }}
            >
              {t('dashboard.uploadDialog.tryDifferentFile')}
            </Button>
          )}
          <DialogClose asChild>
            <Button type="button" variant="outline">
              {t('common.cancel')}
            </Button>
          </DialogClose>
        </DialogFooter>
      </DialogContent>
      <ConfirmDialog
        open={isOpen && showDeleteDialog}
        onOpenChange={setShowDeleteDialog}
        title={t(
          failedIsMaster ? 'confirmations.deleteMasterResumeTitle' : 'confirmations.deleteResume'
        )}
        description={t(
          failedIsMaster
            ? 'confirmations.deleteMasterResumeDescription'
            : 'confirmations.deleteResumeDescription'
        )}
        confirmLabel={t('confirmations.deleteResumeConfirmLabel')}
        confirmDisabled={isRecovering}
        onConfirm={handleDeleteSavedUpload}
        variant="danger"
      />
    </Dialog>
  );
}
