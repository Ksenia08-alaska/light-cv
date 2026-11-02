// Обёртка над fetch: JWT, автообновление токена, единый формат ошибок.

export const API_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') || '';
export const SITE_URL = (import.meta.env.VITE_SITE_URL as string | undefined) || '/';
/** Ссылка на юридический документ на сайте (лендинге). */
export const TELEGRAM = ((import.meta.env.VITE_TELEGRAM as string | undefined) || 'ISMAIL778899').replace(/^@/, '');
export const TELEGRAM_URL = `https://t.me/${TELEGRAM}`;
export const legalUrl = (doc: 'privacy' | 'terms' | 'candidate-consent' | 'employee-notice') => `${SITE_URL.replace(/\/$/, '')}/legal/${doc}`;

const ACCESS = 'lcv.access';
const REFRESH = 'lcv.refresh';

export class ApiError extends Error {
  status: number;
  code?: string;
  fields?: Record<string, string[] | string>;
  constructor(status: number, body: any) {
    super(body?.detail || `Ошибка ${status}`);
    this.status = status;
    this.code = body?.code;
    this.fields = body?.fields;
  }
  fieldError(name: string): string | undefined {
    const v = this.fields?.[name];
    if (!v) return undefined;
    return Array.isArray(v) ? v.join(' ') : String(v);
  }
}

function safeGet(k: string) {
  try {
    return localStorage.getItem(k);
  } catch {
    return null;
  }
}
function safeSet(k: string, v: string | null) {
  try {
    if (v === null) localStorage.removeItem(k);
    else localStorage.setItem(k, v);
  } catch {
    /* приватный режим */
  }
}

export const tokens = {
  get access() {
    return safeGet(ACCESS);
  },
  get refresh() {
    return safeGet(REFRESH);
  },
  set(access: string, refresh?: string) {
    safeSet(ACCESS, access);
    if (refresh) safeSet(REFRESH, refresh);
  },
  clear() {
    safeSet(ACCESS, null);
    safeSet(REFRESH, null);
  },
};

let refreshing: Promise<boolean> | null = null;
async function tryRefresh(): Promise<boolean> {
  const r = tokens.refresh;
  if (!r) return false;
  if (!refreshing) {
    refreshing = fetch(`${API_URL}/api/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: r }),
    })
      .then(async (res) => {
        if (!res.ok) return false;
        const data = await res.json();
        tokens.set(data.access, data.refresh);
        return true;
      })
      .catch(() => false)
      .finally(() => {
        setTimeout(() => (refreshing = null), 0);
      });
  }
  return refreshing;
}

type Opts = {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
  auth?: boolean;
  form?: FormData;
};

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const { method = 'GET', body, headers = {}, auth = true, form } = opts;
  const h: Record<string, string> = { Accept: 'application/json', ...headers };
  if (body !== undefined && !form) h['Content-Type'] = 'application/json';
  const doFetch = () => {
    if (auth && tokens.access) h.Authorization = `Bearer ${tokens.access}`;
    return fetch(`${API_URL}/api/${path.replace(/^\//, '')}`, {
      method,
      headers: h,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  };
  let res: Response;
  try {
    res = await doFetch();
  } catch {
    throw new ApiError(0, { detail: 'Нет соединения с сервером' });
  }
  if (res.status === 401 && auth && tokens.refresh) {
    if (await tryRefresh()) res = await doFetch();
    else {
      tokens.clear();
      window.dispatchEvent(new Event('lcv:logout'));
    }
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text.slice(0, 200) };
  }
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

/** Скачивание файла с авторизацией (резюме кандидата) */
export async function downloadAuthed(path: string, filename: string) {
  const get = () => fetch(`${API_URL}/api/${path}`, { headers: { Authorization: `Bearer ${tokens.access}` } });
  let res = await get();
  if (res.status === 401 && (await tryRefresh())) res = await get();
  if (!res.ok) throw new ApiError(res.status, { detail: 'Файл недоступен' });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
