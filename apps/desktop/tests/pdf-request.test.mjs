import assert from 'node:assert/strict';
import { test } from 'node:test';

import { isAuthorized, MAX_RENDER_MS, parseRenderRequest } from '../src/pdf-request.mjs';

const APP = 'http://127.0.0.1:5123';
const job = (changes = {}) => ({
  url: `${APP}/print/resumes/abc?template=modern&draft=synthetic`,
  pageSize: 'A4',
  selector: '.resume-print, [data-print-error]',
  marginsMm: { top: 25.4, right: 12.7, bottom: 0, left: 10 },
  timeoutMs: 70_000,
  ...changes,
});

test("only this launch's token is accepted", () => {
  assert.equal(isAuthorized('Bearer synthetic-token', 'synthetic-token'), true);
  for (const header of [
    undefined,
    '',
    'Bearer',
    'Bearer ',
    'Bearer synthetic-toke',
    'Bearer synthetic-token ',
    'bearer synthetic-token',
    'synthetic-token',
    ['Bearer synthetic-token', 'Bearer synthetic-token'],
  ]) {
    assert.equal(isAuthorized(header, 'synthetic-token'), false, String(header));
  }
});

test('a print job keeps its page and gets margins in inches', () => {
  assert.deepEqual(parseRenderRequest(job(), APP), {
    url: `${APP}/print/resumes/abc?template=modern&draft=synthetic`,
    pageSize: 'A4',
    selector: '.resume-print, [data-print-error]',
    margins: { top: 1, right: 0.5, bottom: 0, left: 10 / 25.4 },
    timeoutMs: 70_000,
  });
  const letter = job({
    url: `${APP}/print/cover-letter/abc?pageSize=LETTER`,
    pageSize: 'Letter',
    selector: '.cover-letter-print, [data-print-error]',
  });
  assert.equal(parseRenderRequest(letter, APP).pageSize, 'Letter');
});

test('a job cannot wait longer than one export may take', () => {
  assert.equal(parseRenderRequest(job({ timeoutMs: 10 * 60_000 }), APP).timeoutMs, MAX_RENDER_MS);
  assert.equal(parseRenderRequest(job({ timeoutMs: 1 }), APP).timeoutMs, 1);
});

test('only print pages of the app are printed', () => {
  for (const url of [
    'https://example.com/print/resumes/abc',
    'http://127.0.0.1:5124/print/resumes/abc',
    'http://localhost:5123/print/resumes/abc',
    `${APP}/`,
    `${APP}/dashboard`,
    `${APP}/api/v1/resumes/abc/pdf`,
    `${APP}/printer`,
    `${APP}@example.com/print/resumes/abc`,
    'file:///etc/passwd',
    'javascript:alert(1)',
    '/print/resumes/abc',
    '',
    undefined,
    42,
  ]) {
    assert.throws(
      () => parseRenderRequest(job({ url }), APP),
      /url is not a print page/,
      String(url)
    );
  }
});

test('a selector the backend does not send is refused', () => {
  for (const selector of ['body', '.resume-print', '*, [data-print-error]', '', undefined]) {
    assert.throws(() => parseRenderRequest(job({ selector }), APP), /selector/, String(selector));
  }
});

test('page size, margins and time must be what the printer takes', () => {
  for (const pageSize of ['LETTER', 'a4', 'A3', '', undefined, { width: 1 }]) {
    assert.throws(() => parseRenderRequest(job({ pageSize }), APP), /pageSize/, String(pageSize));
  }
  for (const top of [-1, 100.1, Number.NaN, Infinity, '10', null, undefined]) {
    const marginsMm = { top, right: 10, bottom: 10, left: 10 };
    assert.throws(() => parseRenderRequest(job({ marginsMm }), APP), /marginsMm\.top/, String(top));
  }
  assert.throws(() => parseRenderRequest(job({ marginsMm: undefined }), APP), /marginsMm\.top/);
  assert.throws(() => parseRenderRequest(job({ marginsMm: { top: 10 } }), APP), /marginsMm\.right/);
  for (const timeoutMs of [0, -5, Number.NaN, '1000', undefined]) {
    assert.throws(
      () => parseRenderRequest(job({ timeoutMs }), APP),
      /timeoutMs/,
      String(timeoutMs)
    );
  }
  for (const body of [undefined, null, 'text', 7, []]) {
    assert.throws(() => parseRenderRequest(body, APP), RangeError);
  }
});
