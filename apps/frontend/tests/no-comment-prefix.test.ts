import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const strings = (value: unknown): string[] =>
  typeof value === 'string' ? [value] : Object.values(value as object).flatMap(strings);

/** The interface used to open labels with a code comment's "// ". It says nothing to a reader. */
describe('no "// " in front of interface text', () => {
  it.each(fs.readdirSync(path.join(root, 'messages')))('%s', (file) => {
    const messages = JSON.parse(fs.readFileSync(path.join(root, 'messages', file), 'utf8'));
    expect(strings(messages).filter((text) => text.trimStart().startsWith('//'))).toEqual([]);
  });

  it('components', () => {
    const files = ['app', 'components'].flatMap((folder) =>
      fs
        .readdirSync(path.join(root, folder), { recursive: true, encoding: 'utf8' })
        .filter((file) => file.endsWith('.tsx'))
        .map((file) => path.join(root, folder, file))
    );
    expect(files.filter((file) => fs.readFileSync(file, 'utf8').includes("{'// '}"))).toEqual([]);
  });
});
