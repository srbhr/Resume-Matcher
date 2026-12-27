/**
 * A link that leaves the app, on a machine where no program takes it.
 */

import { setTimeout as sleep } from 'node:timers/promises';

import { app, shell } from 'electron';

import { inPage, report, scenario } from './support.mjs';

const unhandled = [];
process.on('unhandledRejection', (reason) => unhandled.push(String(reason?.message ?? reason)));
const asked = [];
shell.openExternal = (url) => {
  asked.push(url);
  return Promise.reject(new Error('no program for this link'));
};

scenario(async (window) => {
  await inPage(window, `window.open('https://example.com/outside')`);
  await sleep(300);
  report({ asked, unhandled });
  app.quit();
});
