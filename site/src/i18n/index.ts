import { ru } from './ru';
import { en } from './en';
import { id } from './id';

/**
 * Русская типографика: неразрывный пробел перед тире
 * и после коротких предлогов/союзов, чтобы они не висели в конце строки.
 */
function typograph<T>(value: T): T {
  if (typeof value === 'string') {
    return value
      .replace(/ — /g, ' — ')
      .replace(/(^|[\s«(])([вксуояиаВКСУОЯИА]|на|по|не|за|от|до|из|без|для|и|в|с|о|к|у|а|Не|На|По|За|От|До|Из|Без|Для) /g, '$1$2 ') as T;
  }
  if (Array.isArray(value)) return value.map(typograph) as T;
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, typograph(v)])) as T;
  }
  return value;
}

export const dictionaries = { ru: typograph(ru), en, id };
export type Lang = keyof typeof dictionaries;

export function t(lang: Lang) {
  return dictionaries[lang];
}

/** Языки сайта: код, адрес главной, подписи для переключателя */
export const LANGS: { code: Lang; href: string; short: string; name: string; label: string }[] = [
  { code: 'ru', href: '/', short: 'RU', name: 'Русский', label: 'Русский' },
  { code: 'en', href: '/en/', short: 'EN', name: 'English', label: 'English' },
  { code: 'id', href: '/id/', short: 'ID', name: 'Bahasa Indonesia', label: 'Indonesia' },
];

/** Главная страница на языке lang */
export function homeHref(lang: Lang) {
  return LANGS.find((l) => l.code === lang)?.href ?? '/';
}

/** Ссылка на ту же страницу на другом языке */
export function altHref(lang: Lang) {
  return lang === 'ru' ? '/en/' : '/';
}
