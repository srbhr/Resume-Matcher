import * as React from 'react';
import { NOTICE, type NoticeTone } from '@/components/ui/notice';
import { cn } from '@/lib/utils';

export type AlertTone = NoticeTone;

export interface AlertProps extends Omit<React.HTMLAttributes<HTMLDivElement>, 'title'> {
  tone?: AlertTone;
  title?: React.ReactNode;
  ref?: React.Ref<HTMLDivElement>;
}

/**
 * An alert: a soft white card with the tone's round mark, then the message. It slides and
 * fades in as it appears (`.notice` in hardware.css); wrap one that also goes away in
 * FadePresence, so it leaves the same way. Server-safe.
 */
export function Alert({ tone = 'info', title, children, className, ref, ...props }: AlertProps) {
  const Icon = NOTICE[tone];
  return (
    <div
      ref={ref}
      role={tone === 'error' || tone === 'warning' ? 'alert' : 'status'}
      data-tone={tone}
      className={cn('notice notice-card shadow-sw-nested', className)}
      {...props}
    >
      <span className="tone-mark" data-tone={tone} aria-hidden="true">
        <Icon aria-hidden="true" className="size-4" />
      </span>
      <div className="flex min-h-8 min-w-0 flex-1 flex-col justify-center gap-1 font-sans text-sm">
        {title && <p className="font-bold text-ink text-pretty">{title}</p>}
        {children && <div className="text-ink-soft text-pretty">{children}</div>}
      </div>
    </div>
  );
}
