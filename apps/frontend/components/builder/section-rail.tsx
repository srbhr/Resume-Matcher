'use client';

import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { CaretDown } from '@/components/ui/icons/caret-down';
import { CaretUp } from '@/components/ui/icons/caret-up';
import { Hint } from '@/components/ui/hint';
import { Led } from '@/components/ui/led';
import type { SectionMeta } from '@/components/dashboard/resume-component';
import { useTranslations } from '@/lib/i18n';
import { cn } from '@/lib/utils';
import { safeStorage } from '@/lib/utils/resume-draft-storage';

const FOLDED_KEY = 'builder_section_rail_folded';
/** How far under the rail a section's top may be and still count as the one being read. */
const READING_LINE = 48;
/** A click's own scroll takes this long; it must not hand the light to a neighbour. */
const JUMP_MS = 700;

/** The saved choice never changes behind the page's back, so there is nothing to listen for. */
const neverChanges = () => () => {};
const savedFolded = () => safeStorage.get(FOLDED_KEY) === 'true';

const FOLD_KEY =
  'flex h-8 items-center text-ink transition-colors hover:bg-paper focus-visible:-outline-offset-2 focus-visible:outline-2 focus-visible:outline-primary';

/**
 * The editor's section rail: one cell per section, in page order. Its lamp is
 * dark green while the section is on the page, bright on the section on screen, and out
 * for a hidden one. A click jumps the editor to it. It sticks to the top of the editor
 * pane; folded away, it is one line that scrolls off with the form.
 */
export function SectionRail({
  sections,
  onJump,
}: {
  sections: SectionMeta[];
  onJump: (sectionId: string) => void;
}) {
  const { t } = useTranslations();
  // Read as a store, so a page drawn on the server (unfolded) and a saved fold agree.
  const saved = useSyncExternalStore(neverChanges, savedFolded, () => false);
  const [chosen, setChosen] = useState<boolean | null>(null);
  const folded = chosen ?? saved;
  const [scrolledTo, setCurrent] = useState<string | undefined>();
  // The section being read may have been removed since.
  const current = sections.some((section) => section.id === scrolledTo)
    ? scrolledTo
    : sections[0]?.id;
  const railRef = useRef<HTMLElement>(null);
  const lastPane = useRef<Element | null>(null);
  const listRef = useRef<HTMLOListElement>(null);
  const jumpedAt = useRef(-JUMP_MS);

  useEffect(() => {
    const rail = railRef.current;
    const form = rail?.parentElement;
    if (!rail || !form) return;
    const read = (pane: Element) => {
      const box = rail.getBoundingClientRect();
      // Behind the Design tab the form has no layout, and every section would read as passed.
      if (box.bottom === box.top) return;
      const parts = [...form.querySelectorAll<HTMLElement>('[data-section-id]')];
      const line = box.bottom + READING_LINE;
      // At the end of the form the last section can't scroll up to the line.
      const atEnd =
        pane.scrollTop > 0 && pane.scrollTop + pane.clientHeight >= pane.scrollHeight - 2;
      const reading = atEnd
        ? parts.at(-1)
        : (parts.findLast((part) => part.getBoundingClientRect().top <= line) ?? parts[0]);
      setCurrent(reading?.dataset.sectionId);
    };
    const follow = (event: Event) => {
      const pane = event.target === document ? document.scrollingElement : event.target;
      if (!(pane instanceof Element) || !pane.contains(form)) return;
      lastPane.current = pane;
      if (folded || performance.now() - jumpedAt.current < JUMP_MS) return;
      read(pane);
    };
    // Unfolded after the editor scrolled while it was folded: light where the editor is now.
    if (!folded && lastPane.current) read(lastPane.current);
    // Scrolling doesn't bubble; caught on the way down, whichever pane moves is seen.
    document.addEventListener('scroll', follow, { capture: true, passive: true });
    return () => document.removeEventListener('scroll', follow, { capture: true });
  }, [folded]);

  // On a narrow pane the rail scrolls sideways: keep the lit cell in sight.
  useEffect(() => {
    const list = listRef.current;
    const cell = list?.querySelector('[aria-current]')?.getBoundingClientRect();
    if (!list || !cell) return;
    const box = list.getBoundingClientRect();
    if (cell.left < box.left) list.scrollLeft += cell.left - box.left;
    else if (cell.right > box.right) list.scrollLeft += cell.right - box.right;
  }, [current, folded]);

  const toggle = () => {
    safeStorage.set(FOLDED_KEY, String(!folded));
    setChosen(!folded);
  };

  if (folded) {
    return (
      <nav
        ref={railRef}
        aria-label={t('builder.sectionRail')}
        className="border border-ink bg-white"
      >
        <button
          type="button"
          aria-expanded="false"
          onClick={toggle}
          className={cn(FOLD_KEY, 'w-full justify-between px-3 font-mono text-sm')}
        >
          {t('builder.sectionRail')}
          <CaretDown aria-hidden="true" className="size-4" />
        </button>
      </nav>
    );
  }

  return (
    <nav
      ref={railRef}
      aria-label={t('builder.sectionRail')}
      // The pane's own padding would leave a gap above it, with the form showing through.
      className="sticky -top-3 z-20 flex border border-ink bg-white md:-top-4"
    >
      <ol ref={listRef} className="flex min-w-0 flex-1 overflow-x-auto">
        {sections.map((section) => {
          const reading = section.id === current;
          return (
            <li
              key={section.id}
              className="max-w-48 shrink-0 grow border-s border-hairline first:border-s-0"
            >
              <button
                type="button"
                aria-current={reading || undefined}
                onClick={() => {
                  jumpedAt.current = performance.now();
                  setCurrent(section.id);
                  onJump(section.id);
                }}
                className="flex h-8 w-full items-center gap-2 px-2 text-start transition-colors hover:bg-paper focus-visible:-outline-offset-2 focus-visible:outline-2 focus-visible:outline-primary"
              >
                <Led on={section.isVisible} className={reading ? undefined : 'led-idle'} />
                {/* The name is resume text: cut at the end of its own text, in a box that fits
                    it and sits at the cell's start. */}
                <span
                  dir="auto"
                  className={cn(
                    'w-fit min-w-0 truncate font-mono text-xs text-ink',
                    reading ? 'font-bold' : 'font-medium'
                  )}
                >
                  {section.displayName}
                  {!section.isVisible && (
                    <span className="sr-only">, {t('builder.sectionHeader.hiddenFromPdfTag')}</span>
                  )}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
      <Hint label={t('builder.sectionRail')}>
        <button
          type="button"
          aria-expanded="true"
          aria-label={t('builder.sectionRail')}
          onClick={toggle}
          className={cn(FOLD_KEY, 'w-8 shrink-0 justify-center border-s border-ink')}
        >
          <CaretUp aria-hidden="true" className="size-4" />
        </button>
      </Hint>
    </nav>
  );
}
