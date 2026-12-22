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

describe('the glimmer on the dashboard Tailor button (hardware.css)', () => {
  const key = HARDWARE.match(/\.key-chrome:not\(:disabled\)\s*\{([^}]*)\}/)![1];

  it('is one band of cool metal: no other hue, and only its thin edge is too bright for text', () => {
    const colours = [...key.matchAll(/#[0-9a-f]{6}/g)].map(([hex]) => hex);
    expect(colours.length).toBeGreaterThanOrEqual(3);
    for (const colour of colours) {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(colour.slice(i, i + 2), 16));
      expect(b >= g && g >= r, colour).toBe(true);
    }
    expect(colours.filter((colour) => contrast('#ffffff', colour) < 4.5)).toHaveLength(1);
  });

  it('is slower than the glimmer on a chosen option, and still under reduced motion', () => {
    const seconds = Number(key.match(/animation:\s*key-chrome ([\d.]+)s/)![1]);
    expect(seconds).toBeGreaterThan(4);
    const reduced = HARDWARE.split('@media (prefers-reduced-motion: reduce)').slice(1).join('');
    expect(reduced).toMatch(/\.key-chrome:not\(:disabled\)\s*\{\s*animation:\s*none;/);
  });

  it('is on the dashboard button, with nothing lit behind it', () => {
    expect(DASHBOARD).toMatch(/className="key-chrome"/);
    expect(`${HARDWARE}${DASHBOARD}`).not.toMatch(/rainbow|glow/);
  });
});

describe('the knob’s level colours', () => {
  it.each([1, 2, 3, 4])('level %i stands out as the pointer on the dark disc', (level) => {
    const token = (name: string) =>
      GLOBALS.match(new RegExp(`--sw-${name}:\\s*(#[0-9a-f]{6});`))![1];
    expect(contrast(token(`level-${level}`), token('ink'))).toBeGreaterThanOrEqual(3);
  });
});
