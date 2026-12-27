/**
 * The values the shell repeats from the backend, compared with the backend's
 * own. A print page added on one side only exports in the web app and fails in
 * the desktop app, with every other test passing.
 */

import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { after, test } from 'node:test';

import { MAX_RENDER_MS, PRINT_ERROR_ATTRIBUTE, SELECTORS } from '../src/pdf-request.mjs';
import { backendCommand } from '../src/servers.mjs';

const BACKEND_DIR = resolve(import.meta.dirname, '..', '..', 'backend');
const PYTHON = backendCommand(0).command;
const READ_THE_BACKEND = `
import json
from app import pdf
print(json.dumps({
    "selectors": list(pdf.PRINT_SELECTORS),
    "errorAttribute": pdf.PRINT_ERROR_ATTRIBUTE,
    "maxRenderSeconds": pdf.PDF_RENDER_TIMEOUT_MAX_SECONDS,
}))
`;

const scratch = mkdtempSync(join(tmpdir(), 'rm-desktop-contract-'));
after(() => rmSync(scratch, { recursive: true, force: true }));

test(
  'the shell prints the pages the backend asks for, marks errors the same way and waits as long',
  { skip: !existsSync(PYTHON) && 'needs apps/backend/.venv: run "uv sync" in apps/backend' },
  () => {
    // In a folder of its own, so no .env and no data of a developer is read.
    const backend = JSON.parse(
      execFileSync(PYTHON, ['-c', READ_THE_BACKEND], {
        cwd: scratch,
        env: { PATH: process.env.PATH, PYTHONPATH: BACKEND_DIR, DATA_DIR: scratch },
        encoding: 'utf8',
      })
    );

    assert.deepEqual([...SELECTORS].sort(), backend.selectors.sort());
    assert.equal(PRINT_ERROR_ATTRIBUTE, backend.errorAttribute);
    assert.equal(MAX_RENDER_MS, backend.maxRenderSeconds * 1000);
  }
);
