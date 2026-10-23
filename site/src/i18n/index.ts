import { ru } from './ru';
import { en } from './en';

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

export const dictionaries = { ru: typograph(ru), en };
export type Lang = keyof typeof dictionaries;

export function t(lang: Lang) {
  return dictionaries[lang];
}

/** Ссылка на ту же страницу на другом языке */
export function altHref(lang: Lang) {
  return lang === 'ru' ? '/en/' : '/';
}
