import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const css = fs.readFileSync(
  path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../app/(default)/css/globals.css'),
  'utf8'
);
const shadows = Object.fromEntries(
  [...css.matchAll(/--shadow-sw-([a-z]+):\s*([^;]+);/g)].map(([, name, value]) => [
    name,
    value.trim(),
  ])
);
// Each layer: x y blur spread colour.
const layers = (value: string) =>
  value.split(/,\s*(?=-?\d)/).map((layer) => {
    const [x, y, blur, spread, ...colour] = layer.split(/\s+/);
    return { x, y, blur: parseFloat(blur), spread, colour: colour.join(' ') };
  });
const hardware = fs.readFileSync(
  path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../app/(default)/css/hardware.css'),
  'utf8'
);

describe('Swiss shadow tokens', () => {
  it('defines the solid roles and the nested role', () => {
    expect(Object.keys(shadows).sort()).toEqual(['default', 'lg', 'nested', 'sm', 'xl']);
  });

  it('blurs every shadow a little and lets the page show through it', () => {
    for (const value of Object.values(shadows)) {
      for (const { blur, colour } of layers(value)) {
        expect(blur).toBeGreaterThan(0);
        expect(blur).toBeLessThanOrEqual(36);
        // Ink at 14 to 36%.
        expect(colour).toMatch(/^rgb\(21 38 65 \/ 0\.(1[4-9]|2\d|3[0-6])\)$/);
      }
    }
  });

  it('casts a wider shadow the higher a surface floats', () => {
    const reach = (name: string) => Math.max(...layers(shadows[name]).map((layer) => layer.blur));
    expect(reach('sm')).toBeLessThan(reach('nested') + 1);
    expect(reach('nested')).toBeLessThan(reach('default'));
    expect(reach('default')).toBeLessThan(reach('lg'));
    expect(reach('lg')).toBeLessThan(reach('xl'));
  });

  it('leaves no solid block under a key, a slider cap or a switch', () => {
    expect(hardware).not.toMatch(/\d+px \d+px 0 var\(--sw-shade\)/);
  });
});

describe('snap', () => {
  const rule = (selector: string) =>
    hardware.slice(hardware.indexOf(`\n  ${selector} {`)).split('}')[0];

  it('snaps a switch across in a short travel, and lets it give under the finger', () => {
    expect(rule('.switch-knob')).toContain('width: 20px');
    expect(rule('.switch-knob')).toContain('transform 140ms');
    expect(rule('.switch:not(:disabled):active .switch-knob')).toContain('scale: 0.84');
  });

  it('puts a key down at once', () => {
    expect(rule('.key:active,\n  .key[data-pressed]')).toContain('transition-duration: 0s');
  });
});
