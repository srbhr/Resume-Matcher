/**
 * What every scenario needs: start the app as it starts itself, answer its
 * dialogs without a person, act in its window and write down what happened.
 *
 * A scenario is the file Electron is started with. It runs in the app's main
 * process, next to src/main.mjs, in a profile and a log folder of its own.
 */

import { once } from 'node:events';
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

import { app, dialog } from 'electron';

import { BACKEND_ORIGIN } from '../../src/config.mjs';

const DIR = process.env.RM_APP_TEST_DIR;
export const input = JSON.parse(process.env.RM_APP_TEST_INPUT ?? '{}');
export const BACKEND = BACKEND_ORIGIN;

// Started with a script, Electron calls itself "Electron" and would log to the
// user's own ~/Library/Logs/Electron.
app.setAppLogsPath(join(DIR, 'logs'));

export const LEAVE = 0;
export const STAY = 1;
/** The "Leave without saving?" question: how often it was asked, and the answer it gets. */
export const question = { asked: 0, answer: STAY };
dialog.showMessageBoxSync = () => {
  question.asked += 1;
  return question.answer;
};
// An error box would wait for a click that never comes.
dialog.showErrorBox = (title, message) => report({ errorBox: `${title}: ${message}` });

/** Write the scenario's findings where the test reads them. The last call counts. */
export function report(findings) {
  writeFileSync(join(DIR, 'result.json'), JSON.stringify(findings));
}

const windowCreated = new Promise((resolve) => {
  app.once('browser-window-created', (_event, window) => resolve(window));
});
// The app itself, loaded after the lines above so that it finds them in place.
await import('../../src/main.mjs');

/**
 * Run a scenario with the app's window, once its first page has loaded.
 *
 * Nothing waits for the scenario at the top level of its file: Electron holds
 * back the app's `ready` until the file it was started with has loaded, so a
 * file that waited there for the window would wait forever.
 */
export function scenario(run) {
  const started = async () => {
    const window = await windowCreated;
    await once(window.webContents, 'did-finish-load');
    await run(window);
  };
  started().catch((error) => {
    report({ scenarioFailed: String(error?.stack ?? error) });
    app.exit(1);
  });
}

/** Run `code` in the page, as if the user had acted: a page nobody touched may not refuse to close. */
export function inPage(window, code) {
  return window.webContents.executeJavaScript(code, true);
}

/** The value `probe` returns once it is not false or null, or null after `timeoutMs`. */
export async function until(probe, timeoutMs = 15_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const value = await probe();
    if (value !== false && value !== null && value !== undefined) return value;
    await sleep(100);
  }
  return null;
}

/** The HTTP status `url` answers with, or the reason it does not answer. */
export async function statusOf(url) {
  try {
    return (await fetch(url, { signal: AbortSignal.timeout(3000) })).status;
  } catch (error) {
    return error.cause?.code ?? error.name;
  }
}
