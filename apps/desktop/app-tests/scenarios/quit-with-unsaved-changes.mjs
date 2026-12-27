/**
 * Quit while the Builder holds an edit it has not saved: stay, let the edit be
 * saved, quit again.
 */

import { setTimeout as sleep } from 'node:timers/promises';

import { app } from 'electron';

import {
  BACKEND,
  inPage,
  input,
  LEAVE,
  question,
  report,
  scenario,
  statusOf,
  STAY,
  until,
} from './support.mjs';

const EDITED_NAME = 'Jane Edited';

async function savedName() {
  const response = await fetch(`${BACKEND}/api/v1/resumes?resume_id=${input.resumeId}`);
  return (await response.json()).data?.processed_resume?.personalInfo?.name;
}

scenario(async (window) => {
  const origin = new URL(window.webContents.getURL()).origin;
  const findings = {};
  app.on('quit', () => report({ ...findings, askedInAll: question.asked }));

  await window.loadURL(`${origin}/builder?id=${input.resumeId}`);
  findings.nameBefore = await until(() =>
    inPage(window, `document.querySelector('#name')?.value || null`)
  );
  // Type into the name field the way React notices.
  await inPage(
    window,
    `(() => {
      const field = document.querySelector('#name');
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(
        field,
        ${JSON.stringify(EDITED_NAME)}
      );
      field.dispatchEvent(new Event('input', { bubbles: true }));
    })()`
  );

  // Quit at once, before the Builder saves by itself, and choose to stay.
  question.answer = STAY;
  app.quit();
  await sleep(1500);
  findings.afterStaying = {
    asked: question.asked,
    windowOpen: !window.isDestroyed(),
    backend: await statusOf(`${BACKEND}/api/v1/health`),
    interface: await statusOf(origin),
  };
  // Written down as it goes: a run that never quits still says how far it got.
  report(findings);

  // The servers still run, so the edit gets saved.
  findings.savedName = await until(async () =>
    (await savedName()) === EDITED_NAME ? EDITED_NAME : null
  );
  report(findings);
  await sleep(1000);

  // Nothing is unsaved now. Should the question come again all the same, leave:
  // the test then sees it was asked twice.
  question.answer = LEAVE;
  app.quit();
});
