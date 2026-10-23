import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

// В разработке запросы /api и /media проксируются на Django (localhost:8000).
// На Vercel прокси нет, поэтому адрес API обязателен: Settings → Environment Variables → VITE_API_URL.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  if (process.env.VERCEL && !env.VITE_API_URL) {
    throw new Error('Не задан VITE_API_URL (адрес бэкенда, например https://api.lightcv.by). Добавьте его в Vercel → Settings → Environment Variables и пересоберите проект.');
  }
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        '/api': 'http://127.0.0.1:8000',
        '/media': 'http://127.0.0.1:8000',
      },
    },
  };
});
