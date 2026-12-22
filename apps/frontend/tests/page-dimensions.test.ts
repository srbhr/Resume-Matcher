import { describe, expect, it } from 'vitest';
import { getContentAreaPx } from '@/lib/constants/page-dimensions';
import type { PageSize } from '@/lib/types/template-settings';

/**
 * What one page of the PDF holds, in CSS px, found by printing taller and wider
 * boxes with Playwright's Chromium until they spilled over.
 */
const MEASURED: [PageSize, marginMm: number, width: number, height: number][] = [
  ['A4', 5, 758, 1087],
  ['A4', 8, 737, 1066],
  ['A4', 10, 721, 1050],
  ['A4', 15, 683, 1012],
  ['A4', 20, 646, 975],
  ['A4', 25, 609, 938],
  ['LETTER', 5, 779, 1019],
  ['LETTER', 8, 758, 998],
  ['LETTER', 10, 742, 982],
  ['LETTER', 15, 704, 944],
  ['LETTER', 20, 667, 907],
  ['LETTER', 25, 630, 870],
];

describe('getContentAreaPx', () => {
  it.each(MEASURED)('holds what a %s PDF page with %i mm margins holds', (size, mm, w, h) => {
    const area = getContentAreaPx(size, { top: mm, bottom: mm, left: mm, right: mm });
    expect(area.height).toBe(h);
    // Chromium's own rounding of the width varies by a pixel.
    expect(w - area.width).toBeGreaterThanOrEqual(0);
    expect(w - area.width).toBeLessThanOrEqual(1);
  });

  it('counts each side of the page by itself', () => {
    const even = getContentAreaPx('A4', { top: 10, bottom: 10, left: 10, right: 10 });
    const uneven = getContentAreaPx('A4', { top: 25, bottom: 10, left: 10, right: 10 });
    expect(uneven.width).toBe(even.width);
    expect(uneven.height).toBeLessThan(even.height);
  });
});
