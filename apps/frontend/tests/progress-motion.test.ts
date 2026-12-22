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
    expect(frames.map(({ name }) => name).sort()).toEqual([
      'step-block',
      'step-found',
      'step-look',
      'step-pick',
      'step-scan',
      'step-send',
      'step-write',
    ]);
    for (const { name, body } of frames) {
      const properties = [...body.matchAll(/^\s*([a-z-]+):/gm)].map(([, property]) => property);
      expect(properties.length, name).toBeGreaterThan(0);
      for (const property of properties) expect(['transform', 'opacity'], name).toContain(property);
    }
  });

  it('snaps the running step open: no height or grid row animates', () => {
    const transitions = [
      ...HARDWARE.matchAll(/\.step[\w-]*[^{}]*\{[^}]*transition(?:-property)?:\s*([^;]+);/g),
    ];
    for (const [, value] of transitions)
      expect(value).not.toMatch(/grid|height|width|margin|padding|all/);
  });

  it('never jumps in steps: a stepped mark reads as dropped frames', () => {
    const animations = [...HARDWARE.matchAll(/animation:\s*step-[^;]+;/g)].map(([rule]) => rule);
    // Every keyframe set is in use.
    for (const { name } of frames) expect(animations.join(' '), name).toContain(`${name} `);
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

describe('the colours of the progress steps (hardware.css)', () => {
  const css = HARDWARE.replace(/\/\*[\s\S]*?\*\//g, '');
  /** Every rule whose selector starts with `.step-`, as [selector, body]. */
  const rules = [...css.matchAll(/^ {2}(\.step-[^{]+)\{([^}]*)\}/gm)].map(
    ([, selector, body]) => [selector.trim(), body] as const
  );

  it('keeps lime for the step that is running: done is the normal green', () => {
    const lime = rules.filter(([, body]) => /--sw-on(-light)?\b/.test(body));
    expect(lime.length).toBeGreaterThanOrEqual(2);
    for (const [selector] of lime) expect(selector).toContain("[data-state='current']");

    const done = rules.filter(([selector]) => selector.includes("[data-state='done']"));
    expect(done.length).toBeGreaterThanOrEqual(3);
    for (const [selector, body] of done) expect(body, selector).toMatch(/var\(--sw-success\)/);
  });

  it('draws the line and the bar thin, with no ink outline', () => {
    const line = rules.find(
      ([selector]) => selector === ".step-item[data-state='done']:not(:last-child)::before"
    )!;
    expect(line[1]).toMatch(/border-inline-start:\s*2px solid/);
    const bar = rules.filter(([selector]) => selector.startsWith('.step-block'));
    for (const [selector, body] of bar) expect(body, selector).not.toMatch(/border(-color)?:/);
    expect(bar[0][1]).toMatch(/height:\s*6px/);
  });
});
