/**
 * Checks a print request from the backend before the app acts on it.
 * Nothing here touches the file system, the network or Electron.
 */

import { timingSafeEqual } from 'node:crypto';

import { isAppUrl } from './config.mjs';

// The next three are the backend's values, written out again because the shell
// cannot read Python: PDF_RENDER_TIMEOUT_MAX_SECONDS, PRINT_ERROR_ATTRIBUTE and
// PRINT_SELECTORS in apps/backend/app/pdf.py. tests/backend-contract.test.mjs
// fails when the two sides differ.

/**
 * The longest deadline the backend can be set to for one export (the default
 * is 75 s). A request cannot ask for longer.
 */
export const MAX_RENDER_MS = 600_000;

/** Set by a print page that could not load its data, with the reason as its value. */
export const PRINT_ERROR_ATTRIBUTE = 'data-print-error';

// The selector is run in the print page, so only the ones the backend sends
// are accepted.
export const SELECTORS = new Set([
  `.resume-print, [${PRINT_ERROR_ATTRIBUTE}]`,
  `.cover-letter-print, [${PRINT_ERROR_ATTRIBUTE}]`,
]);
const PAGE_SIZES = new Set(['A4', 'Letter']);
const SIDES = ['top', 'right', 'bottom', 'left'];
const MAX_MARGIN_MM = 100;
const MM_PER_INCH = 25.4;

/** True when `header` carries this launch's token. */
export function isAuthorized(header, token) {
  const given = Buffer.from(String(header ?? ''));
  const expected = Buffer.from(`Bearer ${token}`);
  return given.length === expected.length && timingSafeEqual(given, expected);
}

/**
 * The print job a request body asks for, with margins in inches as Electron
 * takes them. Throws a RangeError that names the field that is wrong.
 */
export function parseRenderRequest(body, appOrigin) {
  const { url, pageSize, selector, marginsMm, timeoutMs } = body ?? {};
  if (
    typeof url !== 'string' ||
    !isAppUrl(url, appOrigin) ||
    !new URL(url).pathname.startsWith('/print/')
  ) {
    throw new RangeError('url is not a print page of this app');
  }
  if (!PAGE_SIZES.has(pageSize)) throw new RangeError('pageSize is not A4 or Letter');
  if (!SELECTORS.has(selector)) throw new RangeError('selector is not one the app prints');
  const margins = {};
  for (const side of SIDES) {
    const mm = marginsMm?.[side];
    if (typeof mm !== 'number' || !(mm >= 0 && mm <= MAX_MARGIN_MM)) {
      throw new RangeError(`marginsMm.${side} is not between 0 and ${MAX_MARGIN_MM}`);
    }
    margins[side] = mm / MM_PER_INCH;
  }
  if (typeof timeoutMs !== 'number' || !(timeoutMs > 0)) {
    throw new RangeError('timeoutMs is not a positive number');
  }
  return { url, pageSize, selector, margins, timeoutMs: Math.min(timeoutMs, MAX_RENDER_MS) };
}
