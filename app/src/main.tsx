import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import App from './App';
import { I18nProvider } from './lib/i18n';
import { AuthProvider } from './lib/auth';
import { ToastProvider } from './components/ui';
import './styles.css';
import { initMonitoring, reportError, Sentry } from './lib/monitoring';
import { initScrollHints } from './lib/scrollHints';
import { ApiError } from './lib/api';
import { CrashScreen } from './components/CrashScreen';

initMonitoring();

// В Sentry уходят только настоящие сбои: ошибки сервера (5xx) и ошибки в коде страницы.
// Обычные ответы вроде «неверный пароль» или «нет доступа» (4xx) и обрывы сети не отправляем.
const report = (err: unknown, where: string) => {
  if (err instanceof ApiError) {
    if (err.status >= 500) reportError(err, { where, status: err.status });
    return;
  }
  reportError(err, { where });
};

const qc = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
  queryCache: new QueryCache({ onError: (e, q) => report(e, `query:${String(q.queryKey[0])}`) }),
  mutationCache: new MutationCache({ onError: (e) => report(e, 'mutation') }),
});

window.addEventListener('unhandledrejection', (e) => {
  if (!(e.reason instanceof ApiError)) return; // прочие необработанные ошибки Sentry ловит сам
  report(e.reason, 'unhandled');
});

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <Sentry.ErrorBoundary fallback={<CrashScreen />}>
    <BrowserRouter>
      <QueryClientProvider client={qc}>
        <I18nProvider>
          <ToastProvider>
            <AuthProvider>
              <App />
            </AuthProvider>
          </ToastProvider>
        </I18nProvider>
      </QueryClientProvider>
    </BrowserRouter>
    </Sentry.ErrorBoundary>
  </React.StrictMode>,
);

initScrollHints();
