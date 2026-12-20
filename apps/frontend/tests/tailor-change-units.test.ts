import { describe, expect, it } from 'vitest';
import type {
  ResumeDiffSummary,
  ResumeFieldDiff,
} from '@/components/common/resume_previewer_context';
import { canUndo, changeUnitKeys, keptSummary } from '@/lib/tailor/change-units';

const change = (overrides: Partial<ResumeFieldDiff>): ResumeFieldDiff => ({
  field_path: 'summary',
  field_type: 'summary',
  change_type: 'modified',
  original_value: 'old',
  new_value: 'new',
  confidence: 'medium',
  ...overrides,
});

describe('canUndo', () => {
  it.each([
    ['the summary', change({})],
    [
      'an added skill',
      change({
        field_path: 'additional.technicalSkills',
        field_type: 'skill',
        change_type: 'added',
        original_value: undefined,
        new_value: 'Go',
      }),
    ],
    [
      'a bullet',
      change({ field_path: 'workExperience[0].description', field_type: 'description' }),
    ],
    [
      'an added bullet',
      change({
        field_path: 'workExperience[2].description',
        field_type: 'description',
        change_type: 'added',
      }),
    ],
    [
      'an education description',
      change({ field_path: 'education[0].description', field_type: 'education' }),
    ],
    [
      'a project bullet',
      change({ field_path: 'personalProjects[1].description', field_type: 'project' }),
    ],
    [
      'an added project bullet',
      change({
        field_path: 'personalProjects[0].description',
        field_type: 'project',
        change_type: 'added',
      }),
    ],
  ])('offers Undo on %s', (_name, item) => {
    expect(canUndo(item)).toBe(true);
  });

  it.each([
    [
      'a removed skill',
      change({
        field_path: 'additional.technicalSkills',
        field_type: 'skill',
        change_type: 'removed',
        new_value: undefined,
      }),
    ],
    ['a job entry', change({ field_path: 'workExperience[0]', field_type: 'experience' })],
    ['an education entry', change({ field_path: 'education[0]', field_type: 'education' })],
    ['a project entry', change({ field_path: 'personalProjects[1]', field_type: 'project' })],
    [
      'an added project',
      change({ field_path: 'personalProjects[1]', field_type: 'project', change_type: 'added' }),
    ],
    [
      'a certification',
      change({
        field_path: 'additional.certificationsTraining',
        field_type: 'certification',
        change_type: 'added',
      }),
    ],
    [
      'a language',
      change({ field_path: 'additional.languages', field_type: 'language', change_type: 'added' }),
    ],
    [
      'an award',
      change({ field_path: 'additional.awards', field_type: 'award', change_type: 'added' }),
    ],
  ])('offers no Undo on %s, which the server refuses alone', (_name, item) => {
    expect(canUndo(item)).toBe(false);
  });
});

describe('changeUnitKeys', () => {
  const path = 'workExperience[0].description';
  const moved = [
    change({
      field_path: path,
      field_type: 'description',
      change_type: 'added',
      original_value: undefined,
      new_value: 'c',
    }),
    change({
      field_path: path,
      field_type: 'description',
      change_type: 'modified',
      original_value: 'a',
      new_value: 'a2',
    }),
    change({
      field_path: path,
      field_type: 'description',
      change_type: 'removed',
      original_value: 'c',
      new_value: undefined,
    }),
  ];

  it('makes the added and removed rows of a reordered list one unit', () => {
    const keys = changeUnitKeys(moved);

    expect(keys[0]).toBe(keys[2]);
    expect(keys[1]).not.toBe(keys[0]);
  });

  it('makes a reordered project list one unit too', () => {
    const projectPath = 'personalProjects[0].description';
    const keys = changeUnitKeys(
      moved.map((row) => ({ ...row, field_path: projectPath, field_type: 'project' as const }))
    );

    expect(keys[0]).toBe(keys[2]);
    expect(keys[1]).not.toBe(keys[0]);
  });

  it('keeps an added row on its own when the list lost no row', () => {
    const keys = changeUnitKeys(moved.slice(0, 2));

    expect(new Set(keys).size).toBe(2);
  });

  it('keys by content, so the same change keeps its key in a new list', () => {
    const summary = change({});
    const before = changeUnitKeys([summary, moved[1]]);
    const after = changeUnitKeys([moved[1], change({ field_path: 'x' }), summary]);

    expect(after[2]).toBe(before[0]);
    expect(after[0]).toBe(before[1]);
  });

  it('tells two identical changes apart', () => {
    const skill = change({
      field_path: 'additional.technicalSkills',
      field_type: 'skill',
      change_type: 'added',
      original_value: undefined,
      new_value: 'Go',
    });

    const keys = changeUnitKeys([skill, { ...skill }]);

    expect(keys[0]).not.toBe(keys[1]);
  });
});

describe('keptSummary', () => {
  const summary: ResumeDiffSummary = {
    total_changes: 6,
    skills_added: 2,
    skills_removed: 1,
    descriptions_modified: 2,
    certifications_added: 1,
    high_risk_changes: 1,
  };

  it("is the preview's counts when nothing is undone", () => {
    expect(keptSummary(summary, [])).toEqual(summary);
  });

  it('takes each undone change off the count it was in', () => {
    const undone = [
      change({
        field_path: 'additional.technicalSkills',
        field_type: 'skill',
        change_type: 'added',
        original_value: undefined,
        new_value: 'Go',
        confidence: 'high',
      }),
      change({ field_path: 'workExperience[0].description', field_type: 'description' }),
      change({ field_path: 'summary', field_type: 'summary' }),
    ];

    expect(keptSummary(summary, undone)).toEqual({
      total_changes: 3,
      skills_added: 1,
      skills_removed: 1,
      descriptions_modified: 1,
      certifications_added: 1,
      high_risk_changes: 0,
    });
  });
});

it('links opposite substitutions but keeps independent removals and additions separate', () => {
  const bullet = {
    field_path: 'workExperience[0].description',
    field_type: 'description',
  } as const;
  const [first, last, removed, added] = changeUnitKeys([
    change({ ...bullet, original_value: 'A', new_value: 'D' }),
    change({ ...bullet, original_value: 'D', new_value: 'A' }),
    change({ ...bullet, change_type: 'removed', original_value: 'E', new_value: undefined }),
    change({ ...bullet, change_type: 'added', original_value: undefined, new_value: 'F' }),
  ]);
  expect(first).toBe(last);
  expect(new Set([first, removed, added]).size).toBe(3);
});
