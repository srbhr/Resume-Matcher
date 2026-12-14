'use client';

import { Led } from '@/components/ui/led';
import type { SectionMeta } from '@/components/dashboard/resume-component';
import { useTranslations } from '@/lib/i18n';

/**
 * The editor's section rail: one numbered cell per section, in page order, with a
 * lamp lit while the section is on the page. A click jumps the editor to it. It sticks
 * to the top of the editor pane, so it is in reach wherever the form is scrolled.
 */
export function SectionRail({
  sections,
  onJump,
}: {
  sections: SectionMeta[];
  onJump: (sectionId: string) => void;
}) {
  const { t } = useTranslations();
  return (
    <nav
      aria-label={t('builder.sectionRail')}
      // Sticks at the pane's edge, over its padding, so nothing scrolls past above it.
      className="sticky -top-3 z-20 border border-ink bg-white md:-top-4"
    >
      <ol className="flex overflow-x-auto">
        {sections.map((section, index) => (
          <li
            key={section.id}
            className="min-w-28 flex-1 basis-0 border-s border-hairline first:border-s-0"
          >
            <button
              type="button"
              onClick={() => onJump(section.id)}
              className="flex h-16 w-full flex-col justify-between px-3 py-2 text-start transition-colors hover:bg-paper focus-visible:-outline-offset-2 focus-visible:outline-2 focus-visible:outline-primary"
            >
              <span className="flex items-center justify-between">
                <span aria-hidden="true" className="font-mono text-xs text-steel">
                  {String(index + 1).padStart(2, '0')}
                </span>
                <Led on={section.isVisible} />
              </span>
              {/* The name is resume text: cut at the end of its own text, in a box that fits
                  it and sits at the cell's start. */}
              <span
                dir="auto"
                className="w-fit max-w-full self-start truncate font-mono text-sm font-medium text-ink"
              >
                {section.displayName}
                {!section.isVisible && (
                  <span className="sr-only">, {t('builder.sectionHeader.hiddenFromPdfTag')}</span>
                )}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </nav>
  );
}
