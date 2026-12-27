/**
 * The app as a whole: Electron, its window, the real backend and the built
 * interface. Each test starts the app once or twice, in a profile and a log
 * folder of its own, and a window appears for a few seconds.
 *
 * Run with `npm run test:app`. Needs what `npm start` needs (README.md), and
 * both of the app's ports free, so not while the app itself is running.
 */

import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { after, test } from 'node:test';

import electron from 'electron';

import { BACKEND_PORT, FRONTEND_PORT, frontendOrigin } from '../src/config.mjs';
import { backendCommand, FRONTEND_BUILD_DIR, portIsFree } from '../src/servers.mjs';

const PYTHON = backendCommand(BACKEND_PORT).command;
const scratch = mkdtempSync(join(tmpdir(), 'rm-desktop-app-'));
// Every copy of the app these tests started, so that none is left open when a
// test is cut short.
const started = new Set();
after(() => {
  for (const child of started) {
    if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL');
  }
  rmSync(scratch, { recursive: true, force: true });
});

async function whyNot() {
  if (!existsSync(PYTHON)) return 'needs apps/backend/.venv: run "uv sync" in apps/backend';
  if (!existsSync(join(FRONTEND_BUILD_DIR, 'server.js'))) {
    return 'needs the frontend build: run "npm run build:frontend"';
  }
  for (const port of [BACKEND_PORT, FRONTEND_PORT]) {
    if (!(await portIsFree(port))) return `port ${port} is in use: is Resume Matcher running?`;
  }
  return false;
}
const skip = await whyNot();

/**
 * Start Electron with a scenario and wait for it to end. Resolves with how it
 * ended and what the scenario wrote down. A run that outlasts `timeoutMs` is
 * killed, and says so.
 */
async function runApp(scenario, { profile, input = {}, timeoutMs = 60_000 }) {
  const dir = mkdtempSync(join(scratch, 'run-'));
  const child = spawn(
    electron,
    [`--user-data-dir=${profile}`, join(import.meta.dirname, 'scenarios', `${scenario}.mjs`)],
    {
      env: { ...process.env, RM_APP_TEST_DIR: dir, RM_APP_TEST_INPUT: JSON.stringify(input) },
      stdio: 'ignore',
    }
  );
  started.add(child);
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    child.kill('SIGKILL');
  }, timeoutMs);
  const [code] = await once(child, 'exit');
  clearTimeout(timer);
  const resultPath = join(dir, 'result.json');
  return {
    ended: timedOut ? `still running after ${timeoutMs} ms` : `exit code ${code}`,
    findings: existsSync(resultPath) ? JSON.parse(readFileSync(resultPath, 'utf8')) : null,
  };
}

/** True once both of the app's ports can be taken again. */
async function portsAreFree() {
  return (await portIsFree(BACKEND_PORT)) && (await portIsFree(FRONTEND_PORT));
}

/** A profile with one synthetic resume in it. Returns the profile and the resume's id. */
function profileWithResume(name) {
  const profile = join(scratch, name);
  const dataDir = join(profile, 'data');
  mkdirSync(dataDir, { recursive: true });
  const resume = join(scratch, `${name}-resume.json`);
  writeFileSync(
    resume,
    JSON.stringify({
      title: 'Synthetic resume',
      resume_data: {
        personalInfo: { name: 'Jane Doe', title: 'Engineer', email: 'jane@example.com' },
        summary: 'A synthetic resume for the desktop app tests.',
      },
    })
  );
  const created = JSON.parse(
    execFileSync(join(dirname(PYTHON), 'resume-matcher'), ['create_master_resume', `@${resume}`], {
      cwd: dataDir,
      env: { PATH: process.env.PATH, HOME: process.env.HOME, DATA_DIR: dataDir },
      encoding: 'utf8',
    })
  );
  return { profile, resumeId: created.resume_id };
}

test(
  'what the interface keeps in the browser is still there after a quit and a new start',
  { skip, timeout: 150_000 },
  async () => {
    const profile = join(scratch, 'storage');
    // Every key the interface keeps only here (the others come back from the backend).
    const write = {
      resume_matcher_ui_language: 'fr',
      resume_wizard_draft: '{"synthetic":"wizard draft"}',
      'resume_interview_practice:synthetic-id': '{"synthetic":"practice notes"}',
      'resume_builder_draft:synthetic-id': '{"synthetic":"builder draft"}',
      'resume_builder_attachment_draft:synthetic-id': '{"synthetic":"attachment draft"}',
      tailor_length_settings: '{"synthetic":"length"}',
      tracker_hidden_statuses: '["synthetic"]',
      builder_section_rail_folded: 'true',
    };
    const keys = Object.keys(write);

    const first = await runApp('storage', { profile, input: { write, keys } });
    assert.equal(first.ended, 'exit code 0');
    assert.equal(await portsAreFree(), true);
    const second = await runApp('storage', { profile, input: { keys } });

    assert.equal(second.ended, 'exit code 0');
    assert.deepEqual(first.findings, { origin: frontendOrigin(FRONTEND_PORT), stored: write });
    assert.deepEqual(second.findings, first.findings);
  }
);

test(
  'quitting with an unsaved edit asks first, and staying keeps the app working',
  { skip, timeout: 150_000 },
  async () => {
    const { profile, resumeId } = profileWithResume('unsaved');

    const run = await runApp('quit-with-unsaved-changes', { profile, input: { resumeId } });

    assert.deepEqual(run, {
      ended: 'exit code 0',
      findings: {
        nameBefore: 'Jane Doe',
        afterStaying: { asked: 1, windowOpen: true, backend: 200, interface: 200 },
        savedName: 'Jane Edited',
        // The second quit had nothing unsaved to ask about.
        askedInAll: 1,
      },
    });
    assert.equal(await portsAreFree(), true);
  }
);

test('a resume is exported as a PDF that the app printed', { skip, timeout: 150_000 }, async () => {
  const { profile, resumeId } = profileWithResume('export');

  const run = await runApp('export-pdf', { profile, input: { resumeId } });

  assert.deepEqual(run, {
    ended: 'exit code 0',
    findings: {
      status: 200,
      type: 'application/pdf',
      startsWith: '%PDF-',
      overAKilobyte: true,
      windowsAfterwards: 1,
    },
  });
});

test(
  'closing the window during a print ends the app and the print',
  { skip, timeout: 150_000 },
  async () => {
    const { profile, resumeId } = profileWithResume('print');

    const run = await runApp('close-during-print', {
      profile,
      input: { resumeId },
      // Well under the 75 s a print may take.
      timeoutMs: 30_000,
    });

    assert.equal(run.ended, 'exit code 0');
    const { quitAfterMs, ...findings } = run.findings;
    assert.deepEqual(findings, {
      windowsWhilePrinting: 2,
      secondInstance: 'ignored',
      // The backend reports the export as failed.
      export: 503,
      windowsAtQuit: 0,
    });
    assert.equal(quitAfterMs < 2000, true, `${quitAfterMs} ms`);
    assert.equal(await portsAreFree(), true);
  }
);

test(
  'a server that ends while the app is open is reported, and the app quits',
  {
    skip: skip || (process.platform === 'win32' && 'finds the backend with pgrep'),
    timeout: 150_000,
  },
  async () => {
    const run = await runApp('server-ends', { profile: join(scratch, 'server-ends') });

    assert.equal(run.ended, 'exit code 0');
    assert.match(
      run.findings?.errorBox,
      /^Resume Matcher has stopped working: The backend stopped\. See .*backend\.log$/
    );
    assert.equal(await portsAreFree(), true);
  }
);

test(
  'a launch that throws is reported, and the app quits',
  { skip, timeout: 150_000 },
  async () => {
    const run = await runApp('launch-fails', { profile: join(scratch, 'launch-fails') });

    assert.deepEqual(run, {
      ended: 'exit code 0',
      findings: { errorBox: 'Resume Matcher could not start: synthetic failure in the launch' },
    });
  }
);

test(
  'a link that no program opens leaves no error behind',
  { skip, timeout: 150_000 },
  async () => {
    const run = await runApp('outside-link', { profile: join(scratch, 'outside-link') });

    assert.deepEqual(run, {
      ended: 'exit code 0',
      findings: { asked: ['https://example.com/outside'], unhandled: [] },
    });
  }
);
