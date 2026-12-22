import type { ComponentType } from 'react';
import { EnvelopeSimple } from '@/components/ui/icons/envelope-simple';
import { FileText } from '@/components/ui/icons/file-text';
import type { IconProps } from '@/components/ui/icons/icon-svg';
import { ListBullets } from '@/components/ui/icons/list-bullets';
import { MagnifyingGlass } from '@/components/ui/icons/magnifying-glass';
import { PencilSimple } from '@/components/ui/icons/pencil-simple';
import { SquaresFour } from '@/components/ui/icons/squares-four';

/** How a running step's icon moves (hardware.css). */
export type StepMotion = 'scan' | 'pick' | 'write' | 'look' | 'send';

export interface ProgressStep {
  /** Its name: `progress.steps.{id}`. */
  id: string;
  icon: ComponentType<IconProps>;
  motion: StepMotion;
  /** The server stages it covers, in order. */
  stages: string[];
  /** The findings it lists (`progress.details.{key}`). */
  details: string[];
}

/** The steps of a tailoring, from the backend's stage names (services/tailoring.py). */
export const TAILOR_STEPS: ProgressStep[] = [
  {
    id: 'read',
    icon: FileText,
    motion: 'scan',
    stages: ['load_job_keywords', 'load_original_resume'],
    details: ['keywords_found'],
  },
  {
    id: 'choose',
    icon: ListBullets,
    motion: 'pick',
    stages: ['select_bullets', 'plan_skill_targets'],
    details: ['bullets_kept', 'skills_planned'],
  },
  {
    id: 'write',
    icon: PencilSimple,
    motion: 'write',
    stages: [
      'generate_resume_diffs',
      'apply_resume_diffs',
      'generate_resume',
      'preserve_source_fields',
      'refine_resume',
    ],
    details: ['lines_changed', 'keywords_added'],
  },
  {
    id: 'check',
    icon: MagnifyingGlass,
    motion: 'look',
    stages: [
      'critique_writing',
      'rewrite_writing',
      'final_page_check',
      'register_preview',
      'calculate_diff',
      'serialize_preview',
    ],
    details: ['weak_lines', 'lines_rewritten', 'pages'],
  },
];

/**
 * A queued job's steps (`execute_tailoring_pipeline`). It runs unattended, so it writes
 * the letter and the other extras itself. It plans no skills, and chooses bullets only
 * when the job has length options: without them that step is left out, not shown as done.
 */
export const queueSteps = (selectsBullets: boolean): ProgressStep[] => [
  ...TAILOR_STEPS.filter((step) => selectsBullets || step.id !== 'choose'),
  {
    id: 'extras',
    icon: EnvelopeSimple,
    motion: 'send',
    stages: ['write_extras', 'save_resume'],
    details: ['title', 'cover_letter', 'outreach', 'interview_prep'],
  },
];

/** Improve writing in the editor. */
export const WRITING_STEPS: ProgressStep[] = [
  {
    id: 'critique',
    icon: MagnifyingGlass,
    motion: 'look',
    stages: ['critique_writing'],
    details: ['weak_lines'],
  },
  {
    id: 'rewrite',
    icon: PencilSimple,
    motion: 'write',
    stages: ['rewrite_writing'],
    details: ['lines_rewritten'],
  },
];

export const UPLOAD_STEPS: ProgressStep[] = [
  { id: 'readFile', icon: FileText, motion: 'scan', stages: ['read_file'], details: [] },
  { id: 'sort', icon: SquaresFour, motion: 'pick', stages: ['parse_sections'], details: [] },
];
