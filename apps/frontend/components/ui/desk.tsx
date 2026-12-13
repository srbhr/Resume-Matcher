import { useId } from 'react';
import { cn } from '@/lib/utils';

/**
 * The drafting desk a sheet lies on: a dashed 32px grid with a dot where the lines
 * cross, fading out toward the edges (`.desk-fade` in hardware.css). It fills its
 * positioned parent; give the parent `isolate` and the desk `-z-10` when content
 * sits over it. Decorative, so hidden from assistive technology and from print.
 * Server-safe.
 */
export function Desk({ className }: { className?: string }) {
  const id = useId();
  return (
    <svg
      aria-hidden="true"
      className={cn(
        'desk-fade pointer-events-none absolute inset-0 size-full print:hidden',
        className
      )}
    >
      <defs>
        <pattern id={id} width="32" height="32" patternUnits="userSpaceOnUse">
          <path d="M0 16.5H32M16.5 0V32" strokeDasharray="2 2" className="stroke-hairline" />
          <circle cx="16.5" cy="16.5" r="1.3" className="fill-key-edge" />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}
