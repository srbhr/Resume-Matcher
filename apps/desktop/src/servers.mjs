/**
 * Starts and stops the two local servers the window needs: the Python backend
 * and the Next.js server. Runs under plain Node too, so the tests need no Electron.
 */

import { spawn, spawnSync } from 'node:child_process';
import { once } from 'node:events';
import {
  closeSync,
  existsSync,
  mkdirSync,
  openSync,
  renameSync,
  statSync,
  writeSync,
} from 'node:fs';
import { createServer } from 'node:net';
import { dirname, join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

import {
  BACKEND_PORT,
  FRONTEND_PORT,
  backendEnv,
  backendHealthUrl,
  frontendEnv,
  frontendOrigin,
} from './config.mjs';

const DESKTOP_DIR = resolve(import.meta.dirname, '..');
const BACKEND_DIR = resolve(DESKTOP_DIR, '..', 'backend');
const BACKEND_PYTHON =
  process.platform === 'win32'
    ? join(BACKEND_DIR, '.venv', 'Scripts', 'python.exe')
    : join(BACKEND_DIR, '.venv', 'bin', 'python');
export const FRONTEND_BUILD_DIR = join(DESKTOP_DIR, 'build', 'frontend');
const FRONTEND_SERVER = join(FRONTEND_BUILD_DIR, 'server.js');
export const BACKEND_LAUNCHER = join(import.meta.dirname, 'backend_launcher.py');

const STOP_GRACE_MS = 8000;
// A server has STOP_GRACE_MS to end before it is killed. This is for one that
// even then does not report its end, so that quitting always finishes.
const STOP_DEADLINE_MS = 10_000;
const START_TIMEOUT_MS = 60_000;
// How often a starting server is asked whether it answers yet. A refused
// connection on loopback costs well under a millisecond.
const READY_POLL_MS = 25;

export function portIsFree(port) {
  return new Promise((resolveFree) => {
    const server = createServer();
    server.once('error', () => resolveFree(false));
    server.listen(port, '127.0.0.1', () => server.close(() => resolveFree(true)));
  });
}

/** Poll `url` until it answers 200. False on timeout, or as soon as `isAlive` says no. */
export async function waitForHttp(url, { timeoutMs, intervalMs = 200, isAlive = () => true }) {
  const deadline = performance.now() + timeoutMs;
  while (performance.now() < deadline) {
    if (!isAlive()) return false;
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(2000) });
      if (response.status === 200) return true;
    } catch {
      // Not listening yet.
    }
    await sleep(intervalMs);
  }
  return false;
}

// A log is kept from one start to the next. Past this size it is set aside as
// `<name>.1` at the next start, in place of the one set aside before, so a
// server's logs stay under about twice this.
export const LOG_ROTATE_BYTES = 1024 * 1024;

/**
 * Open a server's log for appending, readable by its owner only, mark the
 * start in it and return the descriptor. What an earlier run wrote stays: the
 * reason a run failed is still there after the restart. Throws when the file
 * cannot be opened.
 */
export function openLog(logPath) {
  if (statSync(logPath, { throwIfNoEntry: false })?.size > LOG_ROTATE_BYTES) {
    renameSync(logPath, `${logPath}.1`);
  }
  const log = openSync(logPath, 'a', 0o600);
  writeSync(log, `--- started ${new Date().toISOString()} ---\n`);
  return log;
}

/**
 * Start a child in its own process group, with its output in `logPath`. Its
 * standard input is a pipe that closes when this process exits, which is how
 * the backend launcher learns that the app is gone.
 */
export function startProcess(command, args, { cwd, env, logPath }) {
  const log = openLog(logPath);
  try {
    const child = spawn(command, args, {
      cwd,
      env,
      stdio: ['pipe', log, log],
      detached: process.platform !== 'win32',
      windowsHide: true,
    });
    child.once('error', (error) => {
      child.spawnError = error;
    });
    // However the child ends, by a stop or by itself, nothing it started may
    // run on. Not on Windows, where the tree cannot be found once its root has
    // gone (PLAN.md, item 17).
    if (process.platform !== 'win32') child.once('exit', () => signalTree(child, 'SIGKILL'));
    return child;
  } finally {
    closeSync(log);
  }
}

export function isRunning(child) {
  return (
    child.pid !== undefined &&
    !child.spawnError &&
    child.exitCode === null &&
    child.signalCode === null
  );
}

function signalTree(child, signal) {
  if (process.platform === 'win32') {
    spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F'], { windowsHide: true });
    return;
  }
  try {
    process.kill(-child.pid, signal);
  } catch (error) {
    // ESRCH: the whole group has already gone. EPERM: what macOS sometimes
    // answers instead for a moment after the group's leader has exited; asked
    // again, it answered ESRCH. Either way nothing is left to stop.
    if (error.code !== 'ESRCH' && error.code !== 'EPERM') throw error;
  }
}

/** Stop a child and everything it started. Resolves once the child has exited. */
export function stopProcess(child, graceMs = STOP_GRACE_MS) {
  return new Promise((resolveStopped) => {
    if (!isRunning(child)) {
      resolveStopped();
      return;
    }
    const timer = setTimeout(() => signalTree(child, 'SIGKILL'), graceMs);
    // A descendant that ignored the first signal is ended by startProcess,
    // whose listener for the exit runs before this one.
    child.once('exit', () => {
      clearTimeout(timer);
      resolveStopped();
    });
    signalTree(child, 'SIGTERM');
  });
}

/**
 * `{ isRunning, stop, exited }` for an Electron utility process. Free of
 * Electron, so the tests can drive it. `onExit` runs once the process has
 * ended, and `exited` resolves then.
 */
export function trackUtilityProcess(child, { onExit = () => {}, graceMs = STOP_GRACE_MS } = {}) {
  let running = true;
  const exited = new Promise((resolveExited) => {
    child.once('exit', () => {
      running = false;
      onExit();
      resolveExited();
    });
  });

  return {
    isRunning: () => running,
    exited,
    stop() {
      if (!running) return exited;
      // Until the process has spawned it has no pid and kill() does nothing,
      // so a stop that comes first waits for the spawn.
      if (child.pid === undefined) child.once('spawn', () => child.kill());
      else child.kill();
      const timer = setTimeout(() => {
        if (!running || child.pid === undefined) return;
        try {
          process.kill(child.pid, 'SIGKILL');
        } catch (error) {
          // ESRCH: it went between the check and the signal. Thrown from a
          // timer, the error would take the whole app down.
          if (error.code !== 'ESRCH') throw error;
        }
      }, graceMs);
      void exited.then(() => clearTimeout(timer));
      return exited;
    },
  };
}

/**
 * Run every stop. Never rejects: resolves when each has ended or failed, and at
 * the deadline at the latest. Whatever is still running then ends with the app:
 * the backend through its launcher, the Next.js server as a child of Electron.
 */
async function stopAll(stops, deadlineMs) {
  let timer;
  const deadline = new Promise((resolveLate) => {
    timer = setTimeout(resolveLate, deadlineMs, null);
  });
  const settled = Promise.allSettled(stops.map(async (stopOne) => stopOne()));
  const results = await Promise.race([settled, deadline]);
  clearTimeout(timer);
  if (results === null) {
    console.error(`A server had not stopped after ${deadlineMs} ms.`);
    return;
  }
  for (const result of results) {
    if (result.status === 'rejected') console.error('A server failed to stop:', result.reason);
  }
}

/**
 * How the shell runs the backend: uvicorn through the launcher, on loopback.
 *
 * Without its access log, which would put every requested address into
 * backend.log, and two of them carry a secret: the sign-in callback
 * (`/auth/callback?code=...&state=...`) and a page-fit draft
 * (`/api/v1/resumes/render-drafts/<token>`). The backend's own log lines stay.
 */
export function backendCommand(port) {
  return {
    command: BACKEND_PYTHON,
    args: [
      BACKEND_LAUNCHER,
      'uvicorn',
      'app.main:app',
      '--host',
      '127.0.0.1',
      '--port',
      `${port}`,
      '--no-access-log',
    ],
  };
}

/**
 * Start the backend and the frontend together, and wait until both answer.
 * Neither needs the other to start: the frontend only calls the backend when a
 * page asks for data. Returns the address the window loads, a `stop` that ends
 * both, and `died`: a promise that resolves with a message for the user when a
 * server ends that nobody asked to stop (and never resolves otherwise).
 *
 * `forkFrontend(serverPath, { cwd, env, logPath })` runs the Next.js server and
 * returns `{ isRunning, stop, exited }`. `startPdfRenderer(appOrigin)` starts the address
 * the backend sends print jobs to and returns `{ url, token, stop }`. Electron
 * supplies both (src/frontend-process.mjs, src/pdf-renderer.mjs), which keeps
 * this module free of Electron.
 *
 * The rest has the app's own values and is passed in by the tests only: the
 * two ports, the backend's command line (`backend`: `{ command, args }`), the
 * Next.js server's file and how long `stop` waits at most.
 */
export async function startServers({
  dataDir,
  logsDir,
  forkFrontend,
  startPdfRenderer,
  env = process.env,
  backendPort = BACKEND_PORT,
  frontendPort = FRONTEND_PORT,
  backend: backendProgram = backendCommand(backendPort),
  frontendServer = FRONTEND_SERVER,
  stopDeadlineMs = STOP_DEADLINE_MS,
}) {
  if (!existsSync(backendProgram.command)) {
    throw new Error(
      `No backend environment at ${backendProgram.command}. Run "uv sync" in apps/backend.`
    );
  }
  if (!existsSync(frontendServer)) {
    throw new Error(
      `No frontend build at ${frontendServer}. Run "npm run build:frontend" in apps/desktop.`
    );
  }
  // Both ports are fixed (src/config.mjs), so a taken one stops the start:
  // another port would give the window another address.
  for (const port of [backendPort, frontendPort]) {
    if (!(await portIsFree(port))) {
      throw new Error(
        `Port ${port} is in use by another program. Close it, then start Resume Matcher again.`
      );
    }
  }
  mkdirSync(dataDir, { recursive: true });
  mkdirSync(logsDir, { recursive: true });

  const stops = [];
  let stopping = false;
  const stop = () => {
    stopping = true;
    return stopAll(stops, stopDeadlineMs);
  };
  try {
    // First, so the backend is told the address when it starts.
    const pdfRenderer = await startPdfRenderer(frontendOrigin(frontendPort));
    stops.push(pdfRenderer.stop);

    const backendLog = join(logsDir, 'backend.log');
    const backend = startProcess(
      backendProgram.command,
      backendProgram.args,
      // Not apps/backend: the backend reads `.env` from its working folder, and the
      // desktop app is configured from its Settings page, not a developer's `.env`.
      {
        cwd: dataDir,
        env: backendEnv(env, { dataDir, port: backendPort, frontendPort, pdfRenderer }),
        logPath: backendLog,
      }
    );
    stops.push(() => stopProcess(backend));

    const frontendLog = join(logsDir, 'frontend.log');
    const frontend = forkFrontend(frontendServer, {
      cwd: dirname(frontendServer),
      env: frontendEnv(env, { port: frontendPort, backendPort }),
      logPath: frontendLog,
    });
    stops.push(frontend.stop);
    const url = frontendOrigin(frontendPort);

    // The first server that fails ends the wait for the other one.
    const answers = async (address, isAlive, failure) => {
      const up = await waitForHttp(address, {
        timeoutMs: START_TIMEOUT_MS,
        intervalMs: READY_POLL_MS,
        isAlive,
      });
      if (!up) throw new Error(await failure());
    };
    await Promise.all([
      answers(
        backendHealthUrl(backendPort),
        () => isRunning(backend),
        async () => {
          // A program that could not be run at all has no pid and has written
          // nothing to its log. The reason arrives a moment after the spawn.
          if (backend.pid === undefined && !backend.spawnError) await once(backend, 'error');
          return backend.spawnError
            ? `The backend could not be started: ${backend.spawnError.message}`
            : `The backend did not start. See ${backendLog}`;
        }
      ),
      answers(url, frontend.isRunning, () => `The interface did not start. See ${frontendLog}`),
    ]);
    const died = new Promise((resolveDied) => {
      const report = (message) => {
        if (!stopping) resolveDied(message);
      };
      const backendStopped = () => report(`The backend stopped. See ${backendLog}`);
      if (isRunning(backend)) backend.once('exit', backendStopped);
      else backendStopped();
      void frontend.exited.then(() => report(`The interface stopped. See ${frontendLog}`));
    });
    return { url, stop, died };
  } catch (error) {
    await stop();
    throw error;
  }
}
