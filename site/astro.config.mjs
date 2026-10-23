// @ts-check
import { defineConfig } from 'astro/config';

// На Vercel проверяем, что заданы адреса кабинета и API — иначе кнопки и форма заявки поведут на localhost.
if (process.env.VERCEL) {
  const missing = ['PUBLIC_APP_URL', 'PUBLIC_API_URL'].filter((k) => !process.env[k]);
  if (missing.length) {
    throw new Error(`Не заданы переменные ${missing.join(', ')}. Добавьте их в Vercel → Settings → Environment Variables и пересоберите проект.`);
  }
}

export default defineConfig({
  // Адрес сайта (для canonical/hreflang). В Vercel: PUBLIC_SITE_URL=https://ваш-домен
  site: process.env.PUBLIC_SITE_URL || 'https://lightcv.vercel.app',
  i18n: {
    defaultLocale: 'ru',
    locales: ['ru', 'en'],
    routing: { prefixDefaultLocale: false },
  },
});
