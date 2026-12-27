import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  BACKEND_ORIGIN,
  BACKEND_PORT,
  backendEnv,
  frontendEnv,
  frontendOrigin,
  isAppUrl,
  isExternalUrl,
  isPermissionAllowed,
} from '../src/config.mjs';

test('the backend gets its data folder, its port, the frontend address and where PDFs are printed', () => {
  const base = { PATH: '/usr/bin', DATA_DIR: '/elsewhere', PORT: '3000' };
  const env = backendEnv(base, {
    dataDir: '/data',
    port: BACKEND_PORT,
    frontendPort: 5123,
    pdfRenderer: { url: 'http://127.0.0.1:6001/render', token: 'synthetic-token' },
  });

  assert.equal(env.PDF_RENDER_URL, 'http://127.0.0.1:6001/render');
  assert.equal(env.PDF_RENDER_TOKEN, 'synthetic-token');

  assert.equal(env.DATA_DIR, '/data');
  assert.equal(env.FRONTEND_BASE_URL, 'http://127.0.0.1:5123');
  assert.equal(env.HOST, '127.0.0.1');
  assert.equal(env.PORT, String(BACKEND_PORT));
  assert.equal(env.PATH, '/usr/bin');
  assert.deepEqual(base, { PATH: '/usr/bin', DATA_DIR: '/elsewhere', PORT: '3000' });
});

test('the frontend listens on loopback only and reaches the desktop backend', () => {
  const env = frontendEnv(
    { HOSTNAME: '0.0.0.0', BACKEND_ORIGIN: 'http://127.0.0.1:8000' },
    { port: 5123, backendPort: BACKEND_PORT }
  );

  assert.equal(env.HOSTNAME, '127.0.0.1');
  assert.equal(env.PORT, '5123');
  assert.equal(env.BACKEND_ORIGIN, BACKEND_ORIGIN);
});

// A terminal the app is started from may hold a developer's settings for the web
// app. None of them may reach the desktop app's servers: DATABASE_URL would move
// its data to another database.
const DEVELOPER_SHELL = {
  PATH: '/usr/bin',
  HOME: '/Users/synthetic',
  LANG: 'en_GB.UTF-8',
  LC_ALL: 'en_GB.UTF-8',
  https_proxy: 'http://proxy.example:3128',
  SystemRoot: 'C:\\Windows',
  DATABASE_URL: 'postgresql://synthetic@db.example/shared',
  DATABASE_SCHEMA: 'shared',
  LLM_API_KEY: 'synthetic-key',
  LLM_PROVIDER: 'anthropic',
  PDF_RENDER_TIMEOUT_SECONDS: '1',
  PYTHONPATH: '/elsewhere',
  NODE_OPTIONS: '--inspect',
  ELECTRON_RUN_AS_NODE: '1',
};
const KEPT_FROM_THE_SHELL = ['HOME', 'LANG', 'LC_ALL', 'PATH', 'SystemRoot', 'https_proxy'];

test('the backend gets nothing from the launching terminal but what a program needs to run', () => {
  const env = backendEnv(DEVELOPER_SHELL, {
    dataDir: '/data',
    port: BACKEND_PORT,
    frontendPort: 5123,
    pdfRenderer: { url: 'http://127.0.0.1:6001/render', token: 'synthetic-token' },
  });

  assert.deepEqual(
    Object.keys(env).sort(),
    [
      ...KEPT_FROM_THE_SHELL,
      'DATA_DIR',
      'FRONTEND_BASE_URL',
      'HOST',
      'PDF_RENDER_TOKEN',
      'PDF_RENDER_URL',
      'PORT',
    ].sort()
  );
});

test('neither does the Next.js server', () => {
  const env = frontendEnv(DEVELOPER_SHELL, { port: 5123, backendPort: BACKEND_PORT });

  assert.deepEqual(
    Object.keys(env).sort(),
    [
      ...KEPT_FROM_THE_SHELL,
      'BACKEND_ORIGIN',
      'HOSTNAME',
      'NEXT_TELEMETRY_DISABLED',
      'NODE_ENV',
      'PORT',
    ].sort()
  );
});

test('only the app origin counts as the app', () => {
  const origin = frontendOrigin(5123);

  assert.equal(isAppUrl('http://127.0.0.1:5123/', origin), true);
  assert.equal(isAppUrl('http://127.0.0.1:5123/api/v1/resumes/1/pdf?x=1', origin), true);
  for (const url of [
    'http://127.0.0.1:5124/',
    'http://localhost:5123/',
    'https://127.0.0.1:5123/',
    'http://127.0.0.1:5123@evil.example/',
    'https://auth.openai.com/authorize',
    'not a url',
    '',
  ]) {
    assert.equal(isAppUrl(url, origin), false, url);
  }
});

test('only web and mail links go to the system', () => {
  for (const url of ['https://example.com/a', 'http://example.com', 'mailto:a@example.com']) {
    assert.equal(isExternalUrl(url), true, url);
  }
  for (const url of ['file:///etc/passwd', 'javascript:alert(1)', 'smb://host/share', 'x', '']) {
    assert.equal(isExternalUrl(url), false, url);
  }
});

test('the app may use the clipboard and nothing else', () => {
  const origin = frontendOrigin(5123);
  const page = 'http://127.0.0.1:5123/tailor';

  assert.equal(isPermissionAllowed('clipboard-read', page, origin), true);
  assert.equal(isPermissionAllowed('clipboard-sanitized-write', page, origin), true);
  for (const permission of ['media', 'geolocation', 'notifications', 'openExternal', '']) {
    assert.equal(isPermissionAllowed(permission, page, origin), false, permission);
  }
  assert.equal(isPermissionAllowed('clipboard-read', 'https://example.com/', origin), false);
  assert.equal(isPermissionAllowed('clipboard-read', '', origin), false);
});
