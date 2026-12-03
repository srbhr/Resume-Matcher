import { describe, expect, it, vi } from 'vitest';
import Resume, { type ResumeData, type SectionMeta } from '@/components/dashboard/resume-component';
import { previewSectionAt, sectionIdForTitle } from '@/lib/builder/preview-section';
import { translate } from '@/lib/i18n/server';
import { TEMPLATE_OPTIONS, type TemplateType } from '@/lib/types/template-settings';
import { renderResume } from './support/resume';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (k: string) => k }) }));

const t = (key: string) => translate('en', key);

// The headings the builder's preview passes its templates (paginated-preview.tsx).
const sectionHeadings = {
  summary: t('resume.sections.summary'),
  experience: t('resume.sections.experience'),
  education: t('resume.sections.education'),
  projects: t('resume.sections.projects'),
  certifications: t('resume.sections.certifications'),
  skills: t('resume.sections.skillsOnly'),
  languages: t('resume.sections.languages'),
  awards: t('resume.sections.awards'),
  links: t('resume.sections.links'),
  earlierExperience: t('resume.sections.earlierExperience'),
};

const meta = (id: string, order: number, patch: Partial<SectionMeta> = {}): SectionMeta => ({
  id,
  key: id,
  displayName: id,
  sectionType: 'itemList',
  isDefault: !id.startsWith('custom_'),
  isVisible: true,
  order,
  ...patch,
});

const data: ResumeData = {
  personalInfo: {
    name: 'Sarah Chen',
    email: 'sarah@example.com',
    website: 'sarah.dev',
    linkedin: 'linkedin.com/in/sarah',
    github: 'github.com/sarah',
  },
  summary: 'Builds retrieval pipelines.',
  workExperience: [
    { id: 1, title: 'Staff Engineer', company: 'Fernway', years: '2020 - 2023', description: [] },
    { id: 2, title: 'Intern', company: 'Contoso', years: '2010', description: [], condensed: true },
  ],
  education: [{ id: 1, institution: 'Uni Berlin', degree: 'BSc Physics', years: '2012 - 2016' }],
  personalProjects: [{ id: 1, name: 'promptdiff', description: ['A prompt test runner.'] }],
  additional: {
    technicalSkills: ['Python', 'Go'],
    languages: ['German'],
    certificationsTraining: ['AWS Architect'],
    awards: ['Turing Prize'],
  },
  sectionMeta: [
    meta('personalInfo', 0, { sectionType: 'personalInfo', displayName: 'Personal Info' }),
    meta('summary', 1, { sectionType: 'text', displayName: 'Summary' }),
    meta('workExperience', 2, { displayName: 'Experience' }),
    meta('education', 3, { displayName: 'Education' }),
    meta('personalProjects', 4, { displayName: 'Projects' }),
    meta('additional', 5, { sectionType: 'stringList', displayName: 'Skills & Awards' }),
    meta('custom_1', 6, { displayName: 'Volunteering' }),
  ],
  customSections: {
    custom_1: {
      sectionType: 'itemList',
      items: [{ id: 1, title: 'Mentor', subtitle: 'Code Club', years: '2021', description: [] }],
    },
  },
};

/** The innermost element whose text includes `text`: where a click on those words lands. */
function textAt(container: HTMLElement, text: string): Element {
  const all = [...container.querySelectorAll('*')].filter((el) => el.textContent?.includes(text));
  const innermost = all.find((el) => ![...el.children].some((child) => all.includes(child)));
  if (!innermost) throw new Error(`"${text}" is not in the preview`);
  return innermost;
}

const renderTemplate = (template: TemplateType) =>
  renderResume(<Resume resumeData={data} template={template} sectionHeadings={sectionHeadings} />);

describe.each(TEMPLATE_OPTIONS.map((option) => option.id))(
  'a click in the %s preview',
  (template) => {
    it.each([
      ['Builds retrieval pipelines.', 'summary'],
      ['Fernway', 'workExperience'],
      ['Contoso', 'workExperience'],
      ['Uni Berlin', 'education'],
      ['promptdiff', 'personalProjects'],
      ['Code Club', 'custom_1'],
      ['Python', 'additional'],
      ['German', 'additional'],
      ['AWS Architect', 'additional'],
      ['Turing Prize', 'additional'],
      ['Experience', 'workExperience'],
    ])('on "%s" opens %s', async (text, id) => {
      const { container } = await renderTemplate(template);
      expect(previewSectionAt(textAt(container, text), data, t)).toBe(id);
    });

    it('on any section opens one, and Links opens the contact details', async () => {
      const { container } = await renderTemplate(template);
      const sections = [...container.querySelectorAll('[data-resume-section]')];
      const opened = sections.map((section) => [
        section.querySelector('[data-resume-section-title]')?.textContent,
        previewSectionAt(section, data, t),
      ]);
      expect(opened.filter(([, id]) => id === null)).toEqual([]);
      for (const [title, id] of opened) if (title === 'Links') expect(id).toBe('personalInfo');
    });

    it('on the name in the header opens nothing', async () => {
      const { container } = await renderTemplate(template);
      expect(previewSectionAt(textAt(container, 'Sarah Chen'), data, t)).toBeNull();
    });
  }
);

describe('sectionIdForTitle', () => {
  it('matches across case and spacing', () => {
    expect(sectionIdForTitle('  EXPERIENCE ', data, t)).toBe('workExperience');
  });

  it('names nothing when two shown sections share the title', () => {
    const twice: ResumeData = {
      ...data,
      sectionMeta: [...data.sectionMeta!, meta('custom_2', 7, { displayName: 'Experience' })],
    };
    expect(sectionIdForTitle('Experience', twice, t)).toBeNull();
  });

  it('ignores a hidden section of the same name', () => {
    const hidden: ResumeData = {
      ...data,
      sectionMeta: [
        ...data.sectionMeta!,
        meta('custom_2', 7, { displayName: 'Experience', isVisible: false }),
      ],
    };
    expect(sectionIdForTitle('Experience', hidden, t)).toBe('workExperience');
  });

  it('names nothing when a section is called what a part heading says', () => {
    const awards: ResumeData = {
      ...data,
      sectionMeta: [...data.sectionMeta!, meta('custom_2', 7, { displayName: 'Awards' })],
    };
    expect(sectionIdForTitle('Awards', awards, t)).toBeNull();
  });
});
