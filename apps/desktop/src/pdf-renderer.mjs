/**
 * Prints the app's print pages to PDF with Electron's own browser, for the
 * backend. Without this the backend starts a second browser for every export.
 *
 * The backend posts a print job to an address on loopback that only it knows
 * the token for (src/pdf-listener.mjs); each job gets a hidden window that is
 * destroyed when the job ends, however it ends.
 */

import { BrowserWindow, session } from 'electron';

import { isAppUrl } from './config.mjs';
import { RenderFailure, startPdfListener } from './pdf-listener.mjs';
import { PRINT_ERROR_ATTRIBUTE } from './pdf-request.mjs';

// The cover letter sets two lines in the generic `monospace` family. Chrome,
// which prints for the web app, resolves it to Courier on macOS and Electron to
// Menlo. Measured on macOS only; other systems keep Electron's choice (PLAN.md).
const GENERIC_FONTS = process.platform === 'darwin' ? { monospace: 'Courier' } : {};

/**
 * A session of its own for print windows: no cookies or storage of the main
 * window, no permissions, and nothing loaded from outside the app.
 */
function printSession(appOrigin) {
  const printing = session.fromPartition('print');
  printing.setPermissionRequestHandler((_webContents, _permission, callback) => callback(false));
  printing.setPermissionCheckHandler(() => false);
  printing.webRequest.onBeforeRequest((details, callback) => {
    // `data:` and `blob:` addresses hold their content themselves or point into
    // the page's own memory. Loading one sends nothing to any server.
    const inline = details.url.startsWith('data:') || details.url.startsWith('blob:');
    callback({ cancel: !inline && !isAppUrl(details.url, appOrigin) });
  });
  return printing;
}

/** Resolves with the print-error text, or null once the content is there. */
function waitForContent(selector) {
  return `new Promise((resolve) => {
    const selector = ${JSON.stringify(selector)};
    const look = () => {
      const found = document.querySelector(selector);
      if (!found) return false;
      resolve(found.getAttribute(${JSON.stringify(PRINT_ERROR_ATTRIBUTE)}));
      return true;
    };
    if (look()) return;
    const observer = new MutationObserver(() => {
      if (look()) observer.disconnect();
    });
    observer.observe(document, { childList: true, subtree: true, attributes: true });
  })`;
}

async function printPage(window, { url, pageSize, selector, margins }) {
  let status = 0;
  window.webContents.once('did-navigate', (_event, _url, httpResponseCode) => {
    status = httpResponseCode;
  });
  try {
    await window.loadURL(url);
  } catch {
    throw new RenderFailure('navigation_failed');
  }
  // An error page never shows the resume, so waiting for it would only time out.
  if (status < 200 || status > 299) throw new RenderFailure('page_status', { status });
  const printError = await window.webContents.executeJavaScript(waitForContent(selector));
  if (typeof printError === 'string') throw new RenderFailure('print_error');
  await window.webContents.executeJavaScript('document.fonts.ready.then(() => true)');
  return window.webContents.printToPDF({
    pageSize,
    margins,
    printBackground: true,
    preferCSSPageSize: false,
  });
}

/** Print one job. `signal` aborts it when the backend stops waiting. */
async function render(job, printing, signal) {
  const window = new BrowserWindow({
    show: false,
    width: 1280,
    height: 720,
    webPreferences: {
      session: printing,
      defaultFontFamily: GENERIC_FONTS,
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
    },
  });
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  let timer;
  try {
    return await Promise.race([
      printPage(window, job),
      new Promise((_resolve, reject) => {
        timer = setTimeout(() => reject(new RenderFailure('timeout')), job.timeoutMs);
        signal.addEventListener('abort', () => reject(new RenderFailure('abandoned')), {
          once: true,
        });
      }),
    ]);
  } finally {
    clearTimeout(timer);
    window.destroy();
  }
}

/**
 * Listen on loopback for print jobs for pages of `appOrigin`. Returns the
 * address and token the backend needs, and a `stop`.
 */
export function startPdfRenderer(appOrigin) {
  const printing = printSession(appOrigin);
  return startPdfListener({ appOrigin, render: (job, signal) => render(job, printing, signal) });
}
