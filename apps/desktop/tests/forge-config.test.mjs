import assert from 'node:assert/strict';
import { test } from 'node:test';

import config, { outsideTheArchive } from '../forge.config.mjs';

test('the archive holds the shell code and nothing else', () => {
  for (const path of ['', '/package.json', '/src', '/src/main.mjs', '/src/servers.mjs']) {
    assert.equal(outsideTheArchive(path), false, path);
  }
  for (const path of [
    '/build',
    '/build/frontend/server.js',
    '/node_modules',
    '/out',
    '/tests/config.test.mjs',
    '/PLAN.md',
    '/forge.config.mjs',
    '/.gitignore',
    '/src/backend_launcher.py',
    '/srcx/main.mjs',
  ]) {
    assert.equal(outsideTheArchive(path), true, path);
  }
});

test('nothing from the backend folder is packaged', () => {
  for (const resource of config.packagerConfig.extraResource) {
    assert.ok(!resource.includes('..'), resource);
    assert.ok(!resource.includes('backend/'), resource);
  }
});
