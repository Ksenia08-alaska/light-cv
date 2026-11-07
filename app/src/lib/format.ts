export function fmtDate(v?: string | null, lang = 'ru', withTime = false) {
  if (!v) return '—';
  const d = new Date(v);
  return d.toLocaleString(lang === 'en' ? 'en-GB' : lang === 'id' ? 'id-ID' : 'ru-RU', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  });
}

export function pct(v?: number | null, digits = 0) {
  return v === null || v === undefined ? '—' : `${v.toFixed(digits)}%`;
}

export function fitTone(v?: number | null) {
  if (v === null || v === undefined) return 'muted';
  if (v >= 75) return 'strong';
  if (v >= 60) return 'good';
  if (v >= 45) return 'mid';
  return 'weak';
}

export function copy(text: string) {
  try {
    return navigator.clipboard.writeText(text);
  } catch {
    return Promise.reject();
  }
}
