'use client';

import * as React from 'react';
import { tick } from '@/lib/haptics';
import { cn } from '@/lib/utils';
import { SegmentedControl, type SegmentedControlProps } from './segmented-control';

/** Where the options sit, in degrees from the top: two on each side, clockwise. */
const ANGLES = [-120, -60, 60, 120];
const START = ANGLES[0];
const END = ANGLES[ANGLES.length - 1];

/** How far out the dots are, in disc radiuses. */
const DOT_REACH = 1.3;

/**
 * Where a finger at x,y turns the pointer to, or null at the disc's dead centre. The dial
 * stops at its ends: past the bottom it stays at the end it was nearer, and never wraps.
 */
function fingerAngle(dial: HTMLElement, x: number, y: number, previous: number | null) {
  const box = dial.getBoundingClientRect();
  const dx = x - (box.left + box.width / 2);
  const dy = y - (box.top + box.height / 2);
  if (Math.hypot(dx, dy) < box.width * 0.06) return null;
  const raw = (Math.atan2(dx, -dy) * 180) / Math.PI;
  if (previous !== null && Math.abs(raw - previous) > 180) return previous < 0 ? START : END;
  if (Math.abs(raw) > END) return (previous ?? raw) < 0 ? START : END;
  return raw;
}

type KnobProps<T extends string> = Pick<
  SegmentedControlProps<T>,
  'items' | 'value' | 'onChange' | 'className' | 'aria-label' | 'aria-labelledby'
>;

/**
 * A rotary switch with four positions, mildest first (green to red): a flat disc with one
 * thin pointer, a small dot just off its rim for each option and the option's name beside
 * its dot. Drag the disc, press a name, or use the arrow keys; it only rests on an option.
 * The names are the radio group that keyboards and screen readers use, so the disc is
 * hidden from them.
 */
export function Knob<T extends string>({
  items,
  value,
  onChange,
  className,
  ...aria
}: KnobProps<T>) {
  const [drag, setDrag] = React.useState<number | null>(null);
  const selected = Math.max(
    0,
    items.findIndex((item) => item.value === value)
  );
  // While a finger holds it the pointer follows the finger; let go, it springs to its option.
  const angle = drag ?? ANGLES[selected];

  const turn = (event: React.PointerEvent<HTMLDivElement>) => {
    const next = fingerAngle(event.currentTarget, event.clientX, event.clientY, drag);
    if (next === null) return;
    setDrag(next);
    const distances = ANGLES.slice(0, items.length).map((option) => Math.abs(next - option));
    const nearest = distances.indexOf(Math.min(...distances));
    const item = items[nearest];
    if (!item || item.disabled || nearest === selected) return;
    tick();
    onChange(item.value);
  };
  const disabled = items.every((item) => item.disabled);

  return (
    <div className={cn('knob-panel', className)} data-dragging={drag !== null ? '' : undefined}>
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
        data-disabled={disabled ? '' : undefined}
        onPointerDown={(event) => {
          if (event.button !== 0 || disabled) return;
          event.currentTarget.setPointerCapture?.(event.pointerId);
          turn(event);
        }}
        onPointerMove={(event) => {
          if (drag !== null) turn(event);
        }}
        onPointerUp={() => setDrag(null)}
        onPointerCancel={() => setDrag(null)}
      >
        <span
          className="knob-pointer"
          data-level={selected + 1}
          style={{ rotate: `${angle}deg` }}
        />
      </div>
    </div>
  );
}
