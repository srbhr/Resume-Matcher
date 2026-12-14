import { useId } from 'react';
import { cn } from '@/lib/utils';

/**
 * A bracket over controls that belong together: a rule with end ticks, the
 * group's caption set into it, and an optional aside on the right (a reset
 * link, a range). The caption names the group for assistive tech. Server-safe.
 */
export function BracketLabel({
  label,
  aside,
  className,
  children,
}: {
  label: string;
  aside?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id} className={cn('bracket', className)}>
      <span id={id} className="bracket-label">
        {label}
      </span>
      {aside && <span className="bracket-aside">{aside}</span>}
      {children}
    </div>
  );
}
