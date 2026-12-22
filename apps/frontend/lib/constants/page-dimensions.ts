import { type PageSize, type MarginSettings } from '@/lib/types/template-settings';

/**
 * Page dimensions in millimeters for supported page sizes
 */
export const PAGE_DIMENSIONS = {
  A4: { width: 210, height: 297 },
  LETTER: { width: 215.9, height: 279.4 },
} as const;

/**
 * Convert millimeters to pixels at 96 DPI (standard screen resolution)
 */
export function mmToPx(mm: number): number {
  return (mm / 25.4) * 96;
}

/** Chromium prints on whole points: its A4 is a touch larger than 210 x 297 mm. */
const PDF_PAGE_PT: Record<PageSize, { width: number; height: number }> = {
  A4: { width: 596, height: 843 },
  LETTER: { width: 612, height: 792 },
};

/** CSS px left between two margins on a PDF page; margins are cut to whole points. */
function pdfContentPx(pagePt: number, startMm: number, endMm: number): number {
  const wholePt = (mm: number) => Math.floor((mm / 25.4) * 72);
  return Math.ceil(((pagePt - wholePt(startMm) - wholePt(endMm)) * 96) / 72);
}

/**
 * What one PDF page holds inside its margins, in px. The preview wraps and breaks
 * by this, not by the paper size, so it shows the pages the PDF will have.
 */
export function getContentAreaPx(
  pageSize: PageSize,
  margins: MarginSettings
): { width: number; height: number } {
  const page = PDF_PAGE_PT[pageSize];
  return {
    width: pdfContentPx(page.width, margins.left, margins.right),
    height: pdfContentPx(page.height, margins.top, margins.bottom),
  };
}
