import * as React from 'react';
import { cn } from '@/lib/utils';

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

/**
 * Swiss International Style Input Component
 *
 * Design Principles:
 * - A field (`.field` in hardware.css): 3px corners and a shallow inset
 * - Ink border for high contrast
 * - Focus ring in blue (primary)
 */
const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, type, ...props }, ref) => {
    return (
      <input
        type={type}
        className={cn(
          'flex h-10 w-full border border-ink bg-white px-3 py-2 text-sm',
          'placeholder:text-steel aria-invalid:border-destructive',
          'focus-visible:outline-none focus-visible:border-primary focus-visible:ring-1 focus-visible:ring-primary',
          'disabled:cursor-not-allowed disabled:opacity-50',
          // Resume text is often in another language than the interface: each line takes
          // the direction of its own text, and an empty field (its placeholder) the page's.
          '[unicode-bidi:plaintext]',
          'field',
          className
        )}
        ref={ref}
        {...props}
      />
    );
  }
);
Input.displayName = 'Input';

export { Input };
