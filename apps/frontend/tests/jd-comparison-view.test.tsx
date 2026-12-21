import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { JDComparisonView } from '@/components/builder/jd-comparison-view';
import type { ResumeData } from '@/components/dashboard/resume-component';

// Strings a test swaps in for a key; every other key reads as itself (with its params).
const overrides = vi.hoisted(() => new Map<string, string>());
vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      overrides.get(key) ?? (params ? `${key}${JSON.stringify(params)}` : key),
  }),
}));

const resume = {
  summary: 'Built machine learning services in Python at TechCorp.',
  additional: { technicalSkills: ['Docker'] },
} as unknown as ResumeData;

const JD = 'Join TechCorp: Python, Kubernetes, machine learning and Docker using CI/CD.';

/** The score is drawn in dot-matrix and read out as its value; its block carries the band. */
const scoreBlock = (value: string) => screen.getByRole('img', { name: value }).parentElement;

/** The keyword field: a six-stroke mark per matched keyword, a dot per missing one. */
const field = () => {
  const svg = document.querySelector('svg:has(path.stroke-ink)') as SVGElement;
  const strokes = (svg.querySelector('path')?.getAttribute('d') ?? '').match(/M/g) ?? [];
  return { svg, lit: strokes.length / 3, unlit: svg.querySelectorAll('circle').length };
};

describe('JDComparisonView', () => {
  afterEach(() => overrides.clear());

  it("shows the ATS keyword match on the job's saved keywords", () => {
    render(
      <JDComparisonView
        jobDescription={JD}
        resumeData={resume}
        jobKeywords={['Python', 'Kubernetes', 'machine learning']}
        company="TechCorp"
      />
    );
    expect(screen.getByText('builder.jdMatch.stats.jobKeywords{"count":3}')).toBeInTheDocument();
    expect(screen.getByText('builder.jdMatch.stats.matchesFound{"count":2}')).toBeInTheDocument();
    expect(screen.getByText('builder.jdMatch.stats.keywordMatchLabel')).toBeInTheDocument();
    // 66.7 is below the ATS card's 80/60 green band edge, above its red one.
    expect(scoreBlock('66.7%')).toHaveClass('bg-warning', 'text-ink');
    // One mark per keyword: two lit, one not; the counts above say it in words.
    expect(field()).toMatchObject({ lit: 2, unlit: 1 });
    expect(field().svg).toHaveAttribute('aria-hidden', 'true');
    expect(field().svg).toHaveAttribute('viewBox', '0 0 36 12');
    const marks = [...document.querySelectorAll('mark')].map((m) => m.textContent);
    expect(marks).toEqual(['machine learning', 'Python']);
  });

  it('falls back to word overlap without the company name when no keywords are saved', () => {
    render(
      <JDComparisonView
        jobDescription={JD}
        resumeData={resume}
        jobKeywords={null}
        company="TechCorp"
      />
    );
    // python, kubernetes, machine, learning, docker, ci/cd: no "join", "using" or "techcorp".
    expect(
      screen.getByText('builder.jdMatch.stats.keywordsExtracted{"count":6}')
    ).toBeInTheDocument();
    expect(screen.getByText('builder.jdMatch.stats.matchesFound{"count":4}')).toBeInTheDocument();
    expect(screen.getByText('builder.jdMatch.stats.wordOverlapLabel')).toBeInTheDocument();
    expect(scoreBlock('66.7%')).toHaveClass('bg-success', 'text-white');
    expect(field()).toMatchObject({ lit: 4, unlit: 2 });
  });

  it('puts a score below the bands on a red block, and drops the colon from its label', () => {
    render(
      <JDComparisonView
        jobDescription={JD}
        resumeData={resume}
        jobKeywords={['Kubernetes', 'Rust', 'Go', 'Python']}
        company="TechCorp"
      />
    );
    expect(scoreBlock('25.0%')).toHaveClass('bg-destructive', 'text-white');
    cleanup();

    overrides.set('builder.jdMatch.stats.keywordMatchLabel', '关键词匹配率：');
    render(<JDComparisonView jobDescription={JD} resumeData={resume} jobKeywords={['Python']} />);
    expect(screen.getByText('关键词匹配率')).toBeInTheDocument();
  });
});

it('bounds the decorative field without truncating the word-overlap counts', () => {
  const posting = Array.from({ length: 950 }, (_, i) => 'keyword' + i).join(' ');
  render(<JDComparisonView jobDescription={posting} resumeData={resume} jobKeywords={null} />);
  expect(
    screen.getByText('builder.jdMatch.stats.keywordsExtracted{"count":950}')
  ).toBeInTheDocument();
  expect(field().svg).toHaveAttribute('viewBox', '0 0 228 48');
  expect(field().svg).toHaveClass('h-auto', 'max-w-full');
  expect(field().svg).toHaveAttribute('width', '228');
  expect(field().svg).toHaveAttribute('height', '48');
  expect(field().unlit).toBeLessThanOrEqual(76);
});
