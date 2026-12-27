/**
 * The backend ends while the app is open, as after a crash.
 */

import { execFileSync } from 'node:child_process';

import { scenario } from './support.mjs';

scenario(async () => {
  // The app's own child that runs the launcher.
  const backend = execFileSync('pgrep', ['-P', String(process.pid), '-f', 'backend_launcher.py'], {
    encoding: 'utf8',
  });
  const pid = Number(backend.trim());
  // Anything else is no single process: 0 would be this app's whole group.
  if (!(Number.isInteger(pid) && pid > 0)) throw new Error('found no one backend of this app');
  process.kill(pid, 'SIGKILL');
  // What the app does about it is in the error box, which support.mjs writes down.
});
