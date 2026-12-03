'use client';

import * as React from 'react';
import './ui-sdk.css';
import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from '@ui-sdk/react/alert-dialog';
import { Alert } from './alert';
import { buttonClass } from './button';
import type { ConfirmDialogProps } from './confirm-dialog';
import { X } from './icons/x';
import { useTranslations } from '@/lib/i18n';

const CONFIRM_VARIANT = {
  danger: 'destructive',
  warning: 'warning',
  success: 'success',
  default: 'default',
} as const;

// Dialogs fade, and the box scales up from 0.98, over 200ms (reduced motion: none).
const FADE = 'duration-200 data-starting-style:opacity-0 data-ending-style:opacity-0';

/**
 * ConfirmDialog drawn with ui-sdk's AlertDialog: the alertdialog role, focus on the
 * first answer (Cancel), and the page inert behind it. Loaded by ConfirmDialog the
 * first time one opens, so its runtime stays out of every page's first load.
 */
export function AlertConfirm({
  open,
  onOpenChange,
  title,
  description,
  errorMessage,
  confirmLabel,
  cancelLabel,
  confirmDisabled = false,
  cancelDisabled = false,
  dismissible = true,
  variant = 'default',
  closeOnConfirm = true,
  onConfirm,
  onCancel,
  showCancelButton = true,
}: ConfirmDialogProps) {
  const { t } = useTranslations();
  const cancelRef = React.useRef<HTMLButtonElement>(null);
  const confirmRef = React.useRef<HTMLButtonElement>(null);
  const canDismiss = dismissible && !cancelDisabled;
  const confirmClass = buttonClass({ variant: CONFIRM_VARIANT[variant] });
  const confirmText = confirmLabel ?? t('common.confirm');

  return (
    <AlertDialog open={open} onOpenChange={(next) => onOpenChange(next)} dismissible={canDismiss}>
      <AlertDialogBackdrop className={`${FADE} transition-opacity`} />
      {/* Mounted already open on the first confirm, ui-sdk would focus the box itself;
          APG starts an alert dialog on its least destructive answer. */}
      <AlertDialogContent
        initialFocus={() => cancelRef.current ?? confirmRef.current}
        className={`${FADE} flex h-fit max-h-[90vh] w-[calc(100%-2rem)] max-w-md flex-col gap-0 overflow-hidden rounded-none border border-ink bg-white p-0 text-base text-inherit shadow-sw-lg transition-[opacity,scale] data-starting-style:scale-[0.98] data-ending-style:scale-[0.98]`}
      >
        <div className="flex shrink-0 flex-col gap-2 border-b border-ink px-6 pt-6 pb-4 pr-14 text-left">
          <AlertDialogTitle className="font-serif text-2xl font-bold uppercase leading-tight tracking-tight text-balance text-ink">
            {title}
          </AlertDialogTitle>
        </div>
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain p-6">
          <div className="min-w-0 flex-1">
            <AlertDialogDescription className="m-0 max-h-60 overflow-y-auto whitespace-pre-wrap text-sm text-ink-soft text-pretty [overflow-wrap:anywhere]">
              {description}
            </AlertDialogDescription>
          </div>
          {errorMessage && (
            <Alert
              tone="error"
              className="max-h-60 overflow-y-auto whitespace-pre-wrap [overflow-wrap:anywhere]"
            >
              {errorMessage}
            </Alert>
          )}
        </div>
        <div className="flex shrink-0 flex-row items-center justify-end gap-3 border-t border-ink bg-panel px-6 py-4">
          {showCancelButton && (
            <AlertDialogClose
              ref={cancelRef}
              className={buttonClass({ variant: 'outline' })}
              disabled={cancelDisabled}
              onClick={() => onCancel?.()}
            >
              {cancelLabel ?? t('common.cancel')}
            </AlertDialogClose>
          )}
          {closeOnConfirm ? (
            <AlertDialogClose
              ref={confirmRef}
              value="confirm"
              className={confirmClass}
              disabled={confirmDisabled}
              onClick={() => onConfirm()}
            >
              {confirmText}
            </AlertDialogClose>
          ) : (
            // The caller closes it, after its own work (an error stays in the dialog).
            <button
              ref={confirmRef}
              type="button"
              className={confirmClass}
              disabled={confirmDisabled}
              onClick={() => onConfirm()}
            >
              {confirmText}
            </button>
          )}
        </div>
        {canDismiss && (
          <AlertDialogClose
            aria-label={t('common.close')}
            title={t('common.close')}
            className={buttonClass({
              variant: 'ghost',
              size: 'icon-sm',
              className: 'absolute right-4 top-5',
            })}
          >
            <X aria-hidden="true" />
          </AlertDialogClose>
        )}
      </AlertDialogContent>
    </AlertDialog>
  );
}
