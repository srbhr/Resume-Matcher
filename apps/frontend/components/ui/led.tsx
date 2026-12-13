import { cn } from '@/lib/utils';

/**
 * A 9px status lamp: ink when on, an empty ring when off. Decorative: the text
 * beside it carries the meaning. Server-safe.
 */
export function Led({ on, className }: { on: boolean; className?: string }) {
  return <span aria-hidden="true" data-on={on || undefined} className={cn('led', className)} />;
}
