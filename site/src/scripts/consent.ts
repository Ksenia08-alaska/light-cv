/**
 * Cookie-баннер, аналитика посещений и метки рассылок.
 * - Выбор хранится в localStorage (lcv.consent = all | essential).
 * - Статистика (Vercel Web Analytics) подключается только после «Принять».
 * - Метки utm_* и ref из ссылки сохраняются (первое касание) и передаются в кабинет при регистрации.
 */
const KEY = 'lcv.consent';
const UTM_KEY = 'lcv.utm';
const UTM = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term', 'ref'];

const get = (k: string) => {
  try {
    return localStorage.getItem(k);
  } catch {
    return null;
  }
};
const set = (k: string, v: string) => {
  try {
    localStorage.setItem(k, v);
  } catch {
    /* приватный режим — просто не запоминаем */
  }
};

function loadAnalytics() {
  if ((window as any).__lcvVa || !/vercel\.app$|lightcv/.test(location.hostname)) return;
  (window as any).__lcvVa = true;
  (window as any).va = (window as any).va || function (...a: unknown[]) {
    ((window as any).vaq = (window as any).vaq || []).push(a);
  };
  const s = document.createElement('script');
  s.defer = true;
  s.src = '/_vercel/insights/script.js';
  document.head.appendChild(s);
}

function captureUtm(): Record<string, string> {
  const q = new URLSearchParams(location.search);
  const found: Record<string, string> = {};
  UTM.forEach((k) => {
    const v = q.get(k);
    if (v) found[k] = v.slice(0, 120);
  });
  if (Object.keys(found).length) {
    found.landing = location.pathname;
    found.at = new Date().toISOString().slice(0, 10);
    if (!get(UTM_KEY)) set(UTM_KEY, JSON.stringify(found));
    return found;
  }
  try {
    return JSON.parse(get(UTM_KEY) || '{}');
  } catch {
    return {};
  }
}

function decorateAppLinks(utm: Record<string, string>) {
  const keys = Object.keys(utm).filter((k) => UTM.includes(k));
  const html = document.documentElement.lang;
  const lang = html === 'en' || html === 'id' ? html : 'ru';
  document.querySelectorAll<HTMLAnchorElement>('a[href*="/signup"], a[href*="/login"]').forEach((a) => {
    try {
      const u = new URL(a.href);
      u.searchParams.set('lang', lang); // кабинет откроется на языке сайта
      keys.forEach((k) => u.searchParams.set(k, utm[k]));
      a.href = u.toString();
    } catch {
      /* относительная или битая ссылка — пропускаем */
    }
  });
}

export function initConsent() {
  decorateAppLinks(captureUtm());
  const banner = document.querySelector<HTMLElement>('[data-cookie]');
  const choice = get(KEY);
  if (choice === 'all') loadAnalytics();
  if (!banner || choice) return;
  // показываем после заставки, чтобы не перекрывать первый экран
  window.setTimeout(() => (banner.hidden = false), 4500);
  banner.querySelectorAll<HTMLButtonElement>('[data-cookie-choice]').forEach((b) =>
    b.addEventListener('click', () => {
      const v = b.dataset.cookieChoice || 'essential';
      set(KEY, v);
      banner.hidden = true;
      if (v === 'all') loadAnalytics();
    }),
  );
}
