import { fireEvent, render, screen, within } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Knob } from '@/components/ui/knob';

const ITEMS = ['nudge', 'keywords', 'full', 'heavy'].map((value) => ({ value, label: value }));
const vibrate = vi.fn();
const changed = vi.fn();

function Harness({ start = 'nudge', disabled = false }: { start?: string; disabled?: boolean }) {
  const [value, setValue] = useState(start);
  return (
    <Knob
      aria-label="Intensity"
      items={ITEMS.map((item) => ({ ...item, disabled }))}
      value={value}
      onChange={(next) => {
        changed(next);
        setValue(next);
      }}
    />
  );
}

/** The dial, 100px across with its centre at 50,50: jsdom lays nothing out. */
function dial(): HTMLElement {
  const element = document.querySelector<HTMLElement>('.knob')!;
  element.getBoundingClientRect = () => new DOMRect(0, 0, 100, 100);
  return element;
}

/** A point on the dial's rim, `degrees` clockwise from the top. */
function at(degrees: number) {
  const angle = (degrees * Math.PI) / 180;
  return {
    pointerId: 1,
    button: 0,
    clientX: 50 + 45 * Math.sin(angle),
    clientY: 50 - 45 * Math.cos(angle),
  };
}

const chosen = () => screen.getByRole('radio', { checked: true }).textContent;

beforeEach(() => {
  vi.clearAllMocks();
  Object.defineProperty(navigator, 'vibrate', { value: vibrate, configurable: true });
});
afterEach(() => {
  Reflect.deleteProperty(navigator, 'vibrate');
});

describe('Knob', () => {
  it('rests only on its options: a press goes to the nearest one', () => {
    render(<Harness />);
    fireEvent.pointerDown(dial(), at(25));
    expect(chosen()).toBe('full');
    fireEvent.pointerUp(dial(), at(25));
    fireEvent.pointerDown(dial(), at(-50));
    expect(chosen()).toBe('keywords');
  });

  it('turns while dragged and clicks once for each option it passes', () => {
    render(<Harness />);
    const knob = dial();
    fireEvent.pointerDown(knob, at(-112));
    for (const degrees of [-80, -40, -20, 20, 40, 90, 110])
      fireEvent.pointerMove(knob, at(degrees));
    expect(changed.mock.calls.flat()).toEqual(['keywords', 'full', 'heavy']);
    expect(vibrate).toHaveBeenCalledTimes(3);
    fireEvent.pointerUp(knob, at(110));
    fireEvent.pointerMove(knob, at(-112));
    expect(chosen()).toBe('heavy');
  });

  it('stops at its ends: dragging on past the bottom does not jump from heavy to light', () => {
    render(<Harness start="heavy" />);
    const knob = dial();
    fireEvent.pointerDown(knob, at(112));
    fireEvent.pointerMove(knob, at(170));
    fireEvent.pointerMove(knob, at(-170));
    fireEvent.pointerMove(knob, at(-120));
    expect(changed).not.toHaveBeenCalled();
  });

  it('is not turned by scrolling over it', () => {
    render(<Harness />);
    fireEvent.wheel(dial(), { deltaY: 200 });
    expect(changed).not.toHaveBeenCalled();
  });

  it('works by name and with the arrow keys, as one group', () => {
    render(<Harness />);
    const group = screen.getByRole('radiogroup', { name: 'Intensity' });
    fireEvent.click(within(group).getByRole('radio', { name: 'heavy' }));
    expect(chosen()).toBe('heavy');
    fireEvent.keyDown(screen.getByRole('radio', { checked: true }), { key: 'ArrowUp' });
    expect(chosen()).toBe('full');
    expect(vibrate).toHaveBeenCalledTimes(2);
  });

  it.each([
    ['nudge', '1'],
    ['keywords', '2'],
    ['full', '3'],
    ['heavy', '4'],
  ])('points at the chosen option’s name, in its colour (%s)', (start, level) => {
    render(<Harness start={start} />);
    const pointer = document.querySelector<HTMLElement>('.knob-pointer')!;
    expect(pointer.dataset.level).toBe(level);
    const angle = (parseFloat(pointer.style.rotate) * Math.PI) / 180;
    const style = screen.getByRole('radio', { checked: true }).style;
    const x = Number(style.getPropertyValue('--dot-x'));
    const y = Number(style.getPropertyValue('--dot-y'));
    expect(Math.atan2(x, y)).toBeCloseTo(angle, 2);
  });

  it('names two options on each side, mildest at the bottom left, running clockwise', () => {
    render(<Harness />);
    const places = screen.getAllByRole('radio').map((radio) => {
      const at = (axis: string) => Math.sign(Number(radio.style.getPropertyValue(`--dot-${axis}`)));
      return [radio.textContent, at('x') < 0 ? 'left' : 'right', at('y') < 0 ? 'low' : 'high'];
    });
    expect(places).toEqual([
      ['nudge', 'left', 'low'],
      ['keywords', 'left', 'high'],
      ['full', 'right', 'high'],
      ['heavy', 'right', 'low'],
    ]);
    // The names stand alone: no dot in front of them.
    expect(document.querySelectorAll('.knob-dot')).toHaveLength(0);
  });

  it('does not turn while disabled', () => {
    render(<Harness disabled />);
    // The names dim with the disc, so nothing looks live.
    for (const radio of screen.getAllByRole('radio'))
      expect(radio).toHaveClass('disabled:opacity-50');
    fireEvent.pointerDown(dial(), at(112));
    expect(changed).not.toHaveBeenCalled();
  });
});
