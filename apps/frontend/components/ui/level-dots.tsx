import { cn } from '@/lib/utils';

/**
 * A level as a row of dots, `level` of `of` lit, in the current text colour: how far
 * along a scale an option goes (tailoring intensity). Decorative: the option's name
 * carries the meaning. Server-safe.
 */
export function LevelDots({
  level,
  of,
  className,
}: {
  level: number;
  of: number;
  className?: string;
}) {
  return (
    <span aria-hidden="true" className={cn('level-dots', className)}>
      {Array.from({ length: of }, (_, i) => (
        <i key={i} data-lit={i < level ? '' : undefined} />
      ))}
    </span>
  );
}
