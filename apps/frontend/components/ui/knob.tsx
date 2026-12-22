'use client';

import * as React from 'react';
import { tick } from '@/lib/haptics';
import { cn } from '@/lib/utils';
import { SegmentedControl, type SegmentedControlProps } from './segmented-control';

/** Where the options sit, in degrees from the top: two on each side, clockwise. */
const ANGLES = [-112, -52, 52, 112];

/** How far out the dots are, in disc radiuses. */
const DOT_REACH = 1.6;

/** The option nearest a point on the disc by angle, or -1 at its dead centre. */
function nearestOption(dial: HTMLElement, x: number, y: number, count: number): number {
  const box = dial.getBoundingClientRect();
  const dx = x - (box.left + box.width / 2);
  const dy = y - (box.top + box.height / 2);
  if (Math.hypot(dx, dy) < box.width * 0.06) return -1;
  const angle = (Math.atan2(dx, -dy) * 180) / Math.PI;
  const distances = ANGLES.slice(0, count).map((option) => Math.abs(angle - option));
  return distances.indexOf(Math.min(...distances));
}

type KnobProps<T extends string> = Pick<
  SegmentedControlProps<T>,
  'items' | 'value' | 'onChange' | 'className' | 'aria-label' | 'aria-labelledby'
>;

/**
 * A rotary switch with four positions, mildest first (green to red): a flat disc with one
 * pointer, a dot round it for each option and the option's name beside its dot. Drag the
 * disc, press a dot or a name, or use the arrow keys; it only rests on an option. The names
 * are the radio group that keyboards and screen readers use, so the disc is hidden from them.
 */
export function Knob<T extends string>({
  items,
  value,
  onChange,
  className,
  ...aria
}: KnobProps<T>) {
  const dragging = React.useRef(false);
  const selected = Math.max(
    0,
    items.findIndex((item) => item.value === value)
  );

  const turn = (event: React.PointerEvent<HTMLDivElement>, pressed: boolean) => {
    const next = nearestOption(event.currentTarget, event.clientX, event.clientY, items.length);
    const item = items[next];
    if (!item || item.disabled || next === selected) return;
    // The dial stops at its ends: a drag on past the bottom doesn't wrap round.
    if (!pressed && items.length > 2 && Math.abs(next - selected) === items.length - 1) return;
    tick();
    onChange(item.value);
  };

  return (
    <div className={cn('knob-panel', className)}>
      <SegmentedControl
        {...aria}
        variant="scale"
        items={items.map((item, index) => {
          const angle = (ANGLES[index] * Math.PI) / 180;
          return {
            ...item,
            style: {
              '--dot-x': (Math.sin(angle) * DOT_REACH).toFixed(3),
              '--dot-y': (Math.cos(angle) * DOT_REACH).toFixed(3),
            } as React.CSSProperties,
            label: (
              <>
                <i aria-hidden="true" className="knob-dot" data-level={index + 1} />
                {item.label}
              </>
            ),
          };
        })}
        value={value}
        onChange={onChange}
      />
      <div
        aria-hidden="true"
        className="knob"
        data-disabled={items.every((item) => item.disabled) ? '' : undefined}
        onPointerDown={(event) => {
          if (event.button !== 0) return;
          dragging.current = true;
          event.currentTarget.setPointerCapture?.(event.pointerId);
          turn(event, true);
        }}
        onPointerMove={(event) => {
          if (dragging.current) turn(event, false);
        }}
        onPointerUp={() => (dragging.current = false)}
        onPointerCancel={() => (dragging.current = false)}
      >
        <span
          className="knob-pointer"
          data-level={selected + 1}
          style={{ rotate: `${ANGLES[selected]}deg` }}
        />
      </div>
    </div>
  );
}
