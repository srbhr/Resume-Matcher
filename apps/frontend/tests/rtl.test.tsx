import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { render } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import Resume, { type ResumeData } from '@/components/dashboard/resume-component';
import { CoverLetterPreview } from '@/components/builder/cover-letter-preview';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { ArrowLeft } from '@/components/ui/icons/arrow-left';
import { ArrowRight } from '@/components/ui/icons/arrow-right';
import { CaretDown } from '@/components/ui/icons/caret-down';
import { CaretLeft } from '@/components/ui/icons/caret-left';
import { CaretRight } from '@/components/ui/icons/caret-right';
import { renderResume } from './support/resume';

/** An Arabic interface reads right to left; the resume and the letter it prints do not. */

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({ t: (key: string) => key, locale: 'ar' }),
}));

const hardware = fs.readFileSync(
  path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../app/(default)/css/hardware.css'),
  'utf8'
);
/** The body of the rule whose whole selector is `selector`, not one it shares with others. */
const rule = (selector: string) => {
  const lines = hardware.split('\n');
  const at = lines.findIndex(
    (line, i) => line.trim() === `${selector} {` && !lines[i - 1]?.trim().endsWith(',')
  );
  if (at < 0) throw new Error(`${selector} must be a rule of its own in hardware.css`);
  const body = lines.slice(at + 1);
  return body
    .slice(
      0,
      body.findIndex((line) => line.trim() === '}')
    )
    .join('\n');
};

const DATA: ResumeData = {
  personalInfo: { name: 'Ada Lovelace', email: 'ada@example.com' },
  summary: 'Analytical engines.',
  workExperience: [],
  education: [],
  personalProjects: [],
  additional: {},
};

describe('right to left', () => {
  it('keeps the resume sheet left to right, as its PDF prints', async () => {
    const { container } = await renderResume(
      <div dir="rtl">
        <Resume resumeData={DATA} />
      </div>
    );

    expect(container.querySelector('[data-photo-side]')).toHaveAttribute('dir', 'ltr');
  });

  it('keeps the cover letter left to right, as its PDF prints', () => {
    const { container } = render(
      <div dir="rtl">
        <CoverLetterPreview content="Dear team," personalInfo={{ name: 'Ada Lovelace' }} />
      </div>
    );

    expect(container.querySelector('div[dir="rtl"] > div')).toHaveAttribute('dir', 'ltr');
  });

  it("lays out each line of a text field in its own direction, and an empty one in the page's", () => {
    // dir="auto" would read an empty field as left to right and push an Arabic placeholder left.
    const { getByRole } = render(
      <>
        <Input aria-label="name" />
        <Textarea aria-label="notes" />
      </>
    );

    for (const name of ['name', 'notes']) {
      const field = getByRole('textbox', { name });
      expect(field).toHaveClass('[unicode-bidi:plaintext]');
      expect(field).not.toHaveAttribute('dir');
    }
  });

  it('flips the icons that point along the line, and no others', () => {
    const { container } = render(
      <>
        <ArrowLeft />
        <ArrowRight />
        <CaretLeft />
        <CaretRight />
        <CaretDown />
      </>
    );
    const flips = Array.from(container.querySelectorAll('svg')).map((svg) =>
      svg.hasAttribute('data-rtl-mirror')
    );

    expect(flips).toEqual([true, true, true, true, false]);
    expect(rule('[data-rtl-mirror]:dir(rtl)')).toMatch(/scale:\s*-1 1;/);
  });

  it('moves a switch that is on toward the start of the line', () => {
    expect(rule('.switch-knob')).toMatch(/inset-inline-start:\s*2px;/);
    expect(rule(".switch[aria-checked='true']:dir(rtl) .switch-knob")).toMatch(
      /translateX\(-38px\)/
    );
  });

  it('sets key-row dividers and bracket captions by the start and end of the line', () => {
    expect(rule('.key-row > * + *')).toMatch(/border-inline-start:/);
    expect(rule('.bracket-label')).toMatch(/inset-inline-start:/);
    expect(rule('.bracket-aside')).toMatch(/inset-inline-end:/);
  });
});
