'use client';

import './ui-sdk.css';
import * as React from 'react';
import { Tooltip, TooltipContent, TooltipTrigger } from '@ui-sdk/react/tooltip';
import type { HintProps } from './hint';

/**
 * Hint drawn with ui-sdk's Tooltip: it shows on hover and on keyboard focus, and
 * Escape closes it. Loaded by Hint after paint, so its runtime stays out of every
 * page's first load.
 */
export function SwissTooltip({ label, children }: HintProps) {
  // The same text as the control's aria-label names it (an icon button), once;
  // any other text describes it (what a toggle's press does now, under its fixed name).
  // A disabled button gets no hover or focus, so it could never show the tooltip
  // (ui-sdk warns about one even with the tooltip off). Its aria-label still names it.
  if (children.props.disabled) return children;
  const names = children.props['aria-label'] === label;
  return (
    <Tooltip type={names ? 'label' : 'description'}>
      <TooltipTrigger render={children} />
      {/* Fades in over 120ms and out over 80ms; at once when moving along a row. */}
      <TooltipContent
        sideOffset={6}
        className="max-w-64 rounded-none bg-ink px-2 py-1 font-mono text-xs text-white transition-opacity duration-120 data-starting-style:opacity-0 data-ending-style:opacity-0 data-ending-style:duration-80 data-instant:transition-none"
      >
        {label}
      </TooltipContent>
    </Tooltip>
  );
}
