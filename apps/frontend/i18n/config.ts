/**
 * Internationalization configuration
 */

export const locales = ['en', 'es', 'zh', 'ja', 'pt', 'fr', 'ko', 'ar', 'tr'] as const;
export type Locale = (typeof locales)[number];

export const defaultLocale: Locale = 'en';

export const localeNames: Record<Locale, string> = {
  en: 'English',
  es: 'Español',
  zh: '中文',
  ja: '日本語',
  pt: 'Português',
  fr: 'Français',
  ko: '한국어',
  ar: 'العربية',
  tr: 'Türkçe',
};

/** The direction a locale's interface reads in. */
export const directionOf = (locale: Locale): 'rtl' | 'ltr' => (locale === 'ar' ? 'rtl' : 'ltr');
