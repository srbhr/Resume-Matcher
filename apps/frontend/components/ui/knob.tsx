'use client';

import * as React from 'react';
import { tick } from '@/lib/haptics';
import { cn } from '@/lib/utils';
import { SegmentedControl, type SegmentedControlProps } from './segmented-control';

/** The first and the last option sit this far either side of the top, in degrees. */
const REACH = 108;

const optionAngle = (index: number, count: number) =>
  count > 1 ? -REACH + (index * 2 * REACH) / (count - 1) : 0;

/** The option whose tick is nearest a point on the dial, or -1 at its dead centre. */
function nearestOption(dial: HTMLElement, x: number, y: number, count: number): number {
  const box = dial.getBoundingClientRect();
  const dx = x - (box.left + box.width / 2);
  const dy = y - (box.top + box.height / 2);
  if (Math.hypot(dx, dy) < box.width * 0.06) return -1;
  const angle = (Math.atan2(dx, -dy) * 180) / Math.PI;
  const distances = Array.from({ length: count }, (_, i) =>
    Math.abs(angle - optionAngle(i, count))
  );
  return distances.indexOf(Math.min(...distances));
}

type KnobProps<T extends string> = Pick<
  SegmentedControlProps<T>,
  'items' | 'value' | 'onChange' | 'className' | 'aria-label' | 'aria-labelledby'
>;

/**
 * A rotary switch: a dial with one tick per option, mildest first (green to red), and the
 * options' names beside it. Drag the dial, press a tick or a name, or use the arrow keys;
 * it only rests on an option. The names are the radio group that keyboards and screen
 * readers use, so the dial itself is hidden from them.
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
    <div className={cn('flex items-center gap-4', className)}>
      <div
        aria-hidden="true"
        className="knob"
        data-disabled={items.every((item) => item.disabled) ? '' : undefined}
        style={
          { '--knob-angle': `${optionAngle(selected, items.length)}deg` } as React.CSSProperties
        }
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
        {items.map((item, index) => (
          <i
            key={item.value}
            className="knob-tick"
            data-level={index + 1}
            data-lit={index <= selected ? '' : undefined}
            style={{ rotate: `${optionAngle(index, items.length)}deg` }}
          />
        ))}
        <span className="knob-cap" />
        <span className="knob-pointer" />
      </div>
      <SegmentedControl
        {...aria}
        variant="scale"
        size="sm"
        items={items.map((item, index) => ({
          ...item,
          label: (
            <>
              <i aria-hidden="true" className="scale-dot" data-level={index + 1} />
              {item.label}
            </>
          ),
        }))}
        value={value}
        onChange={onChange}
      />
    </div>
  );
}
