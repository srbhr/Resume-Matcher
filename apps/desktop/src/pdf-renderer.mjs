/**
 * Prints the app's print pages to PDF with Electron's own browser, for the
 * backend. Without this the backend starts a second browser for every export.
 *
 * The backend posts a print job to an address on loopback that only it knows
 * the token for; each job gets a hidden window that is destroyed when the job
 * ends, however it ends.
 */

import { randomBytes } from 'node:crypto';
import { createServer } from 'node:http';

import { BrowserWindow, session } from 'electron';

import { isAppUrl } from './config.mjs';
import { isAuthorized, parseRenderRequest } from './pdf-request.mjs';

const MAX_BODY_BYTES = 16 * 1024;
const PRINT_ERROR_ATTRIBUTE = 'data-print-error';
// The cover letter sets two lines in the generic `monospace` family. Chrome,
// which prints for the web app, resolves it to Courier on macOS and Electron to
// Menlo. Measured on macOS only; other systems keep Electron's choice (PLAN.md).
const GENERIC_FONTS = process.platform === 'darwin' ? { monospace: 'Courier' } : {};

/** Why a job produced no PDF. `code` is what the backend is told. */
class RenderFailure extends Error {
  constructor(code, details = {}) {
    super(code);
    this.code = code;
    this.details = details;
  }
}

/**
 * A session of its own for print windows: no cookies or storage of the main
 * window, no permissions, and nothing loaded from outside the app.
 */
function printSession(appOrigin) {
  const printing = session.fromPartition('print');
  printing.setPermissionRequestHandler((_webContents, _permission, callback) => callback(false));
  printing.setPermissionCheckHandler(() => false);
  printing.webRequest.onBeforeRequest((details, callback) => {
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

function readJson(request) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    request.on('data', (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) {
        reject(new RangeError('body is too large'));
        request.destroy();
        return;
      }
      chunks.push(chunk);
    });
    request.on('end', () => {
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString('utf8')));
      } catch {
        reject(new RangeError('body is not JSON'));
      }
    });
    request.on('error', reject);
  });
}

function answer(response, status, body) {
  if (response.destroyed) return;
  const pdf = Buffer.isBuffer(body);
  const payload = pdf ? body : Buffer.from(JSON.stringify(body));
  response.writeHead(status, {
    'Content-Type': pdf ? 'application/pdf' : 'application/json',
    'Content-Length': payload.length,
  });
  response.end(payload);
}

async function handle(request, response, { token, appOrigin, printing }) {
  if (request.method !== 'POST' || request.url !== '/render') {
    answer(response, 404, { error: 'not_found' });
    return;
  }
  if (!isAuthorized(request.headers.authorization, token)) {
    answer(response, 401, { error: 'unauthorized' });
    return;
  }
  let job;
  try {
    job = parseRenderRequest(await readJson(request), appOrigin);
  } catch (error) {
    if (!(error instanceof RangeError)) throw error;
    answer(response, 400, { error: 'bad_request', detail: error.message });
    return;
  }
  const abandoned = new AbortController();
  response.once('close', () => abandoned.abort());
  try {
    answer(response, 200, await render(job, printing, abandoned.signal));
  } catch (error) {
    // The page address can carry a draft token, so only the code is logged.
    const code = error instanceof RenderFailure ? error.code : 'render_failed';
    if (code === 'render_failed') console.error('PDF render failed:', error?.name ?? 'Error');
    answer(response, code === 'timeout' ? 504 : 502, { error: code, ...error?.details });
  }
}

/**
 * Listen on loopback for print jobs for pages of `appOrigin`. Returns the
 * address and token the backend needs, and a `stop`.
 */
export function startPdfRenderer(appOrigin) {
  const context = {
    token: randomBytes(32).toString('hex'),
    appOrigin,
    printing: printSession(appOrigin),
  };
  const server = createServer((request, response) => {
    handle(request, response, context).catch(() =>
      answer(response, 500, { error: 'render_failed' })
    );
  });
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      resolve({
        url: `http://127.0.0.1:${server.address().port}/render`,
        token: context.token,
        stop: () =>
          new Promise((resolveStopped) => {
            server.close(() => resolveStopped());
            server.closeAllConnections();
          }),
      });
    });
  });
}
