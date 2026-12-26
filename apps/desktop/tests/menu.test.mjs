import assert from 'node:assert/strict';
import { test } from 'node:test';

import { menuTemplate } from '../src/menu.mjs';

function roles(template) {
  return template.flatMap((item) => [item.role, ...roles(item.submenu ?? [])]).filter(Boolean);
}

test('every platform gets the Edit menu, which carries copy and paste', () => {
  for (const isMac of [true, false]) {
    for (const isPackaged of [true, false]) {
      assert.ok(roles(menuTemplate({ isMac, isPackaged })).includes('editMenu'));
    }
  }
});

test('developer tools are in the menu of a checkout, not of a packaged app', () => {
  assert.ok(roles(menuTemplate({ isMac: true, isPackaged: false })).includes('toggleDevTools'));
  assert.ok(!roles(menuTemplate({ isMac: true, isPackaged: true })).includes('toggleDevTools'));
});

test('the application menu exists on macOS only', () => {
  assert.equal(menuTemplate({ isMac: true, isPackaged: true })[0].role, 'appMenu');
  assert.ok(!roles(menuTemplate({ isMac: false, isPackaged: true })).includes('appMenu'));
});
