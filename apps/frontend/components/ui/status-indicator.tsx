import * as React from 'react';
import { Led } from '@/components/ui/led';
import { cn } from '@/lib/utils';

export type StatusTone = 'ready' | 'warning' | 'error' | 'active' | 'neutral';

/** Each tone's fill, for its square or lamp. */
export const STATUS_FILL: Record<StatusTone, string> = {
  ready: 'bg-success',
  warning: 'bg-warning',
  error: 'bg-destructive',
  active: 'bg-primary',
  neutral: 'bg-steel',
};

const TEXT: Record<StatusTone, string> = {
  ready: 'text-success',
  warning: 'text-warning-text',
  error: 'text-destructive',
  active: 'text-primary-text',
  neutral: 'text-steel',
};

/**
 * 12px square + mono label. The label is mandatory, so status never relies on colour alone. Server-safe.
 * `lamp` swaps the square for a round LED in the tone's colour, for the Settings status
 * strip; the queue's display draws its own LEDs from `STATUS_FILL`.
 * It is a live region, so a label that changes (checking, then connected) is announced. Pass
 * `live={false}` inside a region that already announces its content (an Alert, a role="status"
 * wrapper), or the same change is read out twice.
 */
export function StatusIndicator({
  tone,
  children,
  className,
  live = true,
  lamp = false,
}: {
  tone: StatusTone;
  children: React.ReactNode;
  className?: string;
  live?: boolean;
  lamp?: boolean;
}) {
  return (
    <span
      role={live ? 'status' : undefined}
      className={cn('inline-flex items-center gap-2', className)}
    >
      {lamp ? (
        <Led on className={STATUS_FILL[tone]} />
      ) : (
        <span aria-hidden="true" className={cn('size-3 shrink-0', STATUS_FILL[tone])} />
      )}
      <span className={cn('font-mono text-xs font-bold uppercase tracking-wider', TEXT[tone])}>
        {children}
      </span>
    </span>
  );
}
