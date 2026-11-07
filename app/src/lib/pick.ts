import type { Lang } from './i18n';

/** Текст на языке интерфейса из объекта {ru, en, id}; нет индонезийского — английский, затем русский. */
export function pick(o: any, lang: Lang): string {
  if (!o) return '';
  if (typeof o === 'string') return o;
  return o[lang] || (lang === 'id' ? o.en : '') || o.en || o.ru || '';
}

/** Из пары [ru, en] и необязательного индонезийского. */
export function tri(ru: string, en: string, id: string | undefined, lang: Lang): string {
  return lang === 'ru' ? ru : lang === 'id' ? id || en : en;
}
