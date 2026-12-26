/**
 * Builds apps/frontend for the desktop app and assembles a runnable copy in
 * build/frontend, the same three parts the Dockerfile copies.
 */

import { spawnSync } from 'node:child_process';
import { cpSync, readFileSync, rmSync } from 'node:fs';
import { join, resolve } from 'node:path';

import { BACKEND_ORIGIN } from '../src/config.mjs';
import { FRONTEND_BUILD_DIR } from '../src/servers.mjs';

const FRONTEND_DIR = resolve(import.meta.dirname, '..', '..', 'frontend');
const NEXT_DIR = join(FRONTEND_DIR, '.next');

const build = spawnSync('npm', ['run', 'build'], {
  cwd: FRONTEND_DIR,
  stdio: 'inherit',
  shell: process.platform === 'win32',
  env: {
    ...process.env,
    BACKEND_ORIGIN,
    NEXT_PUBLIC_API_URL: '/',
    NEXT_TELEMETRY_DISABLED: '1',
  },
});
if (build.status !== 0) process.exit(build.status ?? 1);

// The launcher starts the backend on this port; a build that proxies anywhere
// else would load and then fail on every request.
const manifest = readFileSync(join(NEXT_DIR, 'routes-manifest.json'), 'utf8');
if (!manifest.includes(`${BACKEND_ORIGIN}/api/`)) {
  console.error(`The build does not proxy /api to ${BACKEND_ORIGIN}.`);
  process.exit(1);
}

rmSync(FRONTEND_BUILD_DIR, { recursive: true, force: true });
// Real files, not links: Next.js links `.next/node_modules/<package>-<hash>` to
// `node_modules/<package>`, and the packager's copy turns a link into an absolute
// path on the build machine, which breaks on any other and cannot be signed.
const copy = { recursive: true, dereference: true };
cpSync(join(NEXT_DIR, 'standalone'), FRONTEND_BUILD_DIR, copy);
cpSync(join(NEXT_DIR, 'static'), join(FRONTEND_BUILD_DIR, '.next', 'static'), copy);
cpSync(join(FRONTEND_DIR, 'public'), join(FRONTEND_BUILD_DIR, 'public'), copy);
console.log(`Desktop frontend ready in ${FRONTEND_BUILD_DIR}`);
