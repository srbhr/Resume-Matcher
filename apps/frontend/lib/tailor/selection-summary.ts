import type { BulletSelectionSummary } from '@/lib/api/resume';

/** One line: how many bullets were kept, and whether the result fits the page limit. */
export function formatSelectionSummary(
  summary: BulletSelectionSummary,
  t: (key: string, params?: Record<string, string | number>) => string,
  selectionChanged = false
): string {
  const kept =
    summary.max_per_entry == null
      ? t('tailor.selectionSummaryAll', {
          kept: summary.bullets_after,
          total: summary.bullets_before,
        })
      : t('tailor.selectionSummary', {
          kept: summary.bullets_after,
          total: summary.bullets_before,
          max: summary.max_per_entry,
        });
  if (summary.page_fit === 'skipped') return kept;
  const fitBeforeRewrite = summary.page_fit === 'fits' || summary.page_fit === 'trimmed';
  // Without the final re-render, the page fit of the rewritten result is unverified.
  if (selectionChanged || (fitBeforeRewrite && summary.final_check === 'skipped')) {
    return `${kept} · ${t('tailor.pageFit.notRechecked')}`;
  }
  // A draft that fit before rewriting can still spill over; the final check reports it.
  const maxPages = summary.max_pages ?? 1;
  const finalOver =
    fitBeforeRewrite && summary.final_pages != null && summary.final_pages > maxPages;
  const fit = finalOver
    ? t('tailor.pageFit.finalOver')
    : summary.page_fit === 'trimmed'
      ? t('tailor.pageFit.trimmed', { count: summary.trimmed_for_fit })
      : t(`tailor.pageFit.${summary.page_fit}`);
  return `${kept} · ${fit}`;
}
