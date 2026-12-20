'use client';

import { useMemo } from 'react';
import { type ResumeData } from '@/components/dashboard/resume-component';
import {
  calculateMatchStats,
  extractKeywords,
  resumeKeywordText,
} from '@/lib/utils/keyword-matcher';
import { JDDisplay } from './jd-display';
import { HighlightedResumeView } from './highlighted-resume-view';
import { DotMatrix } from '@/components/ui/dot-matrix';
import { useTranslations } from '@/lib/i18n';
import { cn } from '@/lib/utils';

interface JDComparisonViewProps {
  jobDescription: string;
  resumeData: ResumeData;
  /** The job's saved keywords, the ones the ATS score counts; null when it has none. */
  jobKeywords: string[] | null;
  /** Hiring company, left out of the fallback word list. */
  company?: string | null;
  /** Keywords the user forced in; highlighted in blue. */
  forcedKeywords?: string[];
}

/** The score's block takes its band's colour: red below, orange between, green above. */
const BAND_BLOCK = {
  low: 'bg-destructive text-white',
  mid: 'bg-warning text-ink',
  high: 'bg-success text-white',
} as const;

const FIELD_COLUMNS = 19;
const FIELD_PITCH = 12;
const MAX_MARKS = FIELD_COLUMNS * 4;
const SPOKE = 4.2;
// Three strokes through the centre, at 90°, 30° and -30°: a six-point mark.
const SPOKES = [Math.PI / 2, Math.PI / 6, -Math.PI / 6].map((a) => [
  SPOKE * Math.cos(a),
  SPOKE * Math.sin(a),
]);

/**
 * For long postings show the proportion matched in four rows. The text above
 * always gives exact counts, even when there are hundreds of candidate words.
 */
function KeywordField({ total, matched }: { total: number; matched: number }) {
  if (total === 0) return null;
  const marks = Math.min(total, MAX_MARKS);
  const width = Math.min(marks, FIELD_COLUMNS) * FIELD_PITCH;
  const height = Math.ceil(marks / FIELD_COLUMNS) * FIELD_PITCH;
  const lit = Math.round((marks * matched) / total);
  const centre = (i: number) => [
    (i % FIELD_COLUMNS) * FIELD_PITCH + FIELD_PITCH / 2,
    Math.floor(i / FIELD_COLUMNS) * FIELD_PITCH + FIELD_PITCH / 2,
  ];
  let spokes = '';
  const dots: [number, number][] = [];
  for (let i = 0; i < marks; i++) {
    const [x, y] = centre(i);
    if (i < lit) {
      for (const [dx, dy] of SPOKES) {
        spokes += `M${(x + dx).toFixed(1)} ${(y + dy).toFixed(1)}L${(x - dx).toFixed(1)} ${(y - dy).toFixed(1)}`;
      }
    } else {
      dots.push([x, y]);
    }
  }
  return (
    <svg
      aria-hidden="true"
      className="h-auto max-w-full"
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
    >
      <path d={spokes} strokeWidth="1.5" className="stroke-ink" />
      {dots.map(([x, y]) => (
        <circle key={`${x},${y}`} cx={x} cy={y} r="1.4" className="fill-key-edge" />
      ))}
    </svg>
  );
}

/**
 * Split view comparing job description with resume.
 * Left: JD (read-only)
 * Right: Resume with matching keywords highlighted
 *
 * With saved job keywords the match is the ATS score's keyword match, live on the
 * unsaved draft. Without them it falls back to word overlap with the posting.
 */
export function JDComparisonView({
  jobDescription,
  resumeData,
  jobKeywords,
  company,
  forcedKeywords,
}: JDComparisonViewProps) {
  const { t } = useTranslations();

  const keywords = useMemo(
    () => jobKeywords ?? [...extractKeywords(jobDescription, company ?? '')],
    [jobKeywords, jobDescription, company]
  );
  const resumeText = useMemo(() => resumeKeywordText(resumeData), [resumeData]);
  const stats = useMemo(() => calculateMatchStats(resumeText, keywords), [resumeText, keywords]);

  // Keyword match uses the ATS card's bands; word overlap runs lower, so it keeps its own.
  const [high, mid] = jobKeywords ? [80, 60] : [50, 30];
  const band =
    stats.matchPercentage >= high ? 'high' : stats.matchPercentage >= mid ? 'mid' : 'low';
  const label = jobKeywords
    ? t('builder.jdMatch.stats.keywordMatchLabel')
    : t('builder.jdMatch.stats.wordOverlapLabel');

  return (
    <div className="@container flex h-full min-w-0 flex-col">
      {/* Stats: matched keywords and the score on a
          block in its band's colour. */}
      <div className="grid max-h-1/2 shrink-0 overflow-y-auto border-b border-ink bg-white @2xl:grid-cols-[17rem_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-3 px-4 py-3">
          <div className="flex flex-wrap justify-between gap-x-4 gap-y-1 font-mono text-xs uppercase tracking-wider tabular-nums">
            <span className="text-steel">
              {jobKeywords
                ? t('builder.jdMatch.stats.jobKeywords', { count: stats.totalKeywords })
                : t('builder.jdMatch.stats.keywordsExtracted', { count: stats.totalKeywords })}
            </span>
            <span className="text-ink">
              {t('builder.jdMatch.stats.matchesFound', { count: stats.matchCount })}
            </span>
          </div>
          <KeywordField total={stats.totalKeywords} matched={stats.matchCount} />
        </div>
        <div
          className={cn(
            'flex min-h-28 min-w-0 flex-wrap items-center justify-between gap-4 border-t border-ink px-6 py-4 @2xl:border-t-0 @2xl:border-s',
            BAND_BLOCK[band]
          )}
        >
          {/* The label ends in a colon in every language; on the block it stands alone. */}
          <span className="min-w-0 font-mono text-xs font-bold uppercase tracking-wider wrap-anywhere">
            {label.replace(/\s*[:：]\s*$/, '')}
          </span>
          <DotMatrix value={`${stats.matchPercentage.toFixed(1)}%`} dot={5.2} gap={2.2} />
        </div>
      </div>

      {/* Split View */}
      <div className="flex-1 grid grid-cols-2 min-h-0">
        {/* Left: JD */}
        <div className="border-e border-paper overflow-hidden">
          <JDDisplay content={jobDescription} />
        </div>

        {/* Right: Resume with highlights */}
        <div className="overflow-hidden">
          <HighlightedResumeView
            resumeData={resumeData}
            keywords={keywords}
            forcedKeywords={forcedKeywords}
          />
        </div>
      </div>
    </div>
  );
}
