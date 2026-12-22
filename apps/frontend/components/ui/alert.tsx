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
 * Swiss alert: the tone's icon beside the message, on its tint, in its border. It slides
 * and fades in as it appears (`.notice` in hardware.css); wrap one that also goes away
 * in FadePresence, so it leaves the same way. Server-safe.
 */
export function Alert({ tone = 'info', title, children, className, ref, ...props }: AlertProps) {
  const { icon: Icon, iconClass, box } = NOTICE[tone];
  return (
    <div
      ref={ref}
      role={tone === 'error' || tone === 'warning' ? 'alert' : 'status'}
      className={cn('notice flex items-start gap-3 border p-4 shadow-sw-nested', box, className)}
      {...props}
    >
      <Icon aria-hidden="true" className={cn('size-5 shrink-0', iconClass)} />
      <div className="min-w-0 flex-1 space-y-1 font-sans text-sm">
        {title && <p className="font-bold text-ink text-pretty">{title}</p>}
        {children && <div className="text-ink-soft text-pretty">{children}</div>}
      </div>
    </div>
  );
}
