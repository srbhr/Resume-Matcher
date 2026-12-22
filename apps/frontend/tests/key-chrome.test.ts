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

describe('the sheen on the dashboard Tailor button (hardware.css)', () => {
  const sheen = HARDWARE.match(/\.key-chrome:not\(:disabled\)::after\s*\{([^}]*)\}/)![1];

  it('is soft white light only: no dark band, no other hue, never bright enough to wash the key out', () => {
    expect(sheen).not.toMatch(/#[0-9a-f]{3,6}/);
    const alphas = [...sheen.matchAll(/rgb\(255 255 255 \/ ([\d.]+)\)/g)].map(([, a]) => Number(a));
    expect(alphas.length).toBeGreaterThanOrEqual(2);
    expect(Math.max(...alphas)).toBeLessThanOrEqual(0.4);
    expect(sheen.match(/rgb\(/g)).toHaveLength(alphas.length);
  });

  it('passes under the label, and white text over its brightest part stays above 3:1', () => {
    expect(sheen).toMatch(/z-index:\s*-1/);
    expect(HARDWARE).toMatch(/\.key-chrome:not\(:disabled\)\s*\{[^}]*isolation:\s*isolate/);
    // The key's lightest stop is primary itself (.key-primary darkens from it).
    const primary = GLOBALS.match(/--sw-primary:\s*(#[0-9a-f]{6});/i)![1];
    const peak = Math.max(
      ...[...sheen.matchAll(/rgb\(255 255 255 \/ ([\d.]+)\)/g)].map(([, a]) => Number(a))
    );
    const lit = `#${[1, 3, 5]
      .map((i) => parseInt(primary.slice(i, i + 2), 16))
      .map((c) => Math.round(c + (255 - c) * peak))
      .map((c) => c.toString(16).padStart(2, '0'))
      .join('')}`;
    expect(contrast('#ffffff', lit)).toBeGreaterThanOrEqual(3);
  });

  it('rests off the face, clipped by the key, and moves by translate alone', () => {
    expect(HARDWARE).toMatch(/\.key-chrome:not\(:disabled\)\s*\{[^}]*overflow:\s*clip/);
    expect(Number(sheen.match(/translate:\s*(-?\d+)%/)![1])).toBeLessThanOrEqual(-100);
    const frames = HARDWARE.match(/@keyframes key-chrome\s*\{([\s\S]*?)\n  \}/)![1];
    const animated = [...frames.matchAll(/^\s*([a-z-]+):/gm)].map(([, property]) => property);
    expect(animated.length).toBeGreaterThan(0);
    expect(new Set(animated)).toEqual(new Set(['translate']));
  });

  it('is slower than the glimmer on a chosen option, and still under reduced motion', () => {
    const seconds = Number(sheen.match(/animation:\s*key-chrome ([\d.]+)s/)![1]);
    const glimmer = Number(HARDWARE.match(/animation:\s*key-glimmer ([\d.]+)s/)![1]);
    expect(seconds).toBeGreaterThan(glimmer);
    const reduced = HARDWARE.split('@media (prefers-reduced-motion: reduce)').slice(1).join('');
    expect(reduced).toMatch(/\.key-chrome:not\(:disabled\)::after\s*\{\s*animation:\s*none;/);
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
