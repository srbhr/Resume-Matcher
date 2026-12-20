import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { SegmentedControl } from '@/components/ui/segmented-control';

// The latched (selected) look lives in hardware.css.
const HARDWARE = fs
  .readFileSync(
    path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../app/(default)/css/hardware.css'),
    'utf8'
  )
  .replace(/\/\*[\s\S]*?\*\//g, '');

function Harness() {
  const [value, setValue] = useState<'a4' | 'letter' | 'legal'>('a4');
  return (
    <SegmentedControl
      aria-label="Page size"
      value={value}
      onChange={setValue}
      items={[
        { value: 'a4', label: 'A4' },
        { value: 'letter', label: 'Letter' },
        { value: 'legal', label: 'Legal', disabled: true },
      ]}
    />
  );
}

describe('SegmentedControl', () => {
  it('is a radio group of keys with the selected one latched in ink', () => {
    render(<Harness />);
    expect(screen.getByRole('radiogroup', { name: 'Page size' })).toBeInTheDocument();
    const a4 = screen.getByRole('radio', { name: 'A4' });
    expect(a4).toHaveAttribute('aria-checked', 'true');
    expect(a4).toHaveClass('key');
    // Latching is driven by aria-checked, so the look can't drift from the state.
    const latched = HARDWARE.match(
      /\.key\[aria-checked='true'\]:not\(\.key-tile\)[^{]*\{([^}]*)\}/
    );
    expect(latched?.[1]).toMatch(/background-color:\s*var\(--sw-ink\)/);
    expect(latched?.[1]).toMatch(/color:\s*var\(--sw-white\)/);
    expect(latched?.[1]).toMatch(/translate\(2px, 2px\)/);
    expect(screen.getByRole('radio', { name: 'Letter' })).toHaveAttribute('tabindex', '-1');
  });

  it('draws tile options as keycaps that leave the selection to their label', () => {
    render(
      <SegmentedControl
        aria-label="Template"
        variant="tile"
        value="a"
        onChange={() => {}}
        items={[
          { value: 'a', label: 'Single' },
          { value: 'b', label: 'Two column' },
        ]}
      />
    );
    const selected = screen.getByRole('radio', { name: 'Single' });
    expect(selected).toHaveAttribute('aria-checked', 'true');
    // A keycap with no fill of its own: the label draws the selection band.
    expect(selected).toHaveClass('key', 'key-tile', 'p-0');
    expect(selected).not.toHaveClass('outline-2', 'bg-ink');
    // The selected tile only goes down: its own rule keeps the white face.
    const down = HARDWARE.match(/\.key-tile\[aria-checked='true'\]\s*\{([^}]*)\}/);
    expect(down?.[1]).toMatch(/translate\(2px, 2px\)/);
    expect(down?.[1]).not.toMatch(/background/);
  });

  it('joins row options into one key bar', () => {
    render(
      <SegmentedControl
        aria-label="Pages"
        variant="row"
        value="2"
        onChange={() => {}}
        items={[
          { value: '1', label: '1 page' },
          { value: '2', label: '2 pages' },
        ]}
      />
    );
    expect(screen.getByRole('radiogroup', { name: 'Pages' })).toHaveClass('key-row');
    expect(screen.getByRole('radio', { name: '2 pages' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByRole('radio', { name: '1 page' })).not.toHaveClass('key');
    for (const radio of screen.getAllByRole('radio')) {
      expect(radio).not.toHaveClass('focus-visible:outline-offset-2');
    }
    expect(HARDWARE).toMatch(/\.key-row > :focus-visible\s*\{\s*outline-offset: -4px/);
  });

  it('lights every step up to the selected level, and names each step by its label', () => {
    const onChange = vi.fn();
    render(
      <SegmentedControl
        aria-label="Line height"
        variant="steps"
        value="3"
        onChange={onChange}
        items={['1', '2', '3', '4', '5'].map((level) => ({ value: level, label: level }))}
      />
    );
    const steps = screen.getAllByRole('radio');
    expect(steps.map((step) => step.hasAttribute('data-lit'))).toEqual([
      true,
      true,
      true,
      false,
      false,
    ]);
    expect(screen.getByRole('radio', { name: '3' })).toHaveAttribute('aria-checked', 'true');
    for (const step of steps) expect(step).toHaveClass('step');
    fireEvent.keyDown(screen.getByRole('radio', { name: '3' }), { key: 'ArrowRight' });
    expect(onChange).toHaveBeenCalledWith('4');
  });

  it('keeps the tab stop on an enabled option when the selected one is disabled', () => {
    render(
      <SegmentedControl
        aria-label="Page size"
        value="legal"
        onChange={() => {}}
        items={[
          { value: 'a4', label: 'A4' },
          { value: 'letter', label: 'Letter' },
          { value: 'legal', label: 'Legal', disabled: true },
        ]}
      />
    );
    expect(screen.getByRole('radio', { name: 'Legal' })).toHaveAttribute('tabindex', '-1');
    expect(screen.getByRole('radio', { name: 'A4' })).toHaveAttribute('tabindex', '0');
    expect(screen.getByRole('radio', { name: 'Letter' })).toHaveAttribute('tabindex', '-1');
  });

  it('moves with arrow keys, skipping disabled options and wrapping', () => {
    render(<Harness />);
    fireEvent.keyDown(screen.getByRole('radio', { name: 'A4' }), { key: 'ArrowRight' });
    const letter = screen.getByRole('radio', { name: 'Letter' });
    expect(letter).toHaveAttribute('aria-checked', 'true');
    expect(letter).toHaveFocus();
    fireEvent.keyDown(letter, { key: 'ArrowRight' });
    expect(screen.getByRole('radio', { name: 'A4' })).toHaveAttribute('aria-checked', 'true');
  });

  it('moves the other way in a right-to-left page: ArrowLeft goes to the next option', () => {
    const onChange = vi.fn();
    render(
      <div dir="rtl">
        <SegmentedControl
          aria-label="Size"
          value="m"
          onChange={onChange}
          items={[
            { value: 's', label: 'S' },
            { value: 'm', label: 'M' },
            { value: 'l', label: 'L' },
          ]}
        />
      </div>
    );
    fireEvent.keyDown(screen.getByRole('radio', { name: 'M' }), { key: 'ArrowLeft' });
    expect(onChange).toHaveBeenLastCalledWith('l');
    fireEvent.keyDown(screen.getByRole('radio', { name: 'M' }), { key: 'ArrowRight' });
    expect(onChange).toHaveBeenLastCalledWith('s');
  });
});

describe('SegmentedControl groups', () => {
  it('captions runs of grouped options in one radiogroup, and the arrows cross groups', () => {
    const onChange = vi.fn();
    render(
      <SegmentedControl
        aria-label="Provider"
        value="a"
        onChange={onChange}
        items={[
          { value: 'a', label: 'A', group: 'Keys' },
          { value: 'b', label: 'B', group: 'Keys' },
          { value: 'c', label: 'C', group: 'Local' },
        ]}
      />
    );
    expect(screen.getAllByRole('radiogroup')).toHaveLength(1);
    expect(screen.getByText('Keys')).toBeInTheDocument();
    expect(screen.getByText('Local')).toBeInTheDocument();
    expect(screen.getByText('Local').nextElementSibling).toContainElement(
      screen.getByRole('radio', { name: 'C' })
    );

    fireEvent.keyDown(screen.getByRole('radio', { name: 'B' }), { key: 'ArrowRight' });
    expect(onChange).toHaveBeenLastCalledWith('c');
  });

  it('keeps a caption that comes back in a later run as its own run, without a key clash', () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {});
    try {
      render(
        <SegmentedControl
          aria-label="Provider"
          value="a"
          onChange={vi.fn()}
          items={[
            { value: 'a', label: 'A', group: 'Keys' },
            { value: 'b', label: 'B', group: 'Local' },
            { value: 'c', label: 'C', group: 'Keys' },
          ]}
        />
      );
      expect(screen.getAllByText('Keys')).toHaveLength(2);
      expect(error.mock.calls.flat().join(' ')).not.toMatch(/same key/i);
    } finally {
      error.mockRestore();
    }
  });
});
