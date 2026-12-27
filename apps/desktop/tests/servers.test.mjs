import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { EventEmitter, once } from 'node:events';
import { createServer } from 'node:http';
import { closeSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { after, test } from 'node:test';
import { setTimeout as sleep } from 'node:timers/promises';

import {
  BACKEND_LAUNCHER,
  LOG_ROTATE_BYTES,
  isRunning,
  openLog,
  portIsFree,
  startProcess,
  stopProcess,
  trackUtilityProcess,
  waitForHttp,
} from '../src/servers.mjs';
import { findFreePort } from './support/free-port.mjs';

const scratch = mkdtempSync(join(tmpdir(), 'rm-desktop-'));
after(() => rmSync(scratch, { recursive: true, force: true }));

function listen(handler) {
  return new Promise((resolve) => {
    const server = createServer(handler);
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

/** True when `pid` is one running process. Never true for 0 or below: that is a process group. */
function processExists(pid) {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

/** True once the process is gone, false when it is still there after two seconds. */
async function isGoneSoon(pid) {
  for (let attempt = 0; attempt < 40 && processExists(pid); attempt += 1) {
    await sleep(50);
  }
  return !processExists(pid);
}

/** End what a failed test left running. Only processes the test itself started. */
function endLeftovers(...pids) {
  for (const pid of pids) {
    if (processExists(pid)) process.kill(pid, 'SIGKILL');
  }
}

test('the process helpers take one process only, never a group', () => {
  assert.equal(processExists(process.pid), true);
  // To the system, 0 is the caller's own process group and a negative number
  // another one. A check or a kill aimed there would reach the test run itself.
  for (const group of [0, -1, -process.pid, Number.NaN]) {
    assert.equal(processExists(group), false, `${group}`);
  }
});

test('a free port is free, and an occupied one is not', async () => {
  const port = await findFreePort();
  assert.equal(await portIsFree(port), true);

  const server = await listen((_request, response) => response.end());
  try {
    assert.equal(await portIsFree(server.address().port), false);
  } finally {
    server.close();
  }
});

test('waiting ends when the server answers 200', async () => {
  let calls = 0;
  const server = await listen((_request, response) => {
    calls += 1;
    response.statusCode = calls < 3 ? 503 : 200;
    response.end();
  });
  try {
    const url = `http://127.0.0.1:${server.address().port}/`;
    assert.equal(await waitForHttp(url, { timeoutMs: 5000, intervalMs: 10 }), true);
    assert.equal(calls, 3);
  } finally {
    server.close();
  }
});

test('waiting gives up at the timeout when nothing listens', async () => {
  const url = `http://127.0.0.1:${await findFreePort()}/`;
  assert.equal(await waitForHttp(url, { timeoutMs: 150, intervalMs: 10 }), false);
});

test('waiting stops at once when the process has died', async () => {
  const url = `http://127.0.0.1:${await findFreePort()}/`;
  const started = Date.now();
  const up = await waitForHttp(url, { timeoutMs: 60_000, intervalMs: 10, isAlive: () => false });
  assert.equal(up, false);
  assert.ok(Date.now() - started < 1000);
});

test(
  'a child writes to its log and stops with the processes it started',
  {
    skip: process.platform === 'win32',
  },
  async () => {
    const logPath = join(scratch, 'child.log');
    // The parent ignores SIGTERM, so only the forced stop can end it; its own
    // child must go too.
    const script = `
    const { spawn } = require('node:child_process');
    const grandchild = spawn(process.execPath, ['-e', 'setInterval(() => {}, 1000)']);
    process.on('SIGTERM', () => {});
    console.log('grandchild ' + grandchild.pid);
    setInterval(() => {}, 1000);
  `;
    const child = startProcess(process.execPath, ['-e', script], {
      cwd: scratch,
      env: process.env,
      logPath,
    });
    let log = '';
    for (let attempt = 0; attempt < 100 && !log.includes('grandchild '); attempt += 1) {
      await sleep(50);
      log = readFileSync(logPath, 'utf8');
    }
    const grandchildPid = Number(log.match(/grandchild (\d+)/)?.[1]);
    try {
      assert.equal(isRunning(child), true);
      assert.equal(processExists(grandchildPid), true);

      await stopProcess(child, 200);

      assert.equal(isRunning(child), false);
      assert.equal(await isGoneSoon(grandchildPid), true);
    } finally {
      endLeftovers(child.pid, grandchildPid);
    }
  }
);

test(
  'when a child ends by itself, the processes it started end with it',
  { skip: process.platform === 'win32' },
  async () => {
    const logPath = join(scratch, 'ended-by-itself.log');
    // The grandchild ignores SIGTERM and would run on after its parent's exit.
    const script = `
    const { spawn } = require('node:child_process');
    const grandchild = spawn(
      process.execPath,
      ['-e', "process.on('SIGTERM', () => {}); setInterval(() => {}, 1000)"],
      { stdio: 'ignore' }
    );
    console.log('grandchild ' + grandchild.pid);
    setTimeout(() => process.exit(1), 300);
  `;
    const child = startProcess(process.execPath, ['-e', script], {
      cwd: scratch,
      env: process.env,
      logPath,
    });
    await new Promise((resolve) => child.once('exit', resolve));
    const grandchildPid = Number(readFileSync(logPath, 'utf8').match(/grandchild (\d+)/)?.[1]);
    try {
      assert.equal(Number.isInteger(grandchildPid), true);
      assert.equal(await isGoneSoon(grandchildPid), true);
    } finally {
      endLeftovers(grandchildPid);
    }
  }
);

async function runAndLog(line, logPath) {
  const child = startProcess(process.execPath, ['-e', `console.log('${line}')`], {
    cwd: scratch,
    env: process.env,
    logPath,
  });
  await new Promise((resolve) => child.once('exit', resolve));
}

test('a second start keeps what the first one logged', async () => {
  const logPath = join(scratch, 'kept.log');

  // The run that failed, then the restart after it.
  await runAndLog('why the first run failed', logPath);
  await runAndLog('the second run', logPath);

  const log = readFileSync(logPath, 'utf8');
  assert.match(log, /why the first run failed[\s\S]*--- started .* ---[\s\S]*the second run/);
});

test('a log that has grown past the limit is set aside at the next start', async () => {
  const logPath = join(scratch, 'grown.log');
  writeFileSync(`${logPath}.1`, 'the log before the last one');
  writeFileSync(logPath, 'x'.repeat(LOG_ROTATE_BYTES + 1));

  await runAndLog('after the limit', logPath);

  assert.equal(statSync(`${logPath}.1`).size, LOG_ROTATE_BYTES + 1);
  const log = readFileSync(logPath, 'utf8');
  assert.match(log, /after the limit/);
  assert.equal(log.length < 200, true);
});

test('a log is opened for its owner only, and one that cannot be opened says so at once', () => {
  const logPath = join(scratch, 'private.log');

  const log = openLog(logPath);
  closeSync(log);

  if (process.platform !== 'win32') assert.equal(statSync(logPath).mode & 0o777, 0o600);
  assert.throws(() => openLog(join(scratch, 'no-such-folder', 'x.log')), { code: 'ENOENT' });
});

test('stopping a process that already exited returns', async () => {
  const child = startProcess(process.execPath, ['-e', ''], {
    cwd: scratch,
    env: process.env,
    logPath: join(scratch, 'short.log'),
  });
  await new Promise((resolve) => child.once('exit', resolve));
  await stopProcess(child, 200);
  assert.equal(isRunning(child), false);
});

// A stop that goes wrong never returns, so these tests end themselves.
const STOP_TEST_MS = 5000;

test(
  'a stop finishes when the system refuses the last signal to the group',
  { skip: process.platform === 'win32', timeout: STOP_TEST_MS },
  async (t) => {
    const child = startProcess(process.execPath, ['-e', 'setInterval(() => {}, 1000)'], {
      cwd: scratch,
      env: process.env,
      logPath: join(scratch, 'refused.log'),
    });
    // Just after a group's leader has exited, macOS sometimes answers EPERM
    // where ESRCH is expected: 2 of 1,500 stops of a child with a child of its own.
    const kill = process.kill;
    let refused = 0;
    t.mock.method(process, 'kill', (pid, signal) => {
      if (pid === -child.pid && !isRunning(child)) {
        refused += 1;
        throw Object.assign(new Error('kill EPERM'), { code: 'EPERM' });
      }
      return kill.call(process, pid, signal);
    });

    await stopProcess(child, 200);

    assert.equal(isRunning(child), false);
    assert.equal(refused, 1);
  }
);

// Electron's utility process as the shell sees it: no pid until it has spawned,
// and until then kill() does nothing (measured on Electron 45.8.2).
function fakeUtilityProcess() {
  const child = new EventEmitter();
  child.pid = undefined;
  child.kill = () => {
    if (child.pid === undefined) return false;
    setImmediate(() => child.emit('exit', 0));
    return true;
  };
  child.spawn = () => {
    // No process has this id, so a forced stop that went wrong would hit nothing.
    child.pid = 2 ** 31 - 1;
    child.emit('spawn');
  };
  return child;
}

test(
  'a utility process told to stop before it has spawned stops once it has',
  { timeout: STOP_TEST_MS },
  async () => {
    const child = fakeUtilityProcess();
    let ended = 0;
    const handle = trackUtilityProcess(child, {
      onExit: () => {
        ended += 1;
      },
    });
    assert.equal(handle.isRunning(), true);

    // What a failed start does: the backend could not be spawned, so the
    // frontend is stopped in the same moment it was forked.
    const stopped = handle.stop();
    child.spawn();
    await stopped;

    assert.equal(handle.isRunning(), false);
    assert.equal(ended, 1);
  }
);

test('a running utility process stops, and a stopped one stays stopped', async () => {
  const child = fakeUtilityProcess();
  const handle = trackUtilityProcess(child);
  child.spawn();

  await handle.stop();
  await handle.stop();

  assert.equal(handle.isRunning(), false);
});

test(
  'the forced stop of a utility process that has just gone does not throw',
  { timeout: STOP_TEST_MS },
  async () => {
    const child = fakeUtilityProcess();
    // Told to stop, it does not report its end, and by the time it would be
    // killed no process has its id any more.
    child.kill = () => true;
    const handle = trackUtilityProcess(child, { graceMs: 20 });
    child.spawn();

    void handle.stop();
    await sleep(100);

    assert.equal(handle.isRunning(), true);
  }
);

const hasPython = spawnSync('python3', ['--version']).status === 0;

test(
  'a backend started through the launcher stops when the app that started it is killed',
  { skip: process.platform === 'win32' || !hasPython },
  async () => {
    const port = await findFreePort();
    // Stands in for the app: starts a server the way the shell starts the backend,
    // reports its pid, then stays alive until it is killed.
    const appScript = `
    import { startProcess } from ${JSON.stringify(pathToFileURL(join(import.meta.dirname, '../src/servers.mjs')).href)};
    const child = startProcess(
      'python3',
      [${JSON.stringify(BACKEND_LAUNCHER)}, 'http.server', '${port}', '--bind', '127.0.0.1'],
      { cwd: ${JSON.stringify(scratch)}, env: process.env, logPath: ${JSON.stringify(join(scratch, 'launcher.log'))} }
    );
    console.log('server ' + child.pid);
    setInterval(() => {}, 1000);
  `;
    const app = spawn(process.execPath, ['--input-type=module', '-e', appScript], {
      stdio: ['ignore', 'pipe', 'inherit'],
    });
    let serverPid;
    try {
      const output = await new Promise((resolve) => app.stdout.once('data', resolve));
      serverPid = Number(String(output).match(/server (\d+)/)[1]);
      const url = `http://127.0.0.1:${port}/`;
      assert.equal(await waitForHttp(url, { timeoutMs: 10_000, intervalMs: 50 }), true);

      // A crash or a force-quit: the app gets no chance to stop anything.
      app.kill('SIGKILL');

      for (let attempt = 0; attempt < 100 && processExists(serverPid); attempt += 1) {
        await sleep(50);
      }
      assert.equal(processExists(serverPid), false);
      assert.equal(await portIsFree(port), true);
    } finally {
      app.kill('SIGKILL');
      if (serverPid && processExists(serverPid)) process.kill(serverPid, 'SIGKILL');
    }
  }
);

/** A Python module in the scratch folder, for the launcher to run by name. */
function scratchModule(name, source) {
  writeFileSync(join(scratch, `${name}.py`), source);
  return { ...process.env, PYTHONPATH: scratch };
}

test(
  'a backend that ends by itself ends the launcher at once, with its exit code',
  { skip: !hasPython, timeout: 10_000 },
  async () => {
    // A start that fails: a database this build cannot open, an import error.
    const env = scratchModule('rm_exits_with_three', 'import sys\n\nsys.exit(3)\n');
    // Standard input is a pipe nobody writes to or closes, as the app holds it.
    const launcher = spawn('python3', [BACKEND_LAUNCHER, 'rm_exits_with_three'], {
      env,
      stdio: ['pipe', 'ignore', 'pipe'],
    });
    let errors = '';
    launcher.stderr.on('data', (chunk) => {
      errors += chunk;
    });

    const [code, signal] = await once(launcher, 'exit');

    assert.deepEqual({ code, signal, errors }, { code: 3, signal: null, errors: '' });
  }
);

test(
  'what the backend started is gone after the app is killed, even when it ignores the polite signal',
  { skip: process.platform === 'win32' || !hasPython, timeout: 20_000 },
  async () => {
    const logPath = join(scratch, 'descendant.log');
    const env = scratchModule(
      'rm_keeps_a_child',
      [
        'import subprocess',
        'import sys',
        'import time',
        '',
        'IGNORES_SIGTERM = (',
        '    "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "',
        '    "print(1, flush=True); time.sleep(600)"',
        ')',
        'child = subprocess.Popen([sys.executable, "-c", IGNORES_SIGTERM], stdout=subprocess.PIPE)',
        'child.stdout.readline()',
        'print(f"descendant {child.pid}", flush=True)',
        'time.sleep(600)',
        '',
      ].join('\n')
    );
    // Stands in for the app, as in the test above.
    const appScript = `
    import { startProcess } from ${JSON.stringify(pathToFileURL(join(import.meta.dirname, '../src/servers.mjs')).href)};
    const child = startProcess(
      'python3',
      [${JSON.stringify(BACKEND_LAUNCHER)}, 'rm_keeps_a_child'],
      { cwd: ${JSON.stringify(scratch)}, env: process.env, logPath: ${JSON.stringify(logPath)} }
    );
    console.log('server ' + child.pid);
    setInterval(() => {}, 1000);
  `;
    const app = spawn(process.execPath, ['--input-type=module', '-e', appScript], {
      env,
      stdio: ['ignore', 'pipe', 'inherit'],
    });
    let serverPid;
    let descendantPid;
    try {
      const output = await new Promise((resolve) => app.stdout.once('data', resolve));
      serverPid = Number(String(output).match(/server (\d+)/)[1]);
      for (let attempt = 0; attempt < 100 && !descendantPid; attempt += 1) {
        await sleep(50);
        descendantPid = Number(readFileSync(logPath, 'utf8').match(/descendant (\d+)/)?.[1]);
      }
      assert.equal(descendantPid > 0, true, 'the log names the descendant');
      assert.equal(processExists(descendantPid), true);

      app.kill('SIGKILL');

      assert.equal(await isGoneSoon(serverPid), true);
      assert.equal(await isGoneSoon(descendantPid), true);
    } finally {
      app.kill('SIGKILL');
      endLeftovers(serverPid, descendantPid);
    }
  }
);
