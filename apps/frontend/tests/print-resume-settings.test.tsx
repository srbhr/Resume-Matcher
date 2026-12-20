import { afterEach, describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/react';
import type { TemplateSettings } from '@/lib/types/template-settings';
import { DEFAULT_TEMPLATE_SETTINGS } from '@/lib/types/template-settings';

const received: { settings?: TemplateSettings; locale?: string; heading?: string } = {};

vi.mock('@/components/dashboard/resume-component', () => ({
  default: (props: {
    settings: TemplateSettings;
    locale: string;
    sectionHeadings: { experience: string };
  }) => {
    received.settings = props.settings;
    received.locale = props.locale;
    received.heading = props.sectionHeadings.experience;
    return <div data-testid="resume" />;
  },
}));

import PrintResumePage from '@/app/print/resumes/[id]/page';

async function renderWith(searchParams: Record<string, string>) {
  const element = await PrintResumePage({
    params: Promise.resolve({ id: 'resume-1' }),
    searchParams: Promise.resolve(searchParams),
  });
  return render(element);
}

describe('print route template settings from the query string', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    received.settings = undefined;
  });

  it('keeps valid spacing levels and falls back for invalid ones', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ data: { processed_resume: { personalInfo: { name: 'Jane' } } } }),
      })
    );

    await renderWith({ sectionSpacing: '4', itemSpacing: 'abc', lineHeight: '9', fontSize: '1' });

    expect(received.settings?.spacing.section).toBe(4);
    expect(received.settings?.spacing.item).toBe(DEFAULT_TEMPLATE_SETTINGS.spacing.item);
    expect(received.settings?.spacing.lineHeight).toBe(
      DEFAULT_TEMPLATE_SETTINGS.spacing.lineHeight
    );
    expect(received.settings?.fontSize.base).toBe(1);
    // Margins go to Playwright, so the rendered sheet always gets zero.
    expect(received.settings?.margins).toEqual({ top: 0, bottom: 0, left: 0, right: 0 });
  });

  it('reads the link style and each list row, falling back for unknown values', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ data: { processed_resume: { personalInfo: { name: 'Jane' } } } }),
      })
    );

    await renderWith({
      linkStyle: 'text',
      listSkills: 'comma',
      listLanguages: 'bullets',
      listCertifications: 'comma',
      listAwards: 'comma',
    });

    expect(received.settings?.linkStyle).toBe('text');
    // Each row is read from its own parameter; an unknown value falls back to pills.
    expect(received.settings?.listStyle).toEqual({
      skills: 'comma',
      languages: 'pills',
      certifications: 'comma',
      awards: 'comma',
    });
  });

  it.each([
    ['left', 'left'],
    ['right', 'right'],
    ['top', 'right'],
    [undefined, 'right'],
  ])('reads photoSide=%s as the %s side', async (value, side) => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ data: { processed_resume: { personalInfo: { name: 'Jane' } } } }),
      })
    );

    await renderWith(value === undefined ? {} : { photoSide: value });

    expect(received.settings?.photoSide).toBe(side);
  });

  it('prints links as chips and lists as pills when the query says nothing', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ data: { processed_resume: { personalInfo: { name: 'Jane' } } } }),
      })
    );

    await renderWith({ linkStyle: 'badge' });

    expect(received.settings?.linkStyle).toBe('chip');
    expect(received.settings?.listStyle).toEqual(DEFAULT_TEMPLATE_SETTINGS.listStyle);
  });
});

it('prints Arabic content using its own fonts with English section labels', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ data: { processed_resume: { personalInfo: { name: 'سارة' } } } }),
    })
  );
  try {
    const view = await renderWith({ lang: 'en', contentLang: 'ar' });
    expect(received.locale).toBe('ar');
    expect(view.container.querySelector('.resume-print')).toHaveAttribute('lang', 'ar');
    expect(received.heading).toMatch(/experience/i);
  } finally {
    vi.unstubAllGlobals();
  }
});
