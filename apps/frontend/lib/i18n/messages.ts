import type { Locale } from '@/i18n/config';

import en from '@/messages/en.json';
import es from '@/messages/es.json';
import zh from '@/messages/zh.json';
import ja from '@/messages/ja.json';
import pt from '@/messages/pt-BR.json';
import fr from '@/messages/fr.json';
import ko from '@/messages/ko.json';
import ar from '@/messages/ar.json';

export type Messages = typeof en;

const allMessages: Record<Locale, Messages> = {
  en,
  es,
  zh,
  ja,
  pt,
  fr,
  ko,
  ar,
};

export function getMessages(locale: Locale): Messages {
  return allMessages[locale] || allMessages.en;
}
