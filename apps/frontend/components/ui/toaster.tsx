'use client';

import { CheckCircle } from '@/components/ui/icons/check-circle';
import { Info } from '@/components/ui/icons/info';
import { Warning } from '@/components/ui/icons/warning';
import { WarningCircle } from '@/components/ui/icons/warning-circle';
import { X } from '@/components/ui/icons/x';
import { Toaster as SonnerToaster, toast } from 'sonner';
import { useTranslations } from '@/lib/i18n';
import { directionOf } from '@/i18n/config';
import { buttonClass } from './button';

/**
 * Non-blocking notifications. Call `toast.success(message)` (or `.error`,
 * `.warning`, `.info`) from anywhere under the `(default)` layout, which mounts
 * one `<Toaster />` (through `LazyToaster`). Pages import `toast` from `./toast`,
 * which loads sonner on the first toast, never from `sonner` or from here (that
 * would put sonner in their first-load JS), so toasts keep one home. The styling lives on the mounted Toaster, so
 * it applies to every toast; never mount sonner's own `<Toaster />` beside it.
 *
 * Use a toast for an outcome the user doesn't have to act on ("Resume
 * downloaded"). Keep `ConfirmDialog` for choices and for errors that offer a retry.
 * Don't toast while a Dialog is open: the dialog is modal in the browser's top
 * layer, so the stack sits under its backdrop and can't be clicked. Show the
 * message in the dialog instead (an `Alert`).
 */
export { toast };

// Sonner runs unstyled: these classes are the whole look. Its runtime stylesheet
// still positions and animates the stack (and drops the animation under
// prefers-reduced-motion); the focus ring it would add is overridden in globals.css.
const CLASS_NAMES = {
  toast:
    'flex w-full items-start gap-3 rounded-none border border-ink bg-white p-4 font-sans shadow-sw-default',
  content: 'flex min-w-0 flex-1 flex-col gap-1',
  title: 'text-sm font-bold text-ink text-pretty',
  description: 'text-sm text-ink-soft text-pretty',
  icon: 'mt-px flex shrink-0',
  success: '[&_[data-icon]]:text-success',
  error: '[&_[data-icon]]:text-destructive',
  warning: '[&_[data-icon]]:text-warning-text',
  info: '[&_[data-icon]]:text-primary-text',
  // Both buttons come from the Button primitive, so they keep its focus outline, hit
  // area and key press. The close button is the Dialog's (ghost, icon-sm); the
  // negative margin keeps a one-line toast as tall as its text.
  closeButton: buttonClass({
    variant: 'ghost',
    size: 'icon-sm',
    className: 'order-last -my-1.5 -me-2 shrink-0',
  }),
  actionButton: buttonClass({ size: 'sm', className: 'shrink-0 self-center' }),
};

const ICONS = {
  success: <CheckCircle size={20} aria-hidden="true" />,
  error: <WarningCircle size={20} aria-hidden="true" />,
  warning: <Warning size={20} aria-hidden="true" />,
  info: <Info size={20} aria-hidden="true" />,
  close: <X size={16} aria-hidden="true" />,
};

/**
 * The toast stack: bottom right (bottom left right to left), one per app shell. Never
 * mount it under `app/print/**`.
 */
export function Toaster() {
  const { t, locale } = useTranslations();
  const dir = directionOf(locale);
  return (
    <SonnerToaster
      theme="light"
      dir={dir}
      position={dir === 'rtl' ? 'bottom-left' : 'bottom-right'}
      closeButton
      icons={ICONS}
      containerAriaLabel={t('common.notifications')}
      toastOptions={{
        unstyled: true,
        classNames: CLASS_NAMES,
        closeButtonAriaLabel: t('common.dismissNotification'),
      }}
    />
  );
}
