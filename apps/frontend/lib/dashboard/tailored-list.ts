import type { ResumeListItem } from '@/lib/api/resume';

export type TailoredSort = 'recent' | 'name';

/**
 * Filter by master and target role, then sort by edit time or display title.
 */
export function visibleTailored(
  resumes: readonly ResumeListItem[],
  {
    master,
    query = '',
    sort,
    titleOf,
    locale,
  }: {
    /** A master's resume id, or 'all'. */
    master: string;
    query?: string;
    sort: TailoredSort;
    titleOf: (resume: ResumeListItem) => string;
    locale: string;
  }
): ResumeListItem[] {
  const edited = (resume: ResumeListItem) => Date.parse(resume.updated_at || resume.created_at);
  const keyword = query.trim().toLowerCase();
  return resumes
    .filter((resume) => master === 'all' || resume.parent_id === master)
    .filter(
      (resume) =>
        !keyword || (resume.jobRole?.trim() || resume.title || '').toLowerCase().includes(keyword)
    )
    .sort((a, b) =>
      sort === 'name' ? titleOf(a).localeCompare(titleOf(b), locale) : edited(b) - edited(a)
    );
}
