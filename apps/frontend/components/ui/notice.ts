import type { ComponentType } from 'react';
import { CheckCircle } from '@/components/ui/icons/check-circle';
import type { IconProps } from '@/components/ui/icons/icon-svg';
import { Info } from '@/components/ui/icons/info';
import { Warning } from '@/components/ui/icons/warning';
import { WarningCircle } from '@/components/ui/icons/warning-circle';

export type NoticeTone = 'info' | 'success' | 'warning' | 'error';

/**
 * Each tone's pictogram. The look is one for alerts in the page and for toasts, and it
 * lives in hardware.css: `.notice-card` is the soft white card, `.tone-mark` the round
 * mark that carries the tone's colour (by its `data-tone`), the shape of a progress step.
 */
export const NOTICE: Record<NoticeTone, ComponentType<IconProps>> = {
  info: Info,
  success: CheckCircle,
  warning: Warning,
  error: WarningCircle,
};
