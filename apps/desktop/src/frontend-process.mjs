/**
 * Runs the Next.js server in an Electron utility process. The packaged app can
 * then switch off Electron's run-as-Node mode (the `runAsNode` fuse), which
 * would otherwise let any program use the app's binary as a general Node.js.
 */

import { createWriteStream } from 'node:fs';

import { utilityProcess } from 'electron';

import { trackUtilityProcess } from './servers.mjs';

export function forkFrontend(serverPath, { cwd, env, logPath }) {
  const log = createWriteStream(logPath, { mode: 0o600 });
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
