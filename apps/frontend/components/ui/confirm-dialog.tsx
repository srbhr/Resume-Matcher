'use client';

import * as React from 'react';
import dynamic from 'next/dynamic';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from './dialog';
import { Button } from './button';
import { useTranslations } from '@/lib/i18n';

/**
 * A question with two answers, in Swiss style. Variants colour the confirm button:
 * danger (delete, remove), warning (reset, overwrite), success, default.
 */
export interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  errorMessage?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  confirmDisabled?: boolean;
  cancelDisabled?: boolean;
  /** False makes it a forced choice: no Close button, and Escape does nothing. */
  dismissible?: boolean;
  variant?: 'danger' | 'warning' | 'success' | 'default';
  closeOnConfirm?: boolean;
  onConfirm: () => void;
  onCancel?: () => void;
  showCancelButton?: boolean;
}

/** In place of the dialog when its code failed to load: the question can't be answered. */
function ConfirmLoadFailed({ open, onOpenChange }: ConfirmDialogProps) {
  const { t } = useTranslations();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>{t('common.error')}</DialogTitle>
        </DialogHeader>
        <DialogBody>
          <DialogDescription>{t('common.partLoadFailed')}</DialogDescription>
        </DialogBody>
        <DialogFooter>
          <Button onClick={() => onOpenChange(false)}>{t('common.ok')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// The import stays inline in the loader, where Next finds it to split the chunk.
const AlertConfirm = dynamic(
  () =>
    import('./alert-confirm')
      .then((m) => m.AlertConfirm)
      .catch((error: unknown) => {
        console.warn('Confirm dialog failed to load.', error);
        return ConfirmLoadFailed;
      }),
  { ssr: false }
);

/**
 * Renders nothing until it first opens, then loads ui-sdk's AlertDialog (see
 * alert-confirm.tsx) and stays mounted, so it can animate closed.
 */
export function ConfirmDialog(props: ConfirmDialogProps) {
  const [opened, setOpened] = React.useState(props.open);
  if (props.open && !opened) setOpened(true);
  return opened ? <AlertConfirm {...props} /> : null;
}
