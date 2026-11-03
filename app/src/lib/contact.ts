/**
 * Контакт для связи по оплате: Telegram, телефон или почта.
 * Те же правила проверяет сервер (billing/views.py → _clean_contact), здесь — чтобы ошибка была видна сразу,
 * а в поле нельзя было ввести лишние символы.
 */
export type ContactMethod = 'telegram' | 'phone' | 'email';

const digits = (v: string) => v.replace(/\D/g, '');

/** Телефон: только цифры, пробелы, скобки, дефис и «+» в начале. */
function filterPhone(v: string): string {
  const cleaned = v.replace(/[^\d+()\-\s]/g, '');
  const plus = cleaned.trimStart().startsWith('+');
  return ((plus ? '+' : '') + cleaned.replace(/\+/g, '')).replace(/\s{2,}/g, ' ').slice(0, 20);
}

/** Ник Telegram: @ + латиница, цифры и «_». Ссылку t.me/… превращаем в ник. */
function filterNick(v: string): string {
  const s = v.trim().replace(/^(https?:\/\/)?(t\.me|telegram\.me)\//i, '');
  const body = s.replace(/^@+/, '').replace(/[^A-Za-z0-9_]/g, '').slice(0, 32);
  return body || s.startsWith('@') ? '@' + body : '';
}

/** Что можно ввести в поле — лишние символы просто не появляются. */
export function filterContact(method: ContactMethod, v: string): string {
  if (method === 'phone') return filterPhone(v);
  if (method === 'email') return v.replace(/\s/g, '').slice(0, 120);
  return filterNick(v);
}

/** null — всё верно; иначе ключ текста ошибки. */
export function contactError(method: ContactMethod, v: string): string | null {
  const s = v.trim();
  if (!s) return 'rq.required';
  if (method === 'email') return /^[^\s@]+@[^\s@]+\.[A-Za-z]{2,}$/.test(s) ? null : 'rq.badEmail';
  if (method === 'phone') return phoneOk(s) ? null : 'rq.badPhone';
  return nickOk(s) ? null : 'rq.badTelegram';
}

/** Телефон: только цифры, пробелы, скобки, дефис и «+»; от 8 до 15 цифр (как на сервере). */
export function phoneOk(v: string): boolean {
  const n = digits(v).length;
  return /^\+?[\d\s()\-]+$/.test(v.trim()) && n >= 8 && n <= 15;
}

/** Ник Telegram: @ + 5–32 символа, с латинской буквы, не на «_». */
export function nickOk(v: string): boolean {
  return /^@[A-Za-z][A-Za-z0-9_]{3,30}[A-Za-z0-9]$/.test(v.trim());
}

/** Instagram: латиница, цифры, точка и «_», до 30 символов. */
export function filterInstagram(v: string): string {
  const s = v.trim().replace(/^(https?:\/\/)?(www\.)?instagram\.com\//i, '').replace(/\/+$/, '');
  const body = s.replace(/^@+/, '').replace(/[^A-Za-z0-9._]/g, '').slice(0, 30);
  return body || s.startsWith('@') ? '@' + body : '';
}
export function instagramOk(v: string): boolean {
  const b = v.trim().replace(/^@/, '');
  return /^[A-Za-z0-9._]{1,30}$/.test(b) && !b.startsWith('.') && !b.endsWith('.');
}

export const filterPhoneInput = filterPhone;
export const filterNickInput = filterNick;
