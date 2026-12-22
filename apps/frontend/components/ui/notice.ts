import type { ComponentType } from 'react';
import { CheckCircle } from '@/components/ui/icons/check-circle';
import type { IconProps } from '@/components/ui/icons/icon-svg';
import { Info } from '@/components/ui/icons/info';
import { Warning } from '@/components/ui/icons/warning';
import { WarningCircle } from '@/components/ui/icons/warning-circle';

export type NoticeTone = 'info' | 'success' | 'warning' | 'error';

/** Each tone's icon and colours: one look for alerts in the page and for toasts. */
export const NOTICE: Record<
  NoticeTone,
  { icon: ComponentType<IconProps>; iconClass: string; box: string }
> = {
  info: { icon: Info, iconClass: 'text-primary-text', box: 'border-primary bg-info-tint' },
  success: { icon: CheckCircle, iconClass: 'text-success', box: 'border-success bg-success-tint' },
  warning: { icon: Warning, iconClass: 'text-warning-text', box: 'border-warning bg-warning-tint' },
  error: {
    icon: WarningCircle,
    iconClass: 'text-destructive',
    box: 'border-destructive bg-destructive-tint',
  },
};
