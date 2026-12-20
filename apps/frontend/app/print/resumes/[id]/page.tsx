import Resume, { ResumeData } from '@/components/dashboard/resume-component';
import {
  type TemplateType,
  type PageSize,
  type TemplateSettings,
  type SpacingLevel,
  type HeaderFontFamily,
  type BodyFontFamily,
  type AccentColor,
  DEFAULT_TEMPLATE_SETTINGS,
  LINK_STYLES,
  LIST_STYLES,
  PHOTO_SIDES,
  type LinkStyle,
  type ListRow,
  type ListStyle,
  type PhotoSide,
} from '@/lib/types/template-settings';
import { API_BASE } from '@/lib/api/client';
import { translate } from '@/lib/i18n/server';
import { resolveLocale } from '@/lib/i18n/locale';
import { withLocalizedDefaultSections } from '@/lib/utils/section-helpers';
import { runningHeaderCss } from '@/lib/print/running-header';

type PageProps = {
  params: Promise<{ id: string }>;
  searchParams?: Promise<{
    template?: string;
    pageSize?: string;
    marginTop?: string;
    marginBottom?: string;
    marginLeft?: string;
    marginRight?: string;
    sectionSpacing?: string;
    itemSpacing?: string;
    lineHeight?: string;
    fontSize?: string;
    headerScale?: string;
    headerFont?: string;
    bodyFont?: string;
    compactMode?: string;
    showContactIcons?: string;
    accentColor?: string;
    linkStyle?: string;
    listSkills?: string;
    listLanguages?: string;
    listCertifications?: string;
    listAwards?: string;
    photoSide?: string;
    lang?: string;
    contentLang?: string;
    draft?: string;
  }>;
};

/**
 * Parse header font family
 */
function parseHeaderFont(value: string | undefined): HeaderFontFamily {
  if (value === 'serif' || value === 'sans-serif' || value === 'mono') {
    return value;
  }
  return DEFAULT_TEMPLATE_SETTINGS.fontSize.headerFont;
}

/**
 * Parse body font family
 */
function parseBodyFont(value: string | undefined): BodyFontFamily {
  if (value === 'serif' || value === 'sans-serif' || value === 'mono') {
    return value;
  }
  return DEFAULT_TEMPLATE_SETTINGS.fontSize.bodyFont;
}

/**
 * Parse accent color
 */
function parseAccentColor(value: string | undefined): AccentColor {
  if (value === 'blue' || value === 'green' || value === 'orange' || value === 'red') {
    return value;
  }
  return DEFAULT_TEMPLATE_SETTINGS.accentColor;
}

/** Parse the project link style; anything unknown prints as the default. */
function parseLinkStyle(value: string | undefined): LinkStyle {
  return LINK_STYLES.includes(value as LinkStyle)
    ? (value as LinkStyle)
    : DEFAULT_TEMPLATE_SETTINGS.linkStyle;
}

/** Parse the photo's side; anything unknown prints on the default side. */
function parsePhotoSide(value: string | undefined): PhotoSide {
  return PHOTO_SIDES.includes(value as PhotoSide)
    ? (value as PhotoSide)
    : DEFAULT_TEMPLATE_SETTINGS.photoSide;
}

/** Parse one list row's style: pills or commas. */
function parseListStyle(value: string | undefined, row: ListRow): ListStyle {
  return LIST_STYLES.includes(value as ListStyle)
    ? (value as ListStyle)
    : DEFAULT_TEMPLATE_SETTINGS.listStyle[row];
}

/**
 * Parse boolean from string
 */
function parseBoolean(value: string | undefined, defaultValue: boolean): boolean {
  if (value === 'true') return true;
  if (value === 'false') return false;
  return defaultValue;
}

/**
 * The photo of a photo CV, or null. Page-fit drafts render under their source
 * resume's id, so they get its photo too: it changes the header's height and so
 * the page count. A photo that can't load never blocks the PDF.
 */
async function fetchResumePhoto(id: string): Promise<string | null> {
  try {
    const res = await fetch(`${API_BASE}/resumes/${encodeURIComponent(id)}/photo`, {
      cache: 'no-store',
    });
    if (!res.ok) {
      // 404 is a resume that no longer exists; one with no photo answers 200
      // with `photo: null`.
      if (res.status !== 404) {
        console.error('Failed to load resume photo:', { status: res.status });
      }
      return null;
    }
    return ((await res.json()) as { photo: string | null }).photo;
  } catch (error) {
    console.error('Failed to load resume photo:', {
      error: error instanceof Error ? error.message : 'Unknown error',
    });
    return null;
  }
}

async function fetchResumeData(id: string, draftToken?: string): Promise<ResumeData> {
  // A page-fit draft renders under its source resume's id, so a malformed token
  // must fail, not fall back to measuring the saved resume.
  if (draftToken !== undefined && !/^[a-f0-9]{32}$/.test(draftToken)) {
    throw new Error('Malformed page-fit draft token.');
  }
  const url =
    draftToken !== undefined
      ? `${API_BASE}/resumes/render-drafts/${draftToken}`
      : `${API_BASE}/resumes?resume_id=${encodeURIComponent(id)}`;
  const res = await fetch(url, { cache: 'no-store' });
  if (!res.ok) {
    throw new Error(`Failed to load resume (status ${res.status}).`);
  }
  const payload = (await res.json()) as {
    data: { processed_resume?: ResumeData; raw_resume?: { content?: string } };
  };
  if (payload.data.processed_resume) {
    return payload.data.processed_resume;
  }
  if (payload.data.raw_resume?.content) {
    try {
      return JSON.parse(payload.data.raw_resume.content) as ResumeData;
    } catch (error) {
      // Log error for debugging instead of silently failing
      // Note: Avoid logging content preview to prevent PII exposure
      console.error('Failed to parse resume JSON:', {
        resumeId: id,
        error: error instanceof Error ? error.message : 'Unknown error',
        contentLength: payload.data.raw_resume.content.length,
      });
      throw new Error('Failed to parse resume data. The resume content may be corrupted.');
    }
  }
  return {} as ResumeData;
}

/**
 * Parse spacing level from string, clamped to valid range 1-5
 */
function parseSpacingLevel(value: string | undefined, defaultValue: SpacingLevel): SpacingLevel {
  if (!value) return defaultValue;
  const num = Number.parseInt(value, 10);
  if (Number.isNaN(num) || num < 1 || num > 5) return defaultValue;
  return num as SpacingLevel;
}

/**
 * Parse margin value from string, clamped to valid range 5-25
 */
function parseMargin(value: string | undefined, defaultValue: number): number {
  if (!value) return defaultValue;
  const num = Number.parseInt(value, 10);
  if (Number.isNaN(num)) return defaultValue;
  return Math.max(5, Math.min(25, num));
}

/**
 * Validate template type
 */
function parseTemplate(value: string | undefined): TemplateType {
  // Allow-list mirrors TEMPLATE_OPTIONS in lib/types/template-settings.ts — keep in sync.
  if (
    value === 'swiss-single' ||
    value === 'swiss-two-column' ||
    value === 'modern' ||
    value === 'modern-two-column' ||
    value === 'latex' ||
    value === 'clean' ||
    value === 'vivid' ||
    value === 'vivid-single' ||
    value === 'modern-deedy' ||
    value === 'deedy'
  ) {
    return value;
  }
  return 'swiss-single';
}

/**
 * Validate page size
 */
function parsePageSize(value: string | undefined): PageSize {
  if (value === 'A4' || value === 'LETTER') {
    return value;
  }
  return 'A4';
}

export default async function PrintResumePage({ params, searchParams }: PageProps) {
  const resolvedParams = await params;
  const resolvedSearchParams = searchParams ? await searchParams : undefined;
  const draftToken = resolvedSearchParams?.draft;
  let resumeData: ResumeData;
  // Started together: the photo request mustn't wait for the resume. It never
  // rejects, so leaving it unawaited on the error path below is safe.
  const resumeRequest = fetchResumeData(resolvedParams.id, draftToken);
  const photoRequest = fetchResumePhoto(resolvedParams.id);
  try {
    resumeData = await resumeRequest;
  } catch (error) {
    // Render a marker the PDF renderer waits for, so a resume that cannot load
    // (an expired page-fit draft, an unreachable backend) fails fast instead
    // of timing out.
    console.error(draftToken ? 'Failed to load page-fit draft:' : 'Failed to load resume:', {
      error: error instanceof Error ? error.message : 'Unknown error',
    });
    return draftToken ? (
      <div data-print-error="draft-unavailable">Draft unavailable</div>
    ) : (
      <div data-print-error="resume-unavailable">Resume unavailable</div>
    );
  }
  const locale = resolveLocale(resolvedSearchParams?.lang);
  const contentLocale = resolveLocale(resolvedSearchParams?.contentLang ?? locale);
  const t = (key: string, params?: Record<string, string | number>) =>
    translate(locale, key, params);
  const localizedResumeData = withLocalizedDefaultSections(resumeData, t);
  const additionalSectionLabels = {
    technicalSkills: t('resume.additionalLabels.technicalSkills'),
    languages: t('resume.additionalLabels.languages'),
    certifications: t('resume.additionalLabels.certifications'),
    awards: t('resume.additionalLabels.awards'),
  };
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
  const fallbackLabels = {
    name: t('resume.defaults.name'),
  };

  // Parse template settings from query params
  const settings: TemplateSettings = {
    template: parseTemplate(resolvedSearchParams?.template),
    pageSize: parsePageSize(resolvedSearchParams?.pageSize),
    margins: {
      top: parseMargin(resolvedSearchParams?.marginTop, DEFAULT_TEMPLATE_SETTINGS.margins.top),
      bottom: parseMargin(
        resolvedSearchParams?.marginBottom,
        DEFAULT_TEMPLATE_SETTINGS.margins.bottom
      ),
      left: parseMargin(resolvedSearchParams?.marginLeft, DEFAULT_TEMPLATE_SETTINGS.margins.left),
      right: parseMargin(
        resolvedSearchParams?.marginRight,
        DEFAULT_TEMPLATE_SETTINGS.margins.right
      ),
    },
    spacing: {
      section: parseSpacingLevel(
        resolvedSearchParams?.sectionSpacing,
        DEFAULT_TEMPLATE_SETTINGS.spacing.section
      ),
      item: parseSpacingLevel(
        resolvedSearchParams?.itemSpacing,
        DEFAULT_TEMPLATE_SETTINGS.spacing.item
      ),
      lineHeight: parseSpacingLevel(
        resolvedSearchParams?.lineHeight,
        DEFAULT_TEMPLATE_SETTINGS.spacing.lineHeight
      ),
    },
    fontSize: {
      base: parseSpacingLevel(
        resolvedSearchParams?.fontSize,
        DEFAULT_TEMPLATE_SETTINGS.fontSize.base
      ),
      headerScale: parseSpacingLevel(
        resolvedSearchParams?.headerScale,
        DEFAULT_TEMPLATE_SETTINGS.fontSize.headerScale
      ),
      headerFont: parseHeaderFont(resolvedSearchParams?.headerFont),
      bodyFont: parseBodyFont(resolvedSearchParams?.bodyFont),
    },
    compactMode: parseBoolean(
      resolvedSearchParams?.compactMode,
      DEFAULT_TEMPLATE_SETTINGS.compactMode
    ),
    showContactIcons: parseBoolean(
      resolvedSearchParams?.showContactIcons,
      DEFAULT_TEMPLATE_SETTINGS.showContactIcons
    ),
    accentColor: parseAccentColor(resolvedSearchParams?.accentColor),
    linkStyle: parseLinkStyle(resolvedSearchParams?.linkStyle),
    listStyle: {
      skills: parseListStyle(resolvedSearchParams?.listSkills, 'skills'),
      languages: parseListStyle(resolvedSearchParams?.listLanguages, 'languages'),
      certifications: parseListStyle(resolvedSearchParams?.listCertifications, 'certifications'),
      awards: parseListStyle(resolvedSearchParams?.listAwards, 'awards'),
    },
    photoSide: parsePhotoSide(resolvedSearchParams?.photoSide),
  };

  // Note: Margins are applied by Playwright's PDF renderer (not here)
  // This ensures margins appear on EVERY page, not just the first
  // The settings are passed to override CSS variables for spacing/fonts only
  const printSettings: TemplateSettings = {
    ...settings,
    // Zero out margins in CSS since Playwright handles them
    margins: { top: 0, bottom: 0, left: 0, right: 0 },
  };

  return (
    // `lang` also drives Chromium's own font fallback during PDF render, which
    // matters for the CJK faces (L-08).
    <div className="resume-print bg-white" lang={contentLocale}>
      {/* "Name · 2 / 3" on pages 2+; the CSS string is fully escaped. */}
      <style
        dangerouslySetInnerHTML={{
          __html: runningHeaderCss(localizedResumeData.personalInfo?.name),
        }}
      />
      <Resume
        resumeData={localizedResumeData}
        photo={await photoRequest}
        template={settings.template}
        settings={printSettings}
        locale={contentLocale}
        additionalSectionLabels={additionalSectionLabels}
        sectionHeadings={sectionHeadings}
        fallbackLabels={fallbackLabels}
      />
    </div>
  );
}
