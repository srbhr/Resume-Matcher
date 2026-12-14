import * as React from 'react';
import { cn } from '@/lib/utils';

/**
 * A native range input drawn as a fader (`.fader` in hardware.css): a recessed
 * slot with ticks under it and a raised cap with a centre line. All `<input>`
 * props pass through. Server-safe.
 */
export const RangeSlider = React.forwardRef<
  HTMLInputElement,
  Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type'>
>(function RangeSlider({ className, ...props }, ref) {
  return <input ref={ref} type="range" className={cn('fader w-full', className)} {...props} />;
});
