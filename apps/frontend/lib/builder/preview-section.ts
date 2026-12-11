import type { ResumeData } from '@/components/dashboard/resume-component';
import { getSortedSections } from '@/lib/utils/section-helpers';

const SECTION = '[data-resume-section]';
const TITLE = '[data-resume-section-title]';

// The two-column templates split Skills & Awards into parts under these fixed
// headings (paginated-preview.tsx passes them in), and show the contact links
// under Links.
const PART_HEADINGS: Record<string, string> = {
  'resume.sections.certifications': 'additional',
  'resume.sections.skillsOnly': 'additional',
  'resume.sections.languages': 'additional',
  'resume.sections.awards': 'additional',
  'resume.sections.links': 'personalInfo',
};

type Translate = (key: string) => string;

const normalise = (text: string) => text.replace(/\s+/g, ' ').trim().toLocaleLowerCase();

/** The section a preview heading names; null when it names none, or several. */
export function sectionIdForTitle(title: string, data: ResumeData, t: Translate): string | null {
  const wanted = normalise(title);
  const ids = new Set([
    ...getSortedSections(data)
      .filter((section) => normalise(section.displayName) === wanted)
      .map((section) => section.id),
    ...Object.entries(PART_HEADINGS)
      .filter(([key]) => normalise(t(key)) === wanted)
      .map(([, id]) => id),
  ]);
  return ids.size === 1 ? [...ids][0] : null;
}

/**
 * The section a click in the resume preview landed in. Templates mark each section
 * and its heading (page-break-attrs.ts) but not its id, so the heading names it.
 * The first heading is the section's own; an "Earlier experience" one comes after.
 */
export function previewSectionAt(target: Element, data: ResumeData, t: Translate): string | null {
  const title = target.closest(SECTION)?.querySelector(TITLE)?.textContent;
  return title ? sectionIdForTitle(title, data, t) : null;
}
