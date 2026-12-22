import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const here = path.dirname(fileURLToPath(import.meta.url));
const read = (file: string) => fs.readFileSync(path.resolve(here, '..', file), 'utf8');
const HARDWARE = read('app/(default)/css/hardware.css').replace(/\/\*[\s\S]*?\*\//g, '');
const GLOBALS = read('app/(default)/css/globals.css');
const DASHBOARD = read('app/(default)/dashboard/page.tsx');

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

describe('the rainbow on the dashboard Tailor button (hardware.css)', () => {
  const key = HARDWARE.match(/\.key-rainbow:not\(:disabled\)\s*\{([^}]*)\}/)![1];

  it('keeps the white label above 4.5:1 on every colour of the band', () => {
    const colours = [...key.matchAll(/#[0-9a-f]{6}/g)].map(([hex]) => hex);
    expect(colours.length).toBeGreaterThanOrEqual(5);
    for (const colour of colours) {
      expect(contrast('#ffffff', colour), colour).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('is slower than the glimmer on a chosen option, and still under reduced motion', () => {
    const seconds = Number(key.match(/animation:\s*key-rainbow ([\d.]+)s/)![1]);
    expect(seconds).toBeGreaterThan(4);
    const reduced = HARDWARE.split('@media (prefers-reduced-motion: reduce)').slice(1).join('');
    expect(reduced).toMatch(/\.key-rainbow:not\(:disabled\)\s*\{\s*animation:\s*none;/);
  });

  it('glows only on hover or keyboard focus of an enabled button', () => {
    expect(HARDWARE.match(/\.rainbow-glow::before\s*\{([^}]*)\}/)![1]).toMatch(/opacity:\s*0;/);
    expect(HARDWARE).toMatch(
      /:enabled:is\(:hover, :focus-visible\)\)::before\s*\{\s*opacity:\s*1;/
    );
  });

  it('is on the dashboard button, inside the wrapper that draws the glow', () => {
    expect(DASHBOARD).toMatch(/className="rainbow-glow">\s*<Button[^>]*className="key-rainbow"/);
  });
});

describe('the knob’s ticks', () => {
  it.each([1, 2, 3, 4])('level %i stands out from the dark dial', (level) => {
    const colour = GLOBALS.match(new RegExp(`--sw-level-${level}:\\s*(#[0-9a-f]{6});`))![1];
    // The lightest part of the dial's face.
    expect(contrast(colour, '#1d3254')).toBeGreaterThanOrEqual(3);
  });
});
