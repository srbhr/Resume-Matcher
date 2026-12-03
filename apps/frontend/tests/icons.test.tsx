import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { HEADER, importedIcons, plannedIcons } from '../scripts/generate-icons.mjs';
import { ArrowLeft } from '@/components/ui/icons/arrow-left';
import { FileIcon } from '@/components/ui/icons/file-icon';
import { X } from '@/components/ui/icons/x';

/**
 * Icons come from components/ui/icons, generated from @phosphor-icons/core's
 * regular-weight SVGs (`npm run icons`). Each is imported from its own file, so a
 * route ships only the icons it draws.
 */
const root = path.resolve(__dirname, '..');
const dir = path.join(root, 'components/ui/icons');
const regular = (name: string) =>
  [
    ...fs
      .readFileSync(
        path.join(root, 'node_modules/@phosphor-icons/core/assets/regular', name),
        'utf8'
      )
      .matchAll(/ d="([^"]+)"/g),
  ].map((m) => m[1]);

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

  it('draws the regular weight in a 1em box filled with the text colour', () => {
    const { container } = render(<ArrowLeft className="size-4" aria-hidden="true" />);
    const svg = container.querySelector('svg')!;

    expect(svg).toHaveAttribute('viewBox', '0 0 256 256');
    expect(svg).toHaveAttribute('fill', 'currentColor');
    expect(svg).toHaveAttribute('width', '1em');
    expect(svg).toHaveAttribute('height', '1em');
    expect(svg).toHaveAttribute('class', 'size-4');
    expect(svg).toHaveAttribute('aria-hidden', 'true');
    expect([...svg.querySelectorAll('path')].map((p) => p.getAttribute('d'))).toEqual(
      regular('arrow-left.svg')
    );
  });

  it('takes a size for width and height', () => {
    const { container } = render(<X size={20} />);
    expect(container.querySelector('svg')).toHaveAttribute('width', '20');
    expect(container.querySelector('svg')).toHaveAttribute('height', '20');
  });

  it('maps an Icon-suffixed name to its icon, as Phosphor names them', () => {
    const { container } = render(<FileIcon />);
    expect(container.querySelector('path')).toHaveAttribute('d', regular('file.svg')[0]);
  });

  it('refuses an import whose path is not the icon it names', async () => {
    const app = fs.mkdtempSync(path.join(os.tmpdir(), 'icons-'));
    try {
      fs.symlinkSync(path.join(root, 'node_modules'), path.join(app, 'node_modules'));
      for (const dir of ['app', 'components', 'hooks', 'lib']) fs.mkdirSync(path.join(app, dir));
      fs.writeFileSync(
        path.join(app, 'app/page.tsx'),
        "import { ArrowLeft } from '@/components/ui/icons/arrow-right';\n"
      );
      await expect(plannedIcons(app)).rejects.toThrow(
        "Import ArrowLeft from '@/components/ui/icons/arrow-left', not 'arrow-right'"
      );
    } finally {
      fs.rmSync(app, { recursive: true, force: true });
    }
  });
});
