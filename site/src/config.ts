// Адреса приложения и API. Задаются переменными окружения PUBLIC_APP_URL и PUBLIC_API_URL (в Vercel — Settings → Environment Variables).
export const APP_URL = (import.meta.env.PUBLIC_APP_URL || 'http://localhost:5173').replace(/\/$/, '');
export const API_URL = (import.meta.env.PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '');
// Telegram для связи (ник без @). Можно переопределить переменной PUBLIC_TELEGRAM.
export const TELEGRAM = (import.meta.env.PUBLIC_TELEGRAM || 'ISMAIL778899').replace(/^@/, '');
export const TELEGRAM_URL = `https://t.me/${TELEGRAM}`;
