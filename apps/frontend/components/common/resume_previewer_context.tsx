'use client';

import React, { createContext, useContext, useState, ReactNode } from 'react';
import type { BulletSelectionSummary } from '@/lib/api/resume';
import type { WritingReport } from '@/lib/api/writing';

export interface PersonalInfo {
  name: string;
  title?: string;
  email: string;
  phone: string;
  location: string;
  website?: string;
  linkedin?: string;
  github?: string;
}

export interface ExperienceEntry {
  id: number;
  title: string;
  company: string;
  location?: string;
  years?: string;
  description: string[];
  descriptionStyles?: ('bullet' | 'plain')[];
}

export interface EducationEntry {
  id: number;
  institution: string;
  degree: string;
  years?: string;
  description?: string;
}

export interface ProjectEntry {
  id: number;
  name: string;
  role?: string;
  years?: string;
  description: string[];
  descriptionStyles?: ('bullet' | 'plain')[];
}

export interface AdditionalInfo {
  technicalSkills: string[];
  languages: string[];
  certificationsTraining: string[];
  awards: string[];
}

export interface ATSSubScores {
  keyword_match: number;
  skills_coverage: number;
  /** Null when the job posting has no title. */
  title_match?: number | null;
  section_completeness: number;
  /** Null when the resume has fewer than two dates. */
  date_consistency?: number | null;
}

export interface ATSScore {
  overall_score: number;
  sub_scores: ATSSubScores;
  missing_keywords: string[];
  injectable_keywords: string[];
  recommendations: string[];
}

export interface ResumeDiffSummary {
  total_changes: number;
  skills_added: number;
  skills_removed: number;
  descriptions_modified: number;
  certifications_added: number;
  high_risk_changes: number;
}

export interface ResumeFieldDiff {
  field_path: string;
  field_type:
    | 'skill'
    | 'description'
    | 'summary'
    | 'certification'
    | 'experience'
    | 'education'
    | 'project'
    | 'language'
    | 'award';
  change_type: 'added' | 'removed' | 'modified';
  occurrence?: number;
  original_value?: string;
  new_value?: string;
  confidence: 'low' | 'medium' | 'high';
}

export interface ResumePreview {
  personalInfo: PersonalInfo;
  summary?: string;
  workExperience: ExperienceEntry[];
  education: EducationEntry[];
  personalProjects: ProjectEntry[];
  additional: AdditionalInfo;
}

export interface InterviewPrepQuestion {
  question: string;
  focus_area?: string | null;
  suggested_answer_points: string[];
}

export interface InterviewPrepSkillGap {
  skill: string;
  why_it_matters: string;
  preparation_suggestion: string;
}

export interface InterviewPrepData {
  role_fit_analysis: string[];
  resume_questions: InterviewPrepQuestion[];
  project_follow_ups: InterviewPrepQuestion[];
  skill_gaps: InterviewPrepSkillGap[];
  talking_points: string[];
}

export interface Data {
  request_id: string;
  preview_id?: string | null;
  preview_expires_at?: string | null;
  resume_id: string | null;
  job_id: string;
  resume_preview: ResumePreview;
  details?: string;
  commentary?: string;
  improvements?: {
    suggestion: string;
    lineNumber?: string | number;
  }[];
  original_resume_markdown?: string;
  updated_resume_markdown?: string;
  job_description?: string;
  job_keywords?: string;
  cover_letter?: string;
  outreach_message?: string;
  interview_prep?: InterviewPrepData | null;
  diff_summary?: ResumeDiffSummary;
  detailed_changes?: ResumeFieldDiff[];
  ats_score?: ATSScore;
  bullet_selection?: BulletSelectionSummary | null;
  writing?: WritingReport | null;
  /** Where each forced keyword landed (apply-keywords responses). */
  keyword_placements?: KeywordPlacement[];
  /** What went less well, as "CODE: text" in English; read the code (lib/tailor/warnings.ts). */
  warnings?: string[];
  /** Keywords the user forced into this preview. */
  forced_keywords?: string[];
}

/** Where one forced keyword landed: line paths, or `additional.technicalSkills`. */
export interface KeywordPlacement {
  keyword: string;
  paths: string[];
}

export interface ImprovedResult {
  data: Data;
}

interface ContextValue {
  improvedData: ImprovedResult | null;
  setImprovedData: (data: ImprovedResult) => void;
}

const ResumePreviewContext = createContext<ContextValue | undefined>(undefined);

export function ResumePreviewProvider({ children }: { children: ReactNode }) {
  const [improvedData, setImprovedData] = useState<ImprovedResult | null>(null);
  return (
    <ResumePreviewContext.Provider value={{ improvedData, setImprovedData }}>
      {children}
    </ResumePreviewContext.Provider>
  );
}

export function useResumePreview(): ContextValue {
  const ctx = useContext(ResumePreviewContext);
  if (!ctx) throw new Error('useResumePreview must be used within ResumePreviewProvider');
  return ctx;
}
