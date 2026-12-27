/**
 * The print listener over real HTTP, with a stand-in for the printing.
 */

import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { Readable } from 'node:stream';
import { after, test } from 'node:test';

import {
  handlePrintRequest,
  MAX_BODY_BYTES,
  RenderFailure,
  startPdfListener,
} from '../src/pdf-listener.mjs';

const APP = 'http://127.0.0.1:5123';
const PDF = Buffer.from('%PDF-1.7 synthetic');
const JOB = {
  url: `${APP}/print/resumes/abc?draft=synthetic`,
  pageSize: 'A4',
  selector: '.resume-print, [data-print-error]',
  marginsMm: { top: 25.4, right: 0, bottom: 0, left: 0 },
  timeoutMs: 70_000,
};

// What the stand-in was asked to print, and what it does: tests replace `print`.
const printed = [];
let print = async () => PDF;
const listener = await startPdfListener({
  appOrigin: APP,
  render: (job, signal) => {
    printed.push(job);
    return print(job, signal);
  },
});
after(() => listener.stop());

function post(body, { token = listener.token, url = listener.url, method = 'POST' } = {}) {
  return fetch(url, {
    method,
    headers: token === null ? {} : { Authorization: `Bearer ${token}` },
    body: method === 'POST' ? (typeof body === 'string' ? body : JSON.stringify(body)) : undefined,
  });
}

/** A job padded to exactly `bytes` with a field the listener ignores. */
function jobOfSize(bytes) {
  const empty = JSON.stringify({ ...JOB, padding: '' }).length;
  return JSON.stringify({ ...JOB, padding: 'x'.repeat(bytes - empty) });
}

test('a job from the backend is printed and the PDF sent back', async () => {
  printed.length = 0;

  const response = await post(JOB);

  assert.equal(response.status, 200);
  assert.equal(response.headers.get('content-type'), 'application/pdf');
  assert.deepEqual(Buffer.from(await response.arrayBuffer()), PDF);
  assert.deepEqual(printed, [
    {
      url: JOB.url,
      pageSize: 'A4',
      selector: JOB.selector,
      margins: { top: 1, right: 0, bottom: 0, left: 0 },
      timeoutMs: 70_000,
    },
  ]);
});

test('every answer states its length', async () => {
  // The backend reads an answer only when its length is stated and within its
  // limit (_DESKTOP_ANSWER_MAX_BYTES in apps/backend/app/pdf.py).
  const printedPdf = await post(JOB);
  const refusal = await post(JOB, { token: 'not-the-token' });

  assert.equal(printedPdf.headers.get('content-length'), String(PDF.length));
  assert.equal(refusal.status, 401);
  assert.equal(
    refusal.headers.get('content-length'),
    String((await refusal.arrayBuffer()).byteLength)
  );
});

test('only POST /render is an address', async () => {
  printed.length = 0;

  for (const request of [
    post(JOB, { method: 'GET' }),
    post(JOB, { url: listener.url.replace('/render', '/') }),
    post(JOB, { url: `${listener.url}/x` }),
    post(JOB, { url: `${listener.url}?x=1` }),
  ]) {
    const response = await request;
    assert.equal(response.status, 404);
    assert.deepEqual(await response.json(), { error: 'not_found' });
  }
  assert.deepEqual(printed, []);
});

test('a request without the token is refused, whatever its body', async () => {
  printed.length = 0;

  for (const request of [
    post(JOB, { token: null }),
    post(JOB, { token: 'not-the-token' }),
    // Refused for the token, not for the body: the body is not read at all.
    post('not json', { token: null }),
    post(jobOfSize(MAX_BODY_BYTES + 1), { token: null }),
  ]) {
    const response = await request;
    assert.equal(response.status, 401);
    assert.deepEqual(await response.json(), { error: 'unauthorized' });
  }
  assert.deepEqual(printed, []);
});

test('a body that is not a print job is refused with the reason', async () => {
  printed.length = 0;

  for (const [body, detail] of [
    ['not json', 'body is not JSON'],
    ['', 'body is not JSON'],
    ['null', 'url is not a print page of this app'],
    [{ ...JOB, url: 'https://example.com/print/x' }, 'url is not a print page of this app'],
    [{ ...JOB, selector: 'body' }, 'selector is not one the app prints'],
  ]) {
    const response = await post(body);
    assert.equal(response.status, 400, String(body));
    assert.deepEqual(await response.json(), { error: 'bad_request', detail });
  }
  assert.deepEqual(printed, []);
});

test('a body is read up to 16 KiB and refused beyond', async () => {
  printed.length = 0;

  const atTheLimit = await post(jobOfSize(MAX_BODY_BYTES));
  const beyond = await post(jobOfSize(MAX_BODY_BYTES + 1));

  assert.equal(MAX_BODY_BYTES, 16 * 1024);
  assert.equal(atTheLimit.status, 200);
  assert.equal(beyond.status, 400);
  assert.deepEqual(await beyond.json(), { error: 'bad_request', detail: 'body is too large' });
  assert.equal(printed.length, 1);
});

test('why there is no PDF reaches the backend as a code', async (t) => {
  t.mock.method(console, 'error', () => {});
  for (const [failure, status, body] of [
    [new RenderFailure('timeout'), 504, { error: 'timeout' }],
    [new RenderFailure('page_status', { status: 404 }), 502, { error: 'page_status', status: 404 }],
    [new RenderFailure('print_error'), 502, { error: 'print_error' }],
    // Anything unexpected: no message, which could carry the page address.
    [new TypeError(`cannot print ${JOB.url}`), 502, { error: 'render_failed' }],
  ]) {
    print = async () => {
      throw failure;
    };
    const response = await post(JOB);
    assert.equal(response.status, status);
    assert.deepEqual(await response.json(), body);
  }
  print = async () => PDF;
});

test('a backend that stops waiting ends the print', async () => {
  const started = Promise.withResolvers();
  const ended = Promise.withResolvers();
  print = (_job, signal) => {
    started.resolve();
    signal.addEventListener('abort', () => ended.resolve('aborted'));
    return new Promise(() => {});
  };
  const waiting = new AbortController();
  const hungUp = fetch(listener.url, {
    method: 'POST',
    headers: { Authorization: `Bearer ${listener.token}` },
    body: JSON.stringify(JOB),
    signal: waiting.signal,
  }).catch((error) => error.name);
  await started.promise;

  waiting.abort();

  assert.equal(await hungUp, 'AbortError');
  assert.equal(await ended.promise, 'aborted');
  print = async () => PDF;
});

test('a backend that hung up while its job was being read gets nothing printed', async () => {
  // Not over HTTP: there the end of the body and the hang-up cannot be put in
  // this order on purpose.
  const sendBody = Promise.withResolvers();
  const request = Object.assign(
    Readable.from(
      (async function* body() {
        await sendBody.promise;
        yield Buffer.from(JSON.stringify(JOB));
      })()
    ),
    { method: 'POST', url: '/render', headers: { authorization: 'Bearer synthetic-token' } }
  );
  const response = Object.assign(new EventEmitter(), { destroyed: false });
  let prints = 0;
  const handled = handlePrintRequest(request, response, {
    token: 'synthetic-token',
    appOrigin: APP,
    render: async () => {
      prints += 1;
      return PDF;
    },
  });

  response.destroyed = true;
  response.emit('close');
  sendBody.resolve();
  await handled;

  assert.equal(prints, 0);
});
