import { useEffect, useState } from 'react';
import { fetchJobDescription } from '@/lib/api/resume';
import { useAgentRefresh } from '@/hooks/use-agent-refresh';

export type JobContextStatus = 'idle' | 'loading' | 'available' | 'missing';

/** What was loaded, and for which resume. `job` is null when it has none to show. */
interface LoadedJob {
  resumeId: string;
  job: {
    description: string;
    // The job's saved keywords (null when it has none) and company, for JD Match.
    keywords: string[] | null;
    company: string | null;
    forcedKeywords: string[];
  } | null;
}

const NO_KEYWORDS: string[] = [];

/**
 * The job a tailored resume was made for: its description, saved keywords,
 * company and forced keywords. Loaded when the resume is tailored; in agent
 * mode it picks up keywords the agent adds while the page is open.
 */
export function useJobContext(
  resumeId: string | null,
  isTailoredResume: boolean,
  agentMode: boolean
) {
  const [loaded, setLoaded] = useState<LoadedJob | null>(null);

  // Fetch job description when we have a tailored resume
  useEffect(() => {
    if (!isTailoredResume || !resumeId) return;
    let cancelled = false;
    fetchJobDescription(resumeId).then(
      (data) => {
        if (cancelled) return;
        setLoaded({
          resumeId,
          job: {
            description: data.content,
            keywords: data.keywords,
            company: data.company,
            forcedKeywords: data.forced_keywords ?? NO_KEYWORDS,
          },
        });
      },
      (err: unknown) => {
        // JD might not be available for older resumes
        if (cancelled) return;
        console.warn('Could not fetch job description:', err);
        setLoaded({ resumeId, job: null });
      }
    );
    return () => {
      cancelled = true;
    };
  }, [isTailoredResume, resumeId]);

  // Read by the resume it was loaded for, so another resume's job is never
  // shown for this one, not even for the render before the effect runs.
  const current = isTailoredResume && resumeId && loaded?.resumeId === resumeId ? loaded : null;
  const job = current?.job ?? null;
  const jobContextStatus: JobContextStatus =
    !isTailoredResume || !resumeId ? 'idle' : !current ? 'loading' : job ? 'available' : 'missing';
  const jobKeywords = job?.keywords ?? null;

  // The agent can add keywords to this resume's job (set_job_keywords) while the page is open.
  useAgentRefresh(
    agentMode && jobContextStatus === 'available' && jobKeywords === null,
    async () => {
      if (!resumeId) return;
      const data = await fetchJobDescription(resumeId);
      if (!data.keywords) return;
      setLoaded((prev) =>
        prev?.resumeId === resumeId && prev.job
          ? { ...prev, job: { ...prev.job, keywords: data.keywords, company: data.company } }
          : prev
      );
    }
  );

  return {
    jobDescription: job?.description ?? null,
    jobKeywords,
    jobCompany: job?.company ?? null,
    jobForcedKeywords: job?.forcedKeywords ?? NO_KEYWORDS,
    jobContextStatus,
  };
}
