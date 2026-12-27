/**
 * Runs the Next.js server in an Electron utility process. The packaged app can
 * then switch off Electron's run-as-Node mode (the `runAsNode` fuse), which
 * would otherwise let any program use the app's binary as a general Node.js.
 */

import { createWriteStream } from 'node:fs';

import { utilityProcess } from 'electron';

import { openLog, trackUtilityProcess } from './servers.mjs';

export function forkFrontend(serverPath, { cwd, env, logPath }) {
  // Opened before the fork, so a log that cannot be opened fails the start
  // with its reason. A stream that opened the file itself would report that
  // in an 'error' event later, and an unhandled one ends the app.
  const log = createWriteStream(logPath, { fd: openLog(logPath) });
  // A write that fails later (a full disk) costs log lines, not the app.
  log.on('error', (error) => console.error(`Could not write to ${logPath}: ${error.message}`));
  const child = utilityProcess.fork(serverPath, [], {
    cwd,
    env,
    stdio: 'pipe',
    serviceName: 'Resume Matcher interface',
  });
  child.stdout.pipe(log, { end: false });
  child.stderr.pipe(log, { end: false });
  return trackUtilityProcess(child, { onExit: () => log.end() });
}
