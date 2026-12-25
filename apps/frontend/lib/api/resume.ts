import type {
  ATSScore,
  ImprovedResult,
  InterviewPrepData,
  ResumeFieldDiff,
} from '@/components/common/resume_previewer_context';
import type { ResumeData } from '@/components/dashboard/resume-component';
import { DEFAULT_TEMPLATE_SETTINGS, type TemplateSettings } from '@/lib/types/template-settings';
import { type Locale } from '@/i18n/config';
import { clearResumeWizardCompletion } from '@/lib/utils/resume-wizard-storage';
import { clearInterviewPractice } from '@/lib/utils/interview-practice-storage';
import { API_BASE, apiPost, apiPatch, apiDelete, apiFetch, apiError } from './client';

// Matches backend schemas/models.py ResumeData
interface ProcessedResume {
  personalInfo?: {
    name?: string;
    title?: string;
    email?: string;
    phone?: string;
    location?: string;
    website?: string | null;
    linkedin?: string | null;
    github?: string | null;
  };
  summary?: string;
  workExperience?: Array<{
    id: number;
    title?: string;
    company?: string;
    location?: string | null;
    years?: string;
    description?: string[];
    descriptionStyles?: ('bullet' | 'plain')[];
  }>;
  education?: Array<{
    id: number;
    institution?: string;
    degree?: string;
    years?: string;
    description?: string | null;
  }>;
  personalProjects?: Array<{
    id: number;
    name?: string;
    role?: string;
    years?: string;
    github?: string | null;
    website?: string | null;
    description?: string[];
    descriptionStyles?: ('bullet' | 'plain')[];
  }>;
  additional?: {
    technicalSkills?: string[];
    languages?: string[];
    certificationsTraining?: string[];
    awards?: string[];
  };
}

/** Maximum number of master resumes; keep in sync with backend app/database.py. */
export const MAX_MASTER_RESUMES = 5;

/** Template settings sent with a preview so the backend can fit bullets to one page. */
export interface PageFitSettings {
  template: string;
  pageSize: 'A4' | 'LETTER';
  marginTop: number;
  marginBottom: number;
  marginLeft: number;
  marginRight: number;
  sectionSpacing: number;
  itemSpacing: number;
  lineHeight: number;
  fontSize: number;
  headerScale: number;
  headerFont: string;
  bodyFont: string;
  compactMode: boolean;
  showContactIcons: boolean;
  accentColor: string;
  linkStyle: string;
  listSkills: string;
  listLanguages: string;
  listCertifications: string;
  listAwards: string;
  photoSide: string;
  lang?: string;
  contentLang?: string;
}

/** Summary of harness-steered bullet selection returned by improve/preview. */
export interface BulletSelectionSummary {
  /** Null when no per-entry bullet cap was applied. */
  max_per_entry: number | null;
  /** Page limit page fit aimed for; null/absent when page fit was not requested. */
  max_pages?: number | null;
  bullets_before: number;
  bullets_after: number;
  trimmed_for_fit: number;
  scoring: 'llm' | 'keyword_fallback';
  page_fit: 'fits' | 'trimmed' | 'over' | 'unavailable' | 'skipped';
  final_pages: number | null;
  /** Re-render of the rewritten result: 'skipped' means final_pages predates the rewrite. */
  final_check?: 'ok' | 'skipped' | null;
}

/**
 * The list-row styles as print parameters. Settings saved before the option
 * existed have no listStyle; they print with the default, pills.
 */
function listStyleQuery(settings: TemplateSettings) {
  const list = { ...DEFAULT_TEMPLATE_SETTINGS.listStyle, ...settings.listStyle };
  return {
    listSkills: list.skills,
    listLanguages: list.languages,
    listCertifications: list.certifications,
    listAwards: list.awards,
  };
}

/** Maps builder template settings onto the PDF/page-fit parameter names. */
export function toPageFitSettings(
  settings: TemplateSettings,
  locale?: string,
  contentLanguage?: string
): PageFitSettings {
  return {
    template: settings.template,
    pageSize: settings.pageSize,
    marginTop: settings.margins.top,
    marginBottom: settings.margins.bottom,
    marginLeft: settings.margins.left,
    marginRight: settings.margins.right,
    sectionSpacing: settings.spacing.section,
    itemSpacing: settings.spacing.item,
    lineHeight: settings.spacing.lineHeight,
    fontSize: settings.fontSize.base,
    headerScale: settings.fontSize.headerScale,
    headerFont: settings.fontSize.headerFont,
    bodyFont: settings.fontSize.bodyFont,
    compactMode: settings.compactMode,
    showContactIcons: settings.showContactIcons,
    accentColor: settings.accentColor,
    linkStyle: settings.linkStyle ?? DEFAULT_TEMPLATE_SETTINGS.linkStyle,
    ...listStyleQuery(settings),
    photoSide: settings.photoSide ?? DEFAULT_TEMPLATE_SETTINGS.photoSide,
    ...(locale ? { lang: locale } : {}),
    ...(contentLanguage ? { contentLang: contentLanguage } : {}),
  };
}

interface ResumeResponse {
  request_id: string;
  data: {
    resume_id: string;
    raw_resume: {
      id: number | null;
      content: string;
      content_type: string;
      created_at: string;
      processing_status: 'pending' | 'processing' | 'ready' | 'failed';
      /** Why the last AI parse failed (lib/processing-errors), when it did. */
      processing_error?: string | null;
    };
    processed_resume: ProcessedResume | null;
    cover_letter?: string | null;
    outreach_message?: string | null;
    interview_prep?: InterviewPrepData | null;
    parent_id?: string | null; // For determining if resume is tailored
    title?: string | null;
    is_master?: boolean;
    is_default_master?: boolean;
    // The resume's saved formatting; null until it is formatted in the builder.
    template_settings?: TemplateSettings | null;
  };
}

/** Response from resume upload endpoint */
export interface ResumeUploadResponse {
  message: string;
  request_id: string;
  resume_id: string;
  processing_status: 'pending' | 'processing' | 'ready' | 'failed';
  /** Why the AI parse failed (lib/processing-errors), when it did. */
  processing_error?: string | null;
  is_master: boolean;
  is_default_master?: boolean;
}

interface ImproveResumeConfirmRequest {
  resume_id: string;
  job_id: string;
  preview_id?: string | null;
  improved_data: ResumeData;
  improvements: Array<{
    suggestion: string;
    lineNumber?: number | null;
  }>;
  /** Keywords the user forced into this preview (stored; they lead interview prep). */
  forced_keywords?: string[];
  /** Confirmed keywords to add to the master resume's skills. */
  master_skills_to_add?: string[];
  /** Changes from the preview's diff the user undid; they keep the master's text. */
  rejected_changes?: ResumeFieldDiff[];
  /** Id to follow the extras being written with followProgress. */
  progress_id?: string;
}

function normalizeResumeId(resumeId: string): string {
  const normalized = resumeId.trim();
  if (!normalized) {
    throw new Error('Resume ID is required.');
  }
  return normalized;
}

export interface ResumeListItem {
  resume_id: string;
  filename: string | null;
  is_master: boolean;
  is_default_master?: boolean;
  parent_id: string | null;
  processing_status: 'pending' | 'processing' | 'ready' | 'failed';
  created_at: string;
  updated_at: string;
  title?: string | null;
  template_settings?: TemplateSettings | null;
  // Optional lightweight snippet of associated job description (populated client-side)
  jobSnippet?: string;
}

async function postImprove(
  endpoint: string,
  payload: Record<string, unknown>
): Promise<ImprovedResult> {
  let response: Response;
  try {
    response = await apiPost(endpoint, payload);
  } catch (networkError) {
    console.error(`Network error during ${endpoint}:`, networkError);
    throw networkError;
  }

  if (!response.ok) {
    const error = await apiError(response, `Improve failed (status ${response.status}).`);
    console.error('Improve failed:', error.status, error.detail);
    throw error;
  }
  const text = await response.text();

  try {
    return JSON.parse(text) as ImprovedResult;
  } catch (parseError) {
    console.error('Failed to parse improve response:', parseError, 'Raw response:', text);
    throw parseError;
  }
}

/**
 * Uploads job descriptions and returns a job_id. `details` are the role and
 * company the user typed for a single description; they win over what tailoring
 * extracts for the tracker card.
 */
export async function uploadJobDescriptions(
  descriptions: string[],
  resumeId: string,
  details?: { role?: string; company?: string }
): Promise<string> {
  const res = await apiPost('/jobs/upload', {
    job_descriptions: descriptions,
    resume_id: resumeId,
    ...(details?.role ? { role: details.role } : {}),
    ...(details?.company ? { company: details.company } : {}),
  });
  if (!res.ok) throw await apiError(res, `Upload failed with status ${res.status}`);
  const data = await res.json();
  return data.job_id[0];
}

/** Improves the resume and returns the full preview object */
export async function improveResume(
  resumeId: string,
  jobId: string,
  promptId?: string
): Promise<ImprovedResult> {
  return postImprove('/resumes/improve', {
    resume_id: resumeId,
    job_id: jobId,
    prompt_id: promptId ?? null,
  });
}

/** How long a tailored resume may be: bullets kept per entry, and pages to fit. */
export interface TailorLengthOptions {
  maxBulletsPerEntry?: number;
  pageFit?: PageFitSettings;
  maxPages?: number;
}

/** The request fields for length options, the same for a preview and a queued job. */
function lengthFields(options?: TailorLengthOptions) {
  return {
    ...(options?.maxBulletsPerEntry !== undefined
      ? { max_bullets_per_entry: options.maxBulletsPerEntry }
      : {}),
    ...(options?.pageFit !== undefined ? { page_fit: options.pageFit } : {}),
    ...(options?.maxPages !== undefined ? { max_pages: options.maxPages } : {}),
  };
}

/** Previews the resume improvement without saving */
export async function previewImproveResume(
  resumeId: string,
  jobId: string,
  promptId?: string,
  options?: TailorLengthOptions & {
    /** Id to follow the live stages with followProgress. */
    progressId?: string;
  }
): Promise<ImprovedResult> {
  return postImprove('/resumes/improve/preview', {
    resume_id: resumeId,
    job_id: jobId,
    prompt_id: promptId ?? null,
    ...(options?.progressId ? { progress_id: options.progressId } : {}),
    ...lengthFields(options),
  });
}

/** A job keyword to work into a preview; `attested` = the user confirmed "I have this". */
export interface ForcedKeywordInput {
  keyword: string;
  attested: boolean;
}

/**
 * Works chosen job keywords into a preview. The result is a new preview (new
 * preview_id) to review and confirm; nothing is saved yet.
 */
export async function applyKeywords(payload: {
  resume_id: string;
  job_id: string;
  preview_id: string;
  improved_data: ResumeData;
  keywords: ForcedKeywordInput[];
  prompt_id?: string;
}): Promise<ImprovedResult> {
  return postImprove(
    '/resumes/improve/apply-keywords',
    payload as unknown as Record<string, unknown>
  );
}

/** Confirms and saves a tailored resume */
export async function confirmImproveResume(
  payload: ImproveResumeConfirmRequest
): Promise<ImprovedResult> {
  return postImprove('/resumes/improve/confirm', payload as unknown as Record<string, unknown>);
}

/** Fetches a raw resume record for previewing the original upload */
export async function fetchResume(resumeId: string): Promise<ResumeResponse['data']> {
  const res = await apiFetch(`/resumes?resume_id=${encodeURIComponent(resumeId)}`);
  if (!res.ok) throw await apiError(res, `Failed to load resume (status ${res.status}).`);
  const payload = (await res.json()) as ResumeResponse;
  // Support both raw_resume content (initial) and processed_resume (if available)
  // The viewer/builder logic should prioritize processed data if present
  return payload.data;
}

export async function fetchResumeList(includeMaster = false): Promise<ResumeListItem[]> {
  const res = await apiFetch(`/resumes/list?include_master=${includeMaster ? 'true' : 'false'}`);
  if (!res.ok) throw await apiError(res, `Failed to load resumes list (status ${res.status}).`);
  const payload = (await res.json()) as { data: ResumeListItem[] };
  return payload.data;
}

export async function updateResume(
  resumeId: string,
  resumeData: ProcessedResume
): Promise<ResumeResponse['data']> {
  const res = await apiPatch(`/resumes/${encodeURIComponent(resumeId)}`, resumeData);
  if (!res.ok) throw await apiError(res, `Failed to update resume (status ${res.status}).`);
  const payload = (await res.json()) as ResumeResponse;
  return payload.data;
}

export function getResumePdfUrl(
  resumeId: string,
  settings?: TemplateSettings,
  locale?: Locale,
  contentLanguage?: Locale
): string {
  const normalizedId = normalizeResumeId(resumeId);
  // The same settings, in the same names, as page fitting sends: one mapping.
  const params = new URLSearchParams(
    settings
      ? Object.entries(toPageFitSettings(settings, locale, contentLanguage)).map(
          ([name, value]) => [name, String(value)]
        )
      : [
          ['template', 'swiss-single'],
          ['pageSize', 'A4'],
          ...(locale ? [['lang', locale]] : []),
          ...(contentLanguage ? [['contentLang', contentLanguage]] : []),
        ]
  );

  return `${API_BASE}/resumes/${encodeURIComponent(normalizedId)}/pdf?${params.toString()}`;
}

export async function downloadResumePdf(
  resumeId: string,
  settings?: TemplateSettings,
  locale?: Locale,
  contentLanguage?: Locale
): Promise<Blob> {
  const url = getResumePdfUrl(resumeId, settings, locale, contentLanguage);
  const res = await apiFetch(url);
  if (!res.ok) throw await apiError(res, `Failed to download resume (status ${res.status}).`);
  return await res.blob();
}

export function getResumeLatexUrl(
  resumeId: string,
  settings?: TemplateSettings,
  locale?: Locale
): string {
  const pdfUrl = getResumePdfUrl(resumeId, settings, locale);
  return pdfUrl.replace('/pdf?', '/latex?');
}

export async function downloadResumeLatex(
  resumeId: string,
  settings?: TemplateSettings,
  locale?: Locale
): Promise<Blob> {
  const url = getResumeLatexUrl(resumeId, settings, locale);
  const res = await apiFetch(url);
  if (!res.ok) throw await apiError(res, `Failed to download LaTeX export (status ${res.status}).`);
  return await res.blob();
}

/** Deletes a resume by ID */
export async function deleteResume(resumeId: string): Promise<void> {
  const res = await apiDelete(`/resumes/${encodeURIComponent(resumeId)}`);
  if (!res.ok) throw await apiError(res, `Failed to delete resume (status ${res.status}).`);
  clearResumeWizardCompletion(resumeId);
  // Its practice notes are the user's own text; they go with the resume.
  clearInterviewPractice(resumeId);
}

/**
 * The photo of a photo CV (a JPEG data URL), or null when the resume has none.
 * It is its own resource: resume JSON never carries it.
 */
export async function fetchResumePhoto(resumeId: string): Promise<string | null> {
  const res = await apiFetch(`/resumes/${encodeURIComponent(resumeId)}/photo`);
  if (!res.ok) throw await apiError(res, `Failed to load the photo (status ${res.status}).`);
  return ((await res.json()) as { photo: string | null }).photo;
}

/** Image types the photo upload accepts; the server checks the bytes too. */
export const RESUME_PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'] as const;
/** The server's upload limit (MAX_PHOTO_BYTES in app/services/resume_photo.py). */
export const RESUME_PHOTO_MAX_BYTES = 5 * 1024 * 1024;
/** The `code` of the 422 for a photo with too many pixels to decode. */
export const RESUME_PHOTO_TOO_MANY_PIXELS = 'photo_too_many_pixels';

/** Stores a photo; the server crops it to 35:45 and returns it as a data URL. */
export async function uploadResumePhoto(resumeId: string, file: File): Promise<string> {
  const form = new FormData();
  form.append('file', file);
  const res = await apiFetch(`/resumes/${encodeURIComponent(resumeId)}/photo`, {
    method: 'PUT',
    body: form,
  });
  if (!res.ok) throw await apiError(res, `Failed to upload the photo (status ${res.status}).`);
  return ((await res.json()) as { photo: string }).photo;
}

/** Removes the resume's photo. */
export async function deleteResumePhoto(resumeId: string): Promise<void> {
  const res = await apiDelete(`/resumes/${encodeURIComponent(resumeId)}/photo`);
  if (!res.ok) throw await apiError(res, `Failed to remove the photo (status ${res.status}).`);
}

/** Updates the cover letter for a resume */
export async function updateCoverLetter(resumeId: string, content: string): Promise<void> {
  const res = await apiPatch(`/resumes/${encodeURIComponent(resumeId)}/cover-letter`, { content });
  if (!res.ok) throw await apiError(res, `Failed to update cover letter (status ${res.status}).`);
}

/** Updates the outreach message for a resume */
export async function updateOutreachMessage(resumeId: string, content: string): Promise<void> {
  const res = await apiPatch(`/resumes/${encodeURIComponent(resumeId)}/outreach-message`, {
    content,
  });
  if (!res.ok)
    throw await apiError(res, `Failed to update outreach message (status ${res.status}).`);
}

/** Renames a resume by updating its title */
export async function renameResume(resumeId: string, title: string): Promise<void> {
  const res = await apiPatch(`/resumes/${encodeURIComponent(resumeId)}/title`, { title });
  if (!res.ok) throw await apiError(res, `Failed to rename resume (status ${res.status}).`);
}

/**
 * Saves the resume's formatting (template, margins, fonts...) chosen in the builder.
 * `session` and `revision` order one builder session's saves: the backend ignores a
 * save older than the one that session already stored.
 */
export async function updateResumeTemplateSettings(
  resumeId: string,
  settings: TemplateSettings,
  order: { session: string; revision: number }
): Promise<void> {
  // keepalive: the builder sends a pending save as the page unloads.
  const res = await apiFetch(`/resumes/${encodeURIComponent(resumeId)}/template-settings`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...settings, ...order }),
    keepalive: true,
  });
  if (!res.ok)
    throw await apiError(res, `Failed to save resume formatting (status ${res.status}).`);
}

/** Marks a master resume as the default one used for tailoring */
export async function setDefaultMasterResume(
  resumeId: string
): Promise<{ resume_id: string; is_default_master: boolean }> {
  const normalizedId = normalizeResumeId(resumeId);
  const res = await apiPost(`/resumes/${encodeURIComponent(normalizedId)}/default`, {});
  if (!res.ok)
    throw await apiError(res, `Failed to set default master resume (status ${res.status}).`);
  return res.json();
}

/** Result of duplicating a resume: the copy is a new resume with its own id. */
export interface DuplicateResumeResponse {
  resume_id: string;
  title: string;
  is_master: boolean;
  is_default_master: boolean;
  parent_id: string | null;
}

/** A failed duplicate request. `message` is the server's own text for a 409. */
export class DuplicateResumeError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message);
    this.name = 'DuplicateResumeError';
  }
}

/** Copies a whole resume (content, template settings, track title) into a new resume */
export async function duplicateResume(resumeId: string): Promise<DuplicateResumeResponse> {
  const normalizedId = normalizeResumeId(resumeId);
  const res = await apiPost(`/resumes/${encodeURIComponent(normalizedId)}/duplicate`, {});
  if (!res.ok) {
    // A 409 (not ready yet, or master limit reached) carries a user-facing reason in `detail`.
    const error = await apiError(res, `Failed to duplicate resume (status ${res.status}).`);
    throw new DuplicateResumeError(error.message, error.status);
  }
  return res.json();
}

/** Downloads cover letter as PDF */
export function getCoverLetterPdfUrl(
  resumeId: string,
  pageSize: 'A4' | 'LETTER' = 'A4',
  locale?: Locale
): string {
  const normalizedId = normalizeResumeId(resumeId);
  const params = new URLSearchParams({ pageSize });
  if (locale) {
    params.set('lang', locale);
  }
  return `${API_BASE}/resumes/${encodeURIComponent(normalizedId)}/cover-letter/pdf?${params.toString()}`;
}

export async function downloadCoverLetterPdf(
  resumeId: string,
  pageSize: 'A4' | 'LETTER' = 'A4',
  locale?: Locale
): Promise<Blob> {
  const url = getCoverLetterPdfUrl(resumeId, pageSize, locale);
  const res = await apiFetch(url);
  if (!res.ok) throw await apiError(res, `Failed to download cover letter (status ${res.status}).`);
  return await res.blob();
}

/** Generates a cover letter on-demand for a tailored resume */
export async function generateCoverLetter(resumeId: string): Promise<string> {
  const res = await apiPost(`/resumes/${encodeURIComponent(resumeId)}/generate-cover-letter`, {});
  if (!res.ok) throw await apiError(res, `Failed to generate cover letter (status ${res.status}).`);
  const data = await res.json();
  return data.content;
}

/** Generates an outreach message on-demand for a tailored resume */
export async function generateOutreachMessage(resumeId: string): Promise<string> {
  const res = await apiPost(`/resumes/${encodeURIComponent(resumeId)}/generate-outreach`, {});
  if (!res.ok)
    throw await apiError(res, `Failed to generate outreach message (status ${res.status}).`);
  const data = await res.json();
  return data.content;
}

/** Generates interview preparation on-demand for a tailored resume */
export async function generateInterviewPrep(resumeId: string): Promise<InterviewPrepData> {
  const res = await apiPost(`/resumes/${encodeURIComponent(resumeId)}/generate-interview-prep`, {});
  if (!res.ok)
    throw await apiError(res, `Failed to generate interview preparation (status ${res.status}).`);
  const data = (await res.json()) as { interview_prep: InterviewPrepData };
  return data.interview_prep;
}

/** Retries AI processing for a failed resume */
export async function retryProcessing(
  resumeId: string
): Promise<Pick<ResumeUploadResponse, 'resume_id' | 'processing_status' | 'processing_error'>> {
  const res = await apiPost(`/resumes/${encodeURIComponent(resumeId)}/retry-processing`, {});
  if (res.status === 409) {
    // Another attempt owns the row. Observe it instead of labeling it failed.
    const current = await fetchResume(resumeId);
    return {
      resume_id: resumeId,
      processing_status: current.raw_resume.processing_status,
      processing_error: current.raw_resume.processing_error ?? null,
    };
  }
  if (!res.ok) throw await apiError(res, `Failed to retry processing (status ${res.status}).`);
  return res.json();
}

/** Last calculated ATS score of a saved tailored resume. */
export interface ATSScoreRecord {
  score: ATSScore;
  /** UTC ISO-8601 time of the calculation. */
  calculated_at: string;
}

/** Last calculated ATS score, or null when it was never calculated. */
export async function fetchLastAtsScore(resumeId: string): Promise<ATSScoreRecord | null> {
  const res = await apiFetch(`/resumes/${encodeURIComponent(resumeId)}/ats-score`);
  if (!res.ok) throw await apiError(res, `Failed to fetch ATS score (status ${res.status}).`);
  return res.json();
}

/** Recalculates the ATS score from the saved resume and stores it as the last score. */
export async function recalculateAtsScore(resumeId: string): Promise<ATSScoreRecord> {
  const res = await apiPost(`/resumes/${encodeURIComponent(resumeId)}/ats-score`, {});
  if (!res.ok) throw await apiError(res, `Failed to recalculate ATS score (status ${res.status}).`);
  return res.json();
}

/** The job description used to tailor a resume */
export interface ResumeJobDescription {
  job_id: string;
  content: string;
  /** Terms the ATS score's keyword match counts; null when the job has no valid saved keywords. */
  keywords: string[] | null;
  company: string | null;
  /** Keywords the user forced in; JD Match highlights them apart. */
  forced_keywords?: string[];
}

/** Fetches the job description used to tailor a resume */
export async function fetchJobDescription(resumeId: string): Promise<ResumeJobDescription> {
  const res = await apiFetch(`/resumes/${encodeURIComponent(resumeId)}/job-description`);
  if (!res.ok) throw await apiError(res, `Failed to fetch job description (status ${res.status}).`);
  return res.json();
}

export type QueueItemStatus = 'pending' | 'processing' | 'completed' | 'failed';

export interface QueueItem {
  item_id: string;
  resume_id: string;
  job_description_snippet: string;
  role: string;
  company: string;
  job_req_id: string;
  status: QueueItemStatus;
  tailored_resume_id: string | null;
  title: string | null;
  job_id: string | null;
  /**
   * Failure code when status is 'failed': not_found, too_large, timeout, failed,
   * or a `model_*` code from lib/processing-errors.ts.
   */
  error: string | null;
  /** How the bullets were chosen and whether the result fits; null without length options. */
  bullet_selection?: BulletSelectionSummary | null;
  /** The job has length options, so tailoring chooses bullets before it writes. */
  selects_bullets?: boolean;
  rate_limit_seconds: number;
  created_at: string;
  updated_at: string;
}

export interface JobMetadata {
  role: string;
  company: string;
  job_req_id: string;
}

/** Queue an individual job description for sequential background tailoring */
export async function addJobToQueue(
  resumeId: string,
  jobDescription: string,
  rateLimitSeconds: number = 5,
  role?: string,
  company?: string,
  jobReqId?: string,
  promptId?: string,
  length?: TailorLengthOptions,
  /** Which of role and company the user typed; the others were detected. */
  typed?: ('role' | 'company')[]
): Promise<QueueItem> {
  const res = await apiPost('/jobs/queue', {
    resume_id: resumeId,
    job_description: jobDescription,
    rate_limit_seconds: rateLimitSeconds,
    role: role || undefined,
    company: company || undefined,
    job_req_id: jobReqId || undefined,
    prompt_id: promptId || undefined,
    user_details: typed,
    ...lengthFields(length),
  });
  if (!res.ok) throw await apiError(res, `Failed to queue job (status ${res.status}).`);
  return res.json();
}

/** Fetch all queue items for a resume */
export async function fetchJobQueue(resumeId?: string): Promise<QueueItem[]> {
  const path = resumeId ? `/jobs/queue?resume_id=${encodeURIComponent(resumeId)}` : '/jobs/queue';
  const res = await apiFetch(path);
  if (!res.ok) throw await apiError(res, `Failed to fetch job queue (${res.status})`);
  return res.json();
}

/** The worker is tailoring this item right now; it can be removed once it finishes. */
export class QueueItemInProgressError extends Error {}

/** Delete a specific item from the queue */
export async function deleteQueueItem(itemId: string): Promise<void> {
  const res = await apiDelete(`/jobs/queue/${encodeURIComponent(itemId)}`);
  if (res.status === 409) {
    throw new QueueItemInProgressError('Queue item is being tailored');
  }
  if (!res.ok) throw await apiError(res, `Failed to delete queue item (${res.status})`);
}

/** Put a failed item back in line; it keeps its job, options and place. */
export async function retryQueueItem(itemId: string): Promise<QueueItem> {
  const res = await apiPost(`/jobs/queue/${encodeURIComponent(itemId)}/retry`, {});
  if (!res.ok) throw await apiError(res, `Failed to retry queue item (${res.status})`);
  return res.json();
}

/** Clear one master resume's queue items, optionally only those in one status */
export async function clearQueueItems(resumeId: string, status?: QueueItemStatus): Promise<void> {
  const params = new URLSearchParams({ resume_id: resumeId });
  if (status) params.set('status', status);
  const res = await apiDelete(`/jobs/queue?${params}`);
  if (!res.ok) throw await apiError(res, `Failed to clear queue (${res.status})`);
}

/** Instantly parse job metadata using heuristics without LLM calls */
export async function parseJobMetadata(jobDescription: string): Promise<JobMetadata> {
  const res = await apiPost('/jobs/parse-metadata', {
    job_description: jobDescription,
  });
  if (!res.ok) throw await apiError(res, `Failed to detect job details (${res.status})`);
  return res.json();
}
