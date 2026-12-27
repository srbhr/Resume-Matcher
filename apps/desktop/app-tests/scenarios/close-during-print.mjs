/**
 * Close the window while a PDF is being printed in its hidden window.
 */

import { once } from 'node:events';

import { app, BrowserWindow, session } from 'electron';

import { BACKEND, input, report, scenario, until } from './support.mjs';

scenario(async (window) => {
  const findings = {};
  app.on('quit', () =>
    report({ ...findings, windowsAtQuit: BrowserWindow.getAllWindows().length })
  );

  // Hold every request of a print window, so the print does not end by itself.
  let held = 0;
  session.fromPartition('print').webRequest.onBeforeRequest(() => {
    held += 1;
  });
  const exported = fetch(`${BACKEND}/api/v1/resumes/${input.resumeId}/pdf`).then(
    (response) => response.status,
    (error) => error.cause?.code ?? error.name
  );
  void exported.then((outcome) => {
    findings.export = outcome;
  });
  findings.windowsWhilePrinting = await until(() =>
    held > 0 && BrowserWindow.getAllWindows().length === 2 ? 2 : null
  );

  const closing = Date.now();
  app.on('will-quit', () => {
    findings.quitAfterMs ??= Date.now() - closing;
  });
  window.close();
  await once(window, 'closed');
  // A second copy of the app is started just then.
  try {
    app.emit('second-instance');
    findings.secondInstance = 'ignored';
  } catch (error) {
    findings.secondInstance = error.message;
  }
  // Written down here too: a run that never quits still says how far it got.
  report(findings);
});
