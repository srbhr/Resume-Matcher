'use client';

import * as React from 'react';
import { tick } from '@/lib/haptics';
import { cn } from '@/lib/utils';
import { inlineStep } from '@/lib/utils/keyboard';

export interface SegmentedItem<T extends string> {
  value: T;
  label: React.ReactNode;
  disabled?: boolean;
  title?: string;
  /** scale only: where its Knob puts it. */
  style?: React.CSSProperties;
  /** A caption for a run of options. Consecutive items with the same group share one. */
  group?: string;
}

export interface SegmentedControlProps<T extends string> {
  items: SegmentedItem<T>[];
  value: T;
  onChange: (value: T) => void;
  /**
   * fill: separate raised keys, the selected one latched down in ink; fits any layout.
   * row: one raised bar split by hairlines, for a few short options in a line.
   * tile: keycaps with no padding of their own, whose label shows the selection itself
   * (the template tiles' ink name band); the selected one only goes down.
   * steps: a level meter, every step up to the selected one lit; the labels are read
   * out, not shown.
   * scale: the names round a Knob, each placed by its own `style`.
   */
  variant?: 'fill' | 'row' | 'tile' | 'steps' | 'scale';
  size?: 'sm' | 'default';
  className?: string;
  /** With grouped items: the layout of each group's options (className lays out the groups). */
  groupClassName?: string;
  'aria-label'?: string;
  'aria-labelledby'?: string;
}

/** Single-select segmented control with radiogroup semantics and arrow-key navigation. */
export function SegmentedControl<T extends string>({
  items,
  value,
  onChange,
  variant = 'fill',
  size = 'default',
  className,
  groupClassName,
  ...aria
}: SegmentedControlProps<T>) {
  const refs = React.useRef<(HTMLButtonElement | null)[]>([]);
  const enabled = items
    .map((item, index) => ({ item, index }))
    .filter(({ item }) => !item.disabled);
  // A disabled button cannot take focus, so a disabled selection hands the tab stop to the
  // first enabled option instead of leaving the group unreachable by keyboard.
  const selectedIndex = items.findIndex((item) => item.value === value && !item.disabled);
  const tabStop = selectedIndex >= 0 ? selectedIndex : (enabled[0]?.index ?? -1);

  const choose = (next: T) => {
    if (next !== value) tick();
    onChange(next);
  };

  const move = (from: number, delta: number) => {
    const pos = enabled.findIndex(({ index }) => index === from);
    const next = enabled[(pos + delta + enabled.length) % enabled.length];
    if (!next) return;
    choose(next.item.value);
    refs.current[next.index]?.focus();
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step =
      event.key === 'ArrowDown'
        ? 1
        : event.key === 'ArrowUp'
          ? -1
          : inlineStep(event.key, event.currentTarget);
    if (step !== 0) {
      event.preventDefault();
      move(index, step);
    }
    if (event.key === 'Home' && enabled[0]) {
      event.preventDefault();
      move(enabled[0].index, 0);
    }
    if (event.key === 'End' && enabled.length) {
      event.preventDefault();
      move(enabled[enabled.length - 1].index, 0);
    }
  };

  const valueIndex = items.findIndex((item) => item.value === value);

  const renderItem = (item: SegmentedItem<T>, index: number) => {
    const selected = item.value === value;
    return (
      <button
        key={item.value}
        ref={(el) => {
          refs.current[index] = el;
        }}
        type="button"
        role="radio"
        aria-checked={selected}
        tabIndex={index === tabStop ? 0 : -1}
        disabled={item.disabled}
        title={item.title}
        style={item.style}
        onClick={() => choose(item.value)}
        onKeyDown={(event) => onKeyDown(event, index)}
        data-lit={variant === 'steps' && index <= valueIndex ? '' : undefined}
        className={cn(
          'focus-visible:outline-2 focus-visible:outline-primary',
          variant !== 'row' && 'focus-visible:outline-offset-2',
          'disabled:cursor-not-allowed',
          variant === 'scale' && 'scale-option disabled:opacity-50',
          variant === 'steps' && 'step shrink-0',
          variant !== 'steps' &&
            variant !== 'scale' &&
            cn(
              'font-mono uppercase tracking-wider',
              size === 'sm' ? 'min-h-8 px-3 text-xs' : 'min-h-10 px-4 text-sm'
            ),
          variant === 'fill' && 'key',
          variant === 'row' && 'disabled:opacity-50',
          variant === 'tile' && 'key key-tile overflow-hidden p-0'
        )}
      >
        {variant === 'steps' ? <span className="sr-only">{item.label}</span> : item.label}
      </button>
    );
  };

  const layout =
    variant === 'row'
      ? 'key-row'
      : variant === 'steps'
        ? 'inline-flex'
        : variant === 'scale'
          ? 'knob-names'
          : 'flex flex-wrap gap-2';

  // Grouped items: one radiogroup (the arrow keys still run through every option), with a
  // caption over each run of options that share a group.
  if (items.some((item) => item.group)) {
    const groups: Array<{ label: string; entries: Array<[SegmentedItem<T>, number]> }> = [];
    items.forEach((item, index) => {
      const label = item.group ?? '';
      const last = groups[groups.length - 1];
      if (last && last.label === label) last.entries.push([item, index]);
      else groups.push({ label, entries: [[item, index]] });
    });
    return (
      <div role="radiogroup" {...aria} className={cn('space-y-4', className)}>
        {groups.map((group) => (
          // A caption can repeat in another run; the run's first item can't.
          <div key={String(group.entries[0][0].value)} className="space-y-2">
            {group.label && (
              <p className="font-mono text-xs uppercase tracking-wider text-steel">{group.label}</p>
            )}
            <div className={cn(layout, groupClassName)}>
              {group.entries.map(([item, index]) => renderItem(item, index))}
            </div>
          </div>
        ))}
      </div>
    );
  }

  return (
    <div role="radiogroup" {...aria} className={cn(layout, className)}>
      {items.map((item, index) => renderItem(item, index))}
    </div>
  );
}
