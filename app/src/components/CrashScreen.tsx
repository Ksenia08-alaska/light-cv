/** Экран, если в кабинете произошла непредвиденная ошибка: без технических деталей, с понятным выходом. */
export function CrashScreen() {
  let en = false;
  try {
    en = localStorage.getItem('lcv.lang') === 'en';
  } catch {
    /* ignore */
  }
  return (
    <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24, background: '#f4f6fb', fontFamily: 'Manrope, system-ui, sans-serif' }}>
      <div style={{ maxWidth: 440, textAlign: 'center', background: '#fff', borderRadius: 22, padding: '32px 28px', boxShadow: '0 20px 60px -30px rgba(10,22,51,.35)' }}>
        <h1 style={{ fontSize: 22, margin: '0 0 10px', color: '#0a1633' }}>{en ? 'Something went wrong' : 'Что-то пошло не так'}</h1>
        <p style={{ margin: '0 0 20px', color: '#4a5878', lineHeight: 1.55 }}>
          {en ? 'We’ve already received an error report. Your data is safe — reload the page to continue.' : 'Мы уже получили отчёт об ошибке. Ваши данные сохранены — обновите страницу, чтобы продолжить.'}
        </p>
        <button onClick={() => window.location.reload()} style={{ border: 0, borderRadius: 999, padding: '12px 24px', background: '#0ea5f0', color: '#fff', fontWeight: 700, fontSize: 15, cursor: 'pointer' }}>
          {en ? 'Reload' : 'Обновить страницу'}
        </button>
      </div>
    </div>
  );
}
