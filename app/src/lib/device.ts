/**
 * Случайный идентификатор этого браузера. Сервер хранит только его хеш и по нему узнаёт «знакомое» устройство:
 * с нового устройства вход подтверждается кодом из письма.
 */
const KEY = 'lcv.device';
let memo: string | null = null;

function random(): string {
  try {
    if (crypto?.randomUUID) return crypto.randomUUID().replace(/-/g, '');
    const b = new Uint8Array(16);
    crypto.getRandomValues(b);
    return Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  } catch {
    return Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('');
  }
}

export function deviceId(): string {
  if (memo) return memo;
  try {
    const v = localStorage.getItem(KEY);
    if (v && v.length >= 16) return (memo = v);
    memo = random();
    localStorage.setItem(KEY, memo);
  } catch {
    memo = memo || random(); // приватный режим: до закрытия вкладки
  }
  return memo;
}
