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
  process.kill(Number(backend.trim()), 'SIGKILL');
  // What the app does about it is in the error box, which support.mjs writes down.
});
