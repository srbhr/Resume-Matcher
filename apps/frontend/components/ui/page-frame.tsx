import * as React from 'react';
import { cn } from '@/lib/utils';
import { Crosses } from './crosses';

/** card: a portrait sheet for one focused task (Tailor). */
export type PageFrameWidth = 'card' | 'narrow' | 'default' | 'wide';
/** screen: fills the viewport and its panes scroll; screen-md: that from md up, a normal page below. */
export type PageFrameHeight = 'auto' | 'screen' | 'screen-md';

/**
 * The page ground behind the frame. plus (v3): a light field of 5px plus marks on
 * a 24px module, from md up; small and pale enough to read in a wide frame's 32px
 * margins. none: the plain ground.
 */
export type PageFrameGround = 'none' | 'plus';

const WIDTH: Record<PageFrameWidth, string> = {
  card: 'max-w-[42rem]',
  narrow: 'max-w-4xl',
  default: 'max-w-[86rem]',
  wide: 'max-w-[104rem]',
};

/**
 * The house page frame: a canvas frame on the ground, 1px ink border, 8px hard
 * shade shadow, and crop marks outside its corners (anchored to it in
 * hardware.css). Server-safe.
 */
export function PageFrame({
  width = 'default',
  height = 'auto',
  ground = 'plus',
  className,
  children,
}: {
  width?: PageFrameWidth;
  height?: PageFrameHeight;
  ground?: PageFrameGround;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        'relative isolate flex w-full items-start justify-center bg-ground px-4 py-12 md:px-8',
        height === 'screen'
          ? 'h-dvh overflow-hidden'
          : height === 'screen-md'
            ? 'min-h-screen md:h-dvh md:min-h-0 md:overflow-hidden'
            : 'min-h-screen'
      )}
    >
      {ground === 'plus' && (
        <Crosses pitch={24} arm={5} className="-z-10 hidden text-shade md:block" />
      )}
      <div
        className={cn(
          'page-frame flex w-full flex-col border border-ink bg-canvas shadow-sw-lg',
          WIDTH[width],
          height === 'screen' && 'max-h-full overflow-hidden',
          height === 'screen-md' && 'md:max-h-full md:overflow-hidden',
          className
        )}
      >
        {children}
      </div>
      <span aria-hidden="true" className="crop-marks print:hidden" />
    </div>
  );
}
