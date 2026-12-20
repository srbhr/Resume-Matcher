import type {
  ResumeDiffSummary,
  ResumeFieldDiff,
} from '@/components/common/resume_previewer_context';

/**
 * Whether the review dialog offers Undo on a change. Mirrors what
 * `keep_changes` (apps/backend/app/services/change_review.py) undoes on its own;
 * the server refuses anything else with a 422.
 */
export function canUndo(change: ResumeFieldDiff): boolean {
  const path = change.field_path;
  switch (change.field_type) {
    case 'summary':
      return true;
    case 'skill':
      return change.change_type === 'added';
    case 'description':
      return /^workExperience\[\d+\]\.description$/.test(path);
    case 'education':
      return /^education\[\d+\]\.description$/.test(path);
    case 'project':
      return /^personalProjects\[\d+\]\.description$/.test(path);
    default:
      return false;
  }
}

// A move can appear as an addition and a removal, or as linked rewrites.
// Only group rows when text leaves and reappears in the same list.
export function changeUnitKeys(changes: ResumeFieldDiff[]): string[] {
  const before = new Set<string>();
  const after = new Set<string>();
  const row = (path: string, text: string) => JSON.stringify([path, text]);
  for (const { field_path, original_value, new_value } of changes) {
    if (!field_path.endsWith('.description')) continue;
    if (original_value) before.add(row(field_path, original_value));
    if (new_value) after.add(row(field_path, new_value));
  }
  const seen = new Map<string, number>();
  return changes.map((change) => {
    const { field_path, original_value, new_value } = change;
    if (
      (original_value && after.has(row(field_path, original_value))) ||
      (new_value && before.has(row(field_path, new_value)))
    ) {
      return 'moved:' + field_path;
    }
    const content = JSON.stringify([
      change.field_path,
      change.field_type,
      change.change_type,
      change.original_value ?? null,
      change.new_value ?? null,
    ]);
    const occurrence = change.occurrence ?? seen.get(content) ?? 0;
    seen.set(content, occurrence + 1);
    return `${content}#${occurrence}`;
  });
}

/** The preview's counts without the undone changes: what Save keeps. */
export function keptSummary(
  summary: ResumeDiffSummary,
  undone: ResumeFieldDiff[]
): ResumeDiffSummary {
  const count = (fieldType: ResumeFieldDiff['field_type'], changeType: string) =>
    undone.filter((c) => c.field_type === fieldType && c.change_type === changeType).length;
  return {
    total_changes: summary.total_changes - undone.length,
    skills_added: summary.skills_added - count('skill', 'added'),
    skills_removed: summary.skills_removed - count('skill', 'removed'),
    descriptions_modified: summary.descriptions_modified - count('description', 'modified'),
    certifications_added: summary.certifications_added - count('certification', 'added'),
    high_risk_changes:
      summary.high_risk_changes - undone.filter((c) => c.confidence === 'high').length,
  };
}
