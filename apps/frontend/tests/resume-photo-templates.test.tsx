import { readFileSync } from 'node:fs';
import path from 'node:path';
import { render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import Resume, { type ResumeData } from '@/components/dashboard/resume-component';
import PrintResumePage from '@/app/print/resumes/[id]/page';
import { DEFAULT_TEMPLATE_SETTINGS, TEMPLATE_OPTIONS } from '@/lib/types/template-settings';
import { renderResume } from './support/resume';

/** Every template shows a photo CV's photo in its header, and nothing without one. */

const PHOTO = 'data:image/jpeg;base64,/9j/photo';
const DATA: ResumeData = {
  personalInfo: { name: 'Ada Lovelace', email: 'ada@example.com', title: 'Engineer' },
  summary: 'Analytical engines.',
  workExperience: [],
  education: [],
  personalProjects: [],
  additional: {},
};

const photosIn = (container: HTMLElement) =>
  Array.from(container.querySelectorAll<HTMLImageElement>('img[data-resume-photo]'));

describe.each(TEMPLATE_OPTIONS.map((option) => option.id))('the %s template', (template) => {
  it('shows the photo once, in the header beside the name', async () => {
    const { container, getAllByText } = await renderResume(
      <Resume resumeData={DATA} template={template} photo={PHOTO} />
    );

    const photos = photosIn(container);
    expect(photos).toHaveLength(1);
    expect(photos[0].getAttribute('src')).toBe(PHOTO);
    const header = photos[0].parentElement;
    expect(header).not.toBeNull();
    // The name renders in the same header block as the photo.
    const names = getAllByText(/Ada/);
    expect(names.some((name) => header?.contains(name))).toBe(true);
  });

  it('shows no photo when the resume has none', async () => {
    const { container } = await renderResume(
      <Resume resumeData={DATA} template={template} photo={null} />
    );

    expect(photosIn(container)).toHaveLength(0);
  });
});

describe('the print page', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function respond(photo: { status: number; body?: unknown } | Error) {
    return vi.fn(async (url: string) => {
      if (url.endsWith('/photo')) {
        if (photo instanceof Error) throw photo;
        return { ok: photo.status === 200, status: photo.status, json: async () => photo.body };
      }
      return { ok: true, status: 200, json: async () => ({ data: { processed_resume: DATA } }) };
    });
  }

  async function renderPrint(searchParams: Record<string, string> = {}) {
    const element = await PrintResumePage({
      params: Promise.resolve({ id: 'res-1' }),
      searchParams: Promise.resolve(searchParams),
    });
    return render(element);
  }

  it("puts the resume's photo into the PDF page", async () => {
    vi.stubGlobal('fetch', respond({ status: 200, body: { photo: PHOTO } }));

    const { container } = await renderPrint();

    expect(photosIn(container).map((img) => img.getAttribute('src'))).toEqual([PHOTO]);
  });

  it('prints the photo on the side the PDF URL asks for', async () => {
    vi.stubGlobal('fetch', respond({ status: 200, body: { photo: PHOTO } }));

    const { container } = await renderPrint({ photoSide: 'left' });

    expect(container.querySelector('[data-photo-side]')).toHaveAttribute('data-photo-side', 'left');
  });

  it.each([
    ['answers 500', { status: 500 }],
    ['is unreachable', new TypeError('fetch failed')],
  ] as const)('still prints the resume when the photo request %s', async (_label, photo) => {
    vi.stubGlobal('fetch', respond(photo));
    vi.spyOn(console, 'error').mockImplementation(() => undefined);

    const { container, getAllByText } = await renderPrint();

    expect(photosIn(container)).toHaveLength(0);
    expect(getAllByText(/Ada/).length).toBeGreaterThan(0);
    expect(container.querySelector('[data-print-error]')).toBeNull();
  });
});

/**
 * The photo's side is a setting on the resume root (data-photo-side), and
 * _base.module.css moves the photo and the room beside it, so every template
 * follows it without markup of its own.
 */
describe("the photo's side", () => {
  const css = readFileSync(
    path.join(__dirname, '..', 'components', 'resume', 'styles', '_base.module.css'),
    'utf8'
  );

  it('is the right side unless the settings say left', async () => {
    const { container: byDefault } = await renderResume(<Resume resumeData={DATA} photo={PHOTO} />);
    expect(byDefault.querySelector('[data-photo-side]')).toHaveAttribute(
      'data-photo-side',
      'right'
    );

    const { container: left } = await renderResume(
      <Resume
        resumeData={DATA}
        photo={PHOTO}
        settings={{ ...DEFAULT_TEMPLATE_SETTINGS, photoSide: 'left' }}
      />
    );
    expect(left.querySelector('[data-photo-side]')).toHaveAttribute('data-photo-side', 'left');
  });

  it('moves the photo and the room beside it to the left', () => {
    const rule = (selector: string) => {
      const start = css.indexOf(`${selector} {`);
      expect(start, selector).toBeGreaterThan(-1);
      return css.slice(start, css.indexOf('}', start));
    };
    const side = ".resume-body[data-photo-side='left']";

    expect(rule(`${side} .resume-photo`)).toMatch(/right: auto;[\s\S]*left: 0;/);
    expect(rule(`${side} .resume-photo-header`)).toMatch(
      /padding-inline-start: calc\(var\(--resume-photo-width\) \+ 4mm\);/
    );
    // A header that is not centred gives back the room it kept on the right.
    expect(rule(`${side} .resume-photo-header:not(.resume-photo-header-centered)`)).toMatch(
      /padding-inline-end: 0;/
    );
  });
});
