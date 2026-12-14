import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import en from '@/messages/en.json';
import { PROCESSING_ERRORS, processingErrorKey } from '@/lib/processing-errors';

/** Why the AI couldn't read a resume: the backend's codes, explained here. */
describe('processing errors', () => {
  it('knows exactly the codes the backend records', () => {
    const backend = readFileSync(
      path.join(__dirname, '..', '..', 'backend', 'app', 'services', 'processing_errors.py'),
      'utf8'
    );
    const tuple = backend.match(/PARSE_FAILURES[^=]*=\s*\(([\s\S]*?)\)/)?.[1] ?? '';
    const codes = [...tuple.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(codes.length).toBeGreaterThan(0);
    expect([...PROCESSING_ERRORS].sort()).toEqual(codes.sort());
  });

  it('explains every code but unknown, in the UI strings', () => {
    for (const code of PROCESSING_ERRORS) {
      const key = processingErrorKey(code);
      if (code === 'unknown') {
        expect(key).toBeNull();
        continue;
      }
      expect(key).toBe(`processingErrors.${code}`);
      expect((en.processingErrors as Record<string, string>)[code]).toBeTruthy();
    }
  });

  it('says nothing more for a missing or unfamiliar code', () => {
    expect(processingErrorKey(null)).toBeNull();
    expect(processingErrorKey(undefined)).toBeNull();
    expect(processingErrorKey('model_from_a_newer_backend')).toBeNull();
  });
});
