/**
 * Мониторинг ошибок кабинета (Sentry). Включается переменной VITE_SENTRY_DSN в Vercel.
 * Персональные данные не уходят: без IP и пользователя, токены из ссылок анкет и опросов вырезаются,
 * тексты полей и ответов не записываются.
 */
import * as Sentry from '@sentry/react';

const DSN = (import.meta.env.VITE_SENTRY_DSN as string | undefined)?.trim();
const TOKEN_PATH = /\/(c|p|me|a|s|invite|verify|reset|exports)\/(?!:token)[^/?#]+/g;
const clean = (url?: string) => (url || '').replace(TOKEN_PATH, '/$1/:token').split('?')[0];

export function initMonitoring() {
  if (!DSN) return;
  Sentry.init({
    dsn: DSN,
    environment: import.meta.env.MODE === 'production' ? 'production' : 'development',
    sendDefaultPii: false,
    tracesSampleRate: 0,
    // ошибки браузерных расширений и обрывы сети — не наши, не шумим
    ignoreErrors: ['ResizeObserver loop', 'Failed to fetch', 'NetworkError', 'Load failed', 'AbortError'],
    denyUrls: [/extensions\//i, /^chrome:\/\//i, /^moz-extension:\/\//i],
    beforeSend(event) {
      delete event.user;
      if (event.request) {
        event.request.url = clean(event.request.url);
        delete event.request.cookies;
        delete event.request.query_string;
        delete event.request.data;
      }
      return event;
    },
    beforeBreadcrumb(crumb) {
      if (crumb.category === 'ui.input') return null; // не записываем, что человек печатает
      if (crumb.data && typeof crumb.data.url === 'string') crumb.data.url = clean(crumb.data.url);
      if (crumb.data && typeof crumb.data.to === 'string') crumb.data.to = clean(crumb.data.to);
      if (crumb.data && typeof crumb.data.from === 'string') crumb.data.from = clean(crumb.data.from);
      return crumb;
    },
  });
}

export function reportError(err: unknown, context?: Record<string, unknown>) {
  if (DSN) Sentry.captureException(err, context ? { extra: context } : undefined);
}

export { Sentry };
