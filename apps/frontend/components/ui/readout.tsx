import { cn } from '@/lib/utils';

/**
 * A display window for a number the app measures (zoom, pages, jobs): lit digits
 * on the dark display, with unlit 8s faintly filling the leading positions up to
 * `digits`. Labels sit before and after it in the small display caps. The unlit
 * digits are drawn by CSS, so they are neither text nor read out: screen readers
 * hear "label value unit". Server-safe.
 */
export function Readout({
  value,
  digits = 0,
  label,
  unit,
  className,
}: {
  value: number | string;
  digits?: number;
  label?: string;
  unit?: string;
  className?: string;
}) {
  const lit = String(value);
  const ghost = '8'.repeat(Math.max(0, digits - lit.length));
  return (
    <span className={cn('readout', className)}>
      {label && <span className="readout-label">{label}</span>}
      <span className="readout-value" data-ghost={ghost || undefined}>
        {lit}
      </span>
      {unit && <span className="readout-label">{unit}</span>}
    </span>
  );
}
