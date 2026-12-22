import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const here = path.dirname(fileURLToPath(import.meta.url));
const HARDWARE = fs
  .readFileSync(path.resolve(here, '../app/(default)/css/hardware.css'), 'utf8')
  .replace(/\/\*[\s\S]*?\*\//g, '');

/** Each `@keyframes step-…` block, by name, with its body. */
const frames = [...HARDWARE.matchAll(/@keyframes (step-[\w-]+)\s*\{([\s\S]*?)\n  \}/g)].map(
  ([, name, body]) => ({ name, body })
);

describe('the motion of the progress steps (hardware.css)', () => {
  it('moves by transform and opacity alone, so no frame needs a repaint or a layout', () => {
    expect(frames.length).toBeGreaterThanOrEqual(6);
    for (const { name, body } of frames) {
      const properties = [...body.matchAll(/^\s*([a-z-]+):/gm)].map(([, property]) => property);
      expect(properties.length, name).toBeGreaterThan(0);
      for (const property of properties) expect(['transform', 'opacity'], name).toContain(property);
    }
  });

  it('never jumps in steps: a stepped mark reads as dropped frames', () => {
    const animations = [...HARDWARE.matchAll(/animation:\s*step-[^;]+;/g)].map(([rule]) => rule);
    expect(animations.length).toBeGreaterThanOrEqual(6);
    for (const rule of animations) expect(rule).not.toMatch(/steps\(/);
  });

  it('picks line by line: it rests on each of the three lines and glides between them', () => {
    const pick = frames.find(({ name }) => name === 'step-pick')!.body;
    const stops = [...pick.matchAll(/translateY\(([\d.]+)(?:px)?\)/g)].map(([, y]) => Number(y));
    expect(new Set(stops).size).toBe(3);
    // A rest is a pair of keyframes on one position.
    expect(pick.match(/%,\s*\n\s*\d+%\s*\{/g)).toHaveLength(3);
  });
});
