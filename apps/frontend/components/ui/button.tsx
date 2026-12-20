import * as React from 'react';
import { cn } from '@/lib/utils';

/**
 * Swiss button, drawn as a raised key (v3): it stands on an under-edge cast down
 * and to the right, and presses 2px into it (`.key` in app/(default)/css/hardware.css, which holds the
 * edge, the face and the disabled look). Ghost and link stay flat.
 *
 * - default: blue (primary), the one primary action per region
 * - destructive / outline-destructive: delete, remove
 * - success: confirm, complete
 * - warning: risky but reversible, orange key with ink text
 * - outline (white key) / secondary (grey key) / ghost / link: everything else
 */
export type ButtonVariant =
  | 'default'
  | 'destructive'
  | 'outline-destructive'
  | 'success'
  | 'warning'
  | 'outline'
  | 'secondary'
  | 'ghost'
  | 'link';

export type ButtonSize = 'default' | 'sm' | 'lg' | 'icon' | 'icon-sm' | 'icon-xs';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

// A key's own shadow is its edge, so focus is an outline, never a ring (a ring is a
// box-shadow and would replace the edge).
const BASE = cn(
  'relative inline-flex items-center justify-center gap-2 whitespace-nowrap',
  'font-mono text-sm font-medium uppercase tracking-wide',
  'transition-[transform,box-shadow,background-color,color]',
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary',
  'disabled:pointer-events-none',
  "[&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4 [&_svg]:shrink-0"
);

const VARIANTS: Record<ButtonVariant, string> = {
  default: 'key key-primary',
  destructive: 'key key-destructive',
  'outline-destructive':
    'key border-destructive text-destructive disabled:border-key-edge disabled:text-ink-soft aria-disabled:border-key-edge aria-disabled:text-ink-soft',
  success: 'key key-success',
  warning: 'key key-warning',
  outline: 'key',
  secondary: 'key key-grey',
  ghost:
    'rounded-none border-none bg-transparent text-ink shadow-none hover:bg-panel active:bg-panel-hover disabled:opacity-50',
  link: 'h-auto rounded-none border-none bg-transparent p-0 text-primary-text underline-offset-4 shadow-none hover:underline disabled:opacity-50',
};

// WCAG 2.2 AA target size (2.5.8) is 24×24; 44×44 is the house target (2.5.5 AAA).
// The ::before overlay grows compact icon buttons to ~44px of hit area without
// changing layout. Keep a gap-3 or larger between them so hit areas don't overlap.
const HIT = "before:absolute before:-inset-1.5 before:content-['']";
const HIT_XS = "before:absolute before:-inset-1 before:content-['']";

const SIZES: Record<ButtonSize, string> = {
  default: 'h-10 px-6 py-2',
  sm: 'h-8 px-4 py-1 text-xs',
  lg: 'h-12 px-8 py-3 text-base',
  icon: cn('h-11 w-11 p-0', HIT),
  'icon-sm': cn('h-8 w-8 p-0', HIT),
  'icon-xs': cn('h-6 w-6 p-0', HIT_XS),
};

export function buttonClass({
  variant = 'default',
  size = 'default',
  className,
}: { variant?: ButtonVariant; size?: ButtonSize; className?: string } = {}): string {
  return cn(BASE, VARIANTS[variant], SIZES[size], className);
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'default', size = 'default', ...props }, ref) => (
    <button ref={ref} className={buttonClass({ variant, size, className })} {...props} />
  )
);
Button.displayName = 'Button';

export { Button };
