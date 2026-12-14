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

const isRowMove = (change: ResumeFieldDiff): boolean =>
  change.field_path.endsWith('.description') && change.change_type !== 'modified';

/**
 * One key per change, naming what Undo toggles together. A bullet list that both
 * gained and lost rows had rows reordered: its added and removed rows share one key,
 * because undoing part of a move would print a bullet twice or drop it (the server
 * refuses that too). Keys come from content, so a choice survives a refreshed list.
 */
export function changeUnitKeys(changes: ResumeFieldDiff[]): string[] {
  const moveKinds = new Map<string, Set<string>>();
  for (const change of changes.filter(isRowMove)) {
    const kinds = moveKinds.get(change.field_path) ?? new Set<string>();
    kinds.add(change.change_type);
    moveKinds.set(change.field_path, kinds);
  }
  const seen = new Map<string, number>();
  return changes.map((change) => {
    if (isRowMove(change) && moveKinds.get(change.field_path)?.size === 2) {
      return `moved:${change.field_path}`;
    }
    const content = JSON.stringify([
      change.field_path,
      change.field_type,
      change.change_type,
      change.original_value ?? null,
      change.new_value ?? null,
    ]);
    const occurrence = seen.get(content) ?? 0;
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
