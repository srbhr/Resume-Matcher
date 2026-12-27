/**
 * The HTTP side of printing: takes a print job from the backend, checks it,
 * and answers with the PDF or with the reason there is none. The printing
 * itself is passed in, so nothing here touches Electron.
 */

import { randomBytes } from 'node:crypto';
import { createServer } from 'node:http';

import { isAuthorized, parseRenderRequest } from './pdf-request.mjs';

export const MAX_BODY_BYTES = 16 * 1024;

/** Why a job produced no PDF. `code` is what the backend is told. */
export class RenderFailure extends Error {
  constructor(code, details = {}) {
    super(code);
    this.code = code;
    this.details = details;
  }
}

function readJson(request) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    request.on('data', (chunk) => {
      size += chunk.length;
      // Past the limit nothing more is kept, but the rest is still read: an
      // answer sent while the client is writing can be lost with the connection.
      if (size <= MAX_BODY_BYTES) chunks.push(chunk);
    });
    request.on('end', () => {
      if (size > MAX_BODY_BYTES) {
        reject(new RangeError('body is too large'));
        return;
      }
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

/**
 * Answer one request. In this order: the address, the token, the body, the
 * job. A request without the token is refused before its body is read.
 */
export async function handlePrintRequest(request, response, { token, appOrigin, render }) {
  if (request.method !== 'POST' || request.url !== '/render') {
    answer(response, 404, { error: 'not_found' });
    return;
  }
  if (!isAuthorized(request.headers.authorization, token)) {
    answer(response, 401, { error: 'unauthorized' });
    return;
  }
  // Before the body is read, so a backend that hangs up at any point is noticed.
  const abandoned = new AbortController();
  response.once('close', () => abandoned.abort());
  let job;
  try {
    job = parseRenderRequest(await readJson(request), appOrigin);
  } catch (error) {
    if (!(error instanceof RangeError)) throw error;
    answer(response, 400, { error: 'bad_request', detail: error.message });
    return;
  }
  // Nobody is waiting for this PDF any more.
  if (abandoned.signal.aborted) return;
  try {
    answer(response, 200, await render(job, abandoned.signal));
  } catch (error) {
    // The page address can carry a draft token, so only the code is logged.
    const code = error instanceof RenderFailure ? error.code : 'render_failed';
    if (code === 'render_failed') console.error('PDF render failed:', error?.name ?? 'Error');
    answer(response, code === 'timeout' ? 504 : 502, { error: code, ...error?.details });
  }
}

/**
 * Listen on loopback for print jobs for pages of `appOrigin`. Returns the
 * address and token the backend needs, and a `stop` that also abandons the
 * jobs under way.
 *
 * `render(job, signal)` prints one job (as `parseRenderRequest` returns it) and
 * resolves with the PDF. It rejects with a `RenderFailure` when there is none,
 * and `signal` aborts when the backend has stopped waiting.
 */
export function startPdfListener({ appOrigin, render }) {
  const context = { token: randomBytes(32).toString('hex'), appOrigin, render };
  const server = createServer((request, response) => {
    handlePrintRequest(request, response, context).catch(() =>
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
