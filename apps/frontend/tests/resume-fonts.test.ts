import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { buildBodyFontMap, buildHeaderFontMap } from '@/lib/types/template-settings';

// The preview renders in the reader's browser and the PDF in the server's Chromium,
// which have different local fonts (Segoe UI and Consolas on Windows, DejaVu in
// Docker). Every resume font stack must start with a face the app ships, or the
// two pick different fonts, wrap lines differently and break pages differently.
const BUNDLED = {
  serif: { family: 'Noto Serif', pkg: 'noto-serif' },
  'sans-serif': { family: 'Noto Sans', pkg: 'noto-sans' },
  mono: { family: 'Noto Sans Mono', pkg: 'noto-sans-mono' },
} as const;

const firstFamily = (stack: string): string =>
  stack
    .split(',')[0]
    .trim()
    .replace(/^["']|["']$/g, '');
const read = (path: string): string => readFileSync(join(process.cwd(), path), 'utf8');

/** Table tags of a WOFF 1.0 file. */
function woffTables(path: string): string[] {
  const bytes = readFileSync(path);
  const count = bytes.readUInt16BE(12);
  return Array.from({ length: count }, (_, i) =>
    bytes.subarray(44 + i * 20, 48 + i * 20).toString('latin1')
  );
}

describe('resume font stacks', () => {
  it.each(['en', 'es', 'zh', 'ja', 'ko', 'ar', undefined])(
    'start with a bundled face for every font choice (locale %s)',
    (locale) => {
      for (const [choice, { family }] of Object.entries(BUNDLED) as [
        keyof typeof BUNDLED,
        { family: string },
      ][]) {
        expect(firstFamily(buildHeaderFontMap(locale)[choice])).toBe(family);
        expect(firstFamily(buildBodyFontMap(locale)[choice])).toBe(family);
      }
    }
  );

  it('places the Arabic face after the primary family and before the system families', () => {
    const arabic = 'var(--font-noto-sans-arabic)';
    for (const choice of Object.keys(BUNDLED) as (keyof typeof BUNDLED)[]) {
      const stack = buildHeaderFontMap('ar')[choice];
      const at = stack.indexOf(arabic);
      expect(at, `${choice} contains the Arabic face`).toBeGreaterThan(-1);
      expect(at, `${choice} puts the Arabic face after the primary family`).toBeGreaterThan(
        stack.indexOf(BUNDLED[choice].family)
      );
      for (const system of ['system-ui', 'ui-sans-serif', 'ui-serif', 'ui-monospace']) {
        const sys = stack.indexOf(system);
        if (sys !== -1) expect(at, `${choice} precedes ${system}`).toBeLessThan(sys);
      }
    }
    expect(buildHeaderFontMap('en')['sans-serif']).not.toContain(arabic);
  });

  it('starts the date and contact-line stack with the bundled mono face', () => {
    const stack = /--resume-font-mono:\s*([^;]+);/.exec(
      read('components/resume/styles/_tokens.css')
    )?.[1];
    expect(stack && firstFamily(stack)).toBe('Noto Sans Mono');
  });

  it('lays resume text out without font hinting', () => {
    // Hinting makes Chromium on Linux round each glyph to whole pixels, so the
    // same font measures wider or narrower there than on macOS or Windows.
    const body = /\.resume-body\s*\{([^}]*)\}/.exec(
      read('components/resume/styles/_base.module.css')
    )?.[1];
    expect(body).toMatch(/text-rendering:\s*geometricPrecision/);
  });

  it('loads every bundled face as static font files wherever a resume renders', () => {
    const component = read('components/dashboard/resume-component.tsx');
    for (const { family, pkg } of Object.values(BUNDLED)) {
      const sheets = [
        ...component.matchAll(new RegExp(`'@fontsource/${pkg}/([\\w-]+\\.css)'`, 'g')),
      ];
      expect(sheets.map((m) => m[1])).toEqual(expect.arrayContaining(['400.css', '700.css']));

      for (const [, sheet] of sheets) {
        const cssPath = require.resolve(`@fontsource/${pkg}/${sheet}`);
        const css = readFileSync(cssPath, 'utf8');
        expect(css).toContain(`font-family: '${family}'`);
        // Chromium writes a variable font (one with an fvar table) into the PDF as a
        // Type 3 font whose letters are unevenly spaced, in print and in extracted text.
        const woff = /url\(\.\/(files\/[\w-]+-latin-\d+-\w+\.woff)\)/.exec(css)?.[1];
        expect(woff, `${pkg}/${sheet} has a latin file`).toBeDefined();
        expect(woffTables(join(dirname(cssPath), woff!))).not.toContain('fvar');
      }
    }
  });
});

it('uses static Arabic files without replacing Latin glyphs in the interface', () => {
  const css = read('app/(default)/css/globals.css');
  const arabic = css.match(/@font-face\s*\{[^}]*Noto Sans Arabic[^}]*\}/g) ?? [];
  expect(arabic).toHaveLength(2);
  for (const weight of [400, 700]) {
    const face = arabic.find((rule) => rule.includes('font-weight: ' + weight));
    expect(face).toMatch(/unicode-range:\s*U\+0600-06FF/);
    const filename = 'noto-sans-arabic-' + weight + '.woff';
    expect(face).toContain(filename);
    expect(woffTables(join(process.cwd(), 'app/fonts', filename))).not.toContain('fvar');
  }
});
