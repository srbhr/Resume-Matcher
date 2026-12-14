import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { HEADER, fileOf, importedIcons, plannedIcons } from '../scripts/generate-icons.mjs';
import { DRAWINGS, ICONS } from '../scripts/icon-set.mjs';
import {
  area,
  compile,
  cut,
  mirror,
  mismatches,
  parse,
  rect,
  windingAt,
} from '../scripts/icon-geometry.mjs';
import { ArrowLeft } from '@/components/ui/icons/arrow-left';
import { ArrowRight } from '@/components/ui/icons/arrow-right';
import { FileIcon } from '@/components/ui/icons/file-icon';
import { UserPlus } from '@/components/ui/icons/user-plus';
import { X } from '@/components/ui/icons/x';

/**
 * Icons come from components/ui/icons, generated from the v3 drawings in
 * scripts/icon-set.mjs (`npm run icons`). Each is imported from its own file, so a
 * route ships only the icons it draws.
 */
const root = path.resolve(__dirname, '..');
const dir = path.join(root, 'components/ui/icons');
const drawingOf = (ref: string | { drawing: string }) =>
  typeof ref === 'string' ? ref : ref.drawing;
const paths = (container: HTMLElement) =>
  [...container.querySelectorAll('path')].map((p) => p.getAttribute('d'));

/** Writes a throwaway app whose one page holds `source`, and plans its icons. */
async function planFor(source: string) {
  const app = fs.mkdtempSync(path.join(os.tmpdir(), 'icons-'));
  try {
    for (const sub of ['app', 'components', 'hooks', 'lib']) fs.mkdirSync(path.join(app, sub));
    fs.writeFileSync(path.join(app, 'app/page.tsx'), source);
    return await plannedIcons(app);
  } finally {
    fs.rmSync(app, { recursive: true, force: true });
  }
}

describe('components/ui/icons', () => {
  it('holds exactly the icons the app imports, as npm run icons writes them', async () => {
    const planned = await plannedIcons(root);
    const generated = fs
      .readdirSync(dir)
      .filter((f) => fs.readFileSync(path.join(dir, f), 'utf8').startsWith(HEADER));

    expect(generated.sort()).toEqual(Object.keys(planned).sort());
    for (const [file, contents] of Object.entries(planned)) {
      expect(fs.readFileSync(path.join(dir, file), 'utf8'), file).toBe(contents);
    }
    expect(Object.keys(planned)).toHaveLength(importedIcons(root).length);
  });

  it('draws in a 24-unit, 1em box filled with the text colour', () => {
    const { container } = render(<ArrowLeft className="size-4" aria-hidden="true" />);
    const svg = container.querySelector('svg')!;

    expect(svg).toHaveAttribute('viewBox', '0 0 24 24');
    expect(svg).toHaveAttribute('fill', 'currentColor');
    expect(svg).toHaveAttribute('width', '1em');
    expect(svg).toHaveAttribute('height', '1em');
    expect(svg).toHaveAttribute('class', 'size-4');
    expect(svg).toHaveAttribute('aria-hidden', 'true');
    expect(paths(container)).toEqual([compile(DRAWINGS.back.shapes)]);
  });

  it('takes a size for width and height', () => {
    const { container } = render(<X size={20} />);
    expect(container.querySelector('svg')).toHaveAttribute('width', '20');
    expect(container.querySelector('svg')).toHaveAttribute('height', '20');
  });

  it('names each file after its export, and lets several share a drawing', () => {
    expect(fileOf('FileIcon')).toBe('file-icon');
    expect(fileOf('TextB')).toBe('text-b');
    expect(fileOf('ArrowsClockwise')).toBe('arrows-clockwise');
    // FileIcon and FileText both draw the page.
    expect(ICONS['file-icon']).toBe('page');
    expect(ICONS['file-text']).toBe('page');
    const { container } = render(<FileIcon />);
    expect(paths(container)).toEqual([compile(DRAWINGS.page.shapes)]);
  });

  it('mirrors a drawing for its opposite, so the right arrow points right', () => {
    const left = render(<ArrowLeft />).container;
    const right = render(<ArrowRight />).container;
    const [l] = paths(left) as string[];
    const [r] = paths(right) as string[];
    expect(r).toBe(mirror(l));
    // The head sits at the left of one and the right of the other; the shaft stops short.
    expect(windingAt(l, 4, 12)).not.toBe(0);
    expect(windingAt(l, 22, 12)).toBe(0);
    expect(windingAt(r, 20, 12)).not.toBe(0);
    expect(windingAt(r, 2, 12)).toBe(0);
  });

  it('paints an accent part orange through its token, the rest in the text colour', () => {
    const { container } = render(<UserPlus />);
    const [person, plus] = [...container.querySelectorAll('path')];
    expect(person).not.toHaveAttribute('class');
    expect(plus).toHaveClass('icon-accent');
    const css = (file: string) =>
      fs.readFileSync(path.join(root, 'app/(default)/css', file), 'utf8');
    expect(css('hardware.css')).toMatch(/\.icon-accent\s*\{\s*fill:\s*var\(--sw-icon-accent\);/);
    expect(css('globals.css')).toMatch(/--sw-icon-accent:\s*#ff5a1f;/);
  });

  it('refuses an import whose path is not the icon it names', async () => {
    await expect(
      planFor("import { ArrowLeft } from '@/components/ui/icons/arrow-right';\n")
    ).rejects.toThrow(
      "Import ArrowLeft from '@/components/ui/icons/arrow-left', not 'arrow-right'"
    );
  });

  it('refuses an icon that has no drawing', async () => {
    await expect(
      planFor("import { Sparkle } from '@/components/ui/icons/sparkle';\n")
    ).rejects.toThrow('sparkle has no drawing: add one to scripts/icon-set.mjs');
  });

  it('maps only to drawings that exist, and keeps no drawing nothing uses', () => {
    const used = new Set(Object.values(ICONS).map(drawingOf));
    for (const name of used) expect(DRAWINGS, name).toHaveProperty(name);
    expect(Object.keys(DRAWINGS).filter((name) => !used.has(name))).toEqual([]);
  });
});

describe('icon geometry', () => {
  it('winds solids clockwise and holes against them, whichever way they were drawn', () => {
    // Both drawn counter-clockwise.
    const d = compile(['M0 0V10H10V0Z', cut('M2 2V6H6V2Z')]);
    const [solid, hole] = parse(d);
    expect(area(solid)).toBeGreaterThan(0);
    expect(area(hole)).toBeLessThan(0);
    expect(windingAt(d, 4, 4)).toBe(0);
    expect(windingAt(d, 8, 8)).not.toBe(0);
  });

  it('keeps a shape painted over a hole', () => {
    const shapes = [rect(0, 0, 10, 10), cut(rect(2, 2, 6, 6)), rect(4, 4, 2, 2)];
    expect(windingAt(compile(shapes), 5, 5)).not.toBe(0);
    expect(windingAt(compile(shapes), 3, 3)).toBe(0);
  });

  it('reports where a hole over two solids would stay filled', () => {
    const shapes = [rect(0, 0, 10, 10), rect(0, 0, 10, 10), cut(rect(2, 2, 6, 6))];
    expect(mismatches(shapes, 1).length).toBeGreaterThan(0);
  });

  it('fills every drawing exactly as painting its shapes in order would, inside the box', () => {
    for (const [name, drawing] of Object.entries(DRAWINGS)) {
      for (const shapes of [drawing.shapes, drawing.accent ?? []]) {
        if (shapes.length === 0) continue;
        expect(mismatches(shapes).slice(0, 5), name).toEqual([]);
        const subpaths = parse(compile(shapes)) as { start: number[]; segs: { to: number[] }[] }[];
        const points = subpaths.flatMap((sub) => [sub.start, ...sub.segs.map((seg) => seg.to)]);
        for (const [x, y] of points) {
          expect(x >= 0 && x <= 24 && y >= 0 && y <= 24, `${name} at ${x},${y}`).toBe(true);
        }
      }
    }
  });
});
