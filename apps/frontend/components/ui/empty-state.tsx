import * as React from 'react';
import { cn } from '@/lib/utils';

/** Rows of small arrows pointing on: a surface waiting for work to flow through it. */
function FlowField({ className }: { className?: string }) {
  const id = React.useId();
  return (
    <svg
      aria-hidden="true"
      // Flipped in a right-to-left page, like the icons that point along the line.
      data-rtl-mirror
      className={cn('pointer-events-none absolute inset-0 size-full', className)}
    >
      <defs>
        <pattern id={id} width="40" height="40" patternUnits="userSpaceOnUse">
          <path d="M13 20.5h12" stroke="currentColor" strokeWidth="1.2" />
          <path d="M23 17.5l4.5 3-4.5 3z" fill="currentColor" />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}

/**
 * Swiss empty state: left-aligned mono label, one line of copy, at most one action.
 * `framed` marks an empty list slot, a draft-like state where the pack allows dashed borders.
 * `field` sets the message on a white plate over a field of arrows: a surface waiting for
 * work to flow through it (an empty queue). Server-safe.
 */
export function EmptyState({
  title,
  description,
  action,
  variant = 'plain',
  className,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  action?: React.ReactNode;
  variant?: 'plain' | 'framed' | 'field';
  className?: string;
}) {
  if (variant === 'field') {
    return (
      <div
        className={cn(
          'relative isolate flex items-center justify-center overflow-hidden border border-ink p-6',
          className
        )}
      >
        <FlowField className="-z-10 text-shade" />
        <div className="flex max-w-md flex-col items-start gap-2 border border-ink bg-white p-4 text-start shadow-sw-nested">
          <p className="font-mono text-xs font-bold uppercase tracking-wider text-ink">{title}</p>
          {description && <p className="text-sm text-ink-soft text-pretty">{description}</p>}
          {action && <div className="mt-2">{action}</div>}
        </div>
      </div>
    );
  }

  return (
    <div
      className={cn(
        'flex flex-col items-start gap-2 text-start',
        variant === 'framed' ? 'border border-dashed border-steel bg-paper p-6' : 'py-6',
        className
      )}
    >
      <p className="font-mono text-xs font-bold uppercase tracking-wider text-ink">{title}</p>
      {description && (
        <p className="max-w-[60ch] text-sm text-ink-soft text-pretty">{description}</p>
      )}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
