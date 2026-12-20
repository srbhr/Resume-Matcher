import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

// The glimmer on an active key lives in hardware.css.
const here = path.dirname(fileURLToPath(import.meta.url));
const HARDWARE = fs
  .readFileSync(path.resolve(here, '../app/(default)/css/hardware.css'), 'utf8')
  .replace(/\/\*[\s\S]*?\*\//g, '');
const GLOBALS = fs.readFileSync(path.resolve(here, '../app/(default)/css/globals.css'), 'utf8');

const ENABLED = ":not(:disabled, [aria-disabled='true'])";
// The chosen option, latched in ink: a fill key or a key row's option. Not a tile (its
// white face shows the choice in its label), not a toggled key (aria-pressed: an undone
// change is a withdrawal, not a choice), and not a key that can't be pressed. rule()
// matches these lists exactly, so adding or dropping a selector fails the tests.
const ACTIVE = [
  `.key[aria-checked='true']:not(.key-tile, :disabled, [aria-disabled='true'])`,
  `.key-row > [aria-checked='true']${ENABLED}`,
];
const BAND = ACTIVE.map((selector) => `${selector}::after`);

/** The declarations of the first rule whose selector list is exactly `selectors`. */
function rule(css: string, selectors: string[]): string {
  const list = selectors.map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join(',\\s*');
  const match = css.match(new RegExp(`(?:^|[{}])\\s*${list}\\s*\\{([^}]*)\\}`));
  if (!match) throw new Error(`no rule for ${selectors.join(', ')}`);
  return match[1];
}

const reducedMotion = HARDWARE.slice(HARDWARE.indexOf('@media (prefers-reduced-motion: reduce)'));

/** WCAG relative luminance of an sRGB colour given as 0-255 channels. */
function luminance([r, g, b]: number[]): number {
  const [R, G, B] = [r, g, b].map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * R + 0.7152 * G + 0.0722 * B;
}

describe('glimmer on an active key (hardware.css)', () => {
  it('sweeps a band across every latched key, over and over', () => {
    const band = rule(HARDWARE, BAND);
    expect(band).toMatch(/content:\s*'';/);
    expect(band).toMatch(/position:\s*absolute;/);
    expect(band).toMatch(/inset:\s*0;/);
    // Clicks go to the key, not the band.
    expect(band).toMatch(/pointer-events:\s*none;/);
    expect(band).toMatch(/animation:\s*key-glimmer 4s ease-in-out infinite;/);
  });

  it('clips the band to the key it lights, so it never crosses a neighbour', () => {
    const key = rule(HARDWARE, ACTIVE);
    expect(key).toMatch(/position:\s*relative;/);
    expect(key).toMatch(/overflow:\s*clip;/);
  });

  it('rests the band off the face, so a still key looks as it always did', () => {
    expect(rule(HARDWARE, BAND)).toMatch(/transform:\s*translateX\(-100%\);/);
    const frames = HARDWARE.match(/@keyframes key-glimmer\s*\{([\s\S]*?\}\s*)\}/)![1];
    // Only transform moves: no layout or paint property in the loop.
    const properties = [...frames.matchAll(/([a-z-]+):\s*[^;]+;/g)].map(([, name]) => name);
    expect(new Set(properties)).toEqual(new Set(['transform']));
    // From off the start edge to off the end edge, then a rest there.
    expect(frames).toMatch(/0%\s*\{\s*transform:\s*translateX\(-100%\);/);
    expect(frames).toMatch(/30%,\s*100%\s*\{\s*transform:\s*translateX\(100%\);/);
  });

  // The same selectors, so the same specificity: a narrower one would lose to the loop.
  it('stops under reduced motion', () => {
    expect(rule(reducedMotion, BAND).trim()).toBe('animation: none;');
  });

  it('keeps white text on the ink face above 4.5:1 where the band is brightest', () => {
    const band = rule(HARDWARE, BAND);
    const alphas = [...band.matchAll(/rgb\(255 255 255 \/ ([\d.]+)\)/g)].map(([, a]) => +a);
    expect(alphas.length).toBeGreaterThan(0);
    const peak = Math.max(...alphas);
    const ink = GLOBALS.match(/--sw-ink:\s*#([0-9a-f]{6})/i)![1];
    const channels = [0, 2, 4].map((i) => parseInt(ink.slice(i, i + 2), 16));
    const lit = channels.map((c) => c * (1 - peak) + 255 * peak);
    expect(1.05 / (luminance(lit) + 0.05)).toBeGreaterThanOrEqual(4.5);
  });
});
