/**
 * Export a resume as a PDF: the backend's route, the print listener and a
 * print window, with nothing stood in for.
 */

import { app, BrowserWindow } from 'electron';

import { BACKEND, input, report, scenario } from './support.mjs';

scenario(async () => {
  const response = await fetch(`${BACKEND}/api/v1/resumes/${input.resumeId}/pdf`);
  const body = Buffer.from(await response.arrayBuffer());
  report({
    status: response.status,
    type: response.headers.get('content-type'),
    startsWith: body.subarray(0, 5).toString('latin1'),
    overAKilobyte: body.length > 1024,
    // The print window is gone once the PDF is there.
    windowsAfterwards: BrowserWindow.getAllWindows().length,
  });
  app.quit();
});
