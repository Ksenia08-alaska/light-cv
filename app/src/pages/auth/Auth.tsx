import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api, API_URL, ApiError, SITE_URL, legalUrl } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { Alert, Field, Loading, Logo } from '../../components/ui';

function AuthShell({ children }: { children: ReactNode }) {
  const { t, lang, setLang } = useI18n();
  return (
    <div className="auth">
      <div className="auth__side">
        <a href={SITE_URL} style={{ position: 'relative' }}>
          <Logo size={30} />
        </a>
        <div>
          <h2>{t('auth.side.title')}</h2>
          <p>{t('auth.side.text')}</p>
        </div>
        <span style={{ position: 'relative', color: 'rgba(255,255,255,.4)', fontSize: 13 }}>© {new Date().getFullYear()} Light CV</span>
      </div>
      <div className="auth__form">
        <div className="auth__box">
          <div className="row between">
            <span className="mobile-only" style={{ ['--mark-gap' as string]: '#f4f6fb' }}>
              <Logo dark={false} size={24} />
            </span>
            <div className="seg">
              <button className={lang === 'ru' ? 'on' : ''} onClick={() => setLang('ru')}>
                RU
              </button>
              <button className={lang === 'en' ? 'on' : ''} onClick={() => setLang('en')}>
                EN
              </button>
            </div>
          </div>
          {children}
        </div>
      </div>
    </div>
  );
}

function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setErr(null);
    try {
      await fn();
    } catch (e) {
      setErr(e instanceof ApiError ? e : new ApiError(0, { detail: String(e) }));
    } finally {
      setBusy(false);
    }
  };
  return { busy, err, run };
}

export function Login() {
  const { t } = useI18n();
  const { applyAuth } = useAuth();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [adminOnly, setAdminOnly] = useState(false);
  const { busy, err, run } = useSubmit();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setAdminOnly(false);
    run(async () => {
      const data: any = await api('auth/login', { method: 'POST', body: { email: email.trim(), password }, auth: false });
      if (!data.organization && data.user?.is_platform_admin) {
        setAdminOnly(true);
        return;
      }
      applyAuth(data);
      nav(sp.get('next') || '/app', { replace: true });
    });
  };
  return (
    <AuthShell>
      <h1>{t('auth.loginTitle')}</h1>
      <form className="stack" onSubmit={submit}>
        {err && <Alert kind="danger">{err.message}</Alert>}
        {adminOnly && (
          <Alert kind="warn">
            {t('auth.adminAccount')}{' '}
            <a href={`${API_URL || 'http://localhost:8000'}/admin/`}>{`${API_URL || 'http://localhost:8000'}/admin/`}</a>
          </Alert>
        )}
        <Field label={t('auth.email')}>
          <input className="input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label={t('auth.password')}>
          <input className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <button className="btn lg block" disabled={busy}>
          {t('auth.login')}
        </button>
        <div className="row between small">
          <Link to="/forgot">{t('auth.forgot')}</Link>
          <span>
            {t('auth.noAccount')} <Link to="/signup">{t('auth.signupLink')}</Link>
          </span>
        </div>
      </form>
    </AuthShell>
  );
}

/** Метки рассылки (utm_*, ref) из ссылки с сайта — запоминаем до регистрации, чтобы видеть, откуда пришла компания. */
const SRC_KEY = 'lcv.source';
const SRC_PARAMS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term', 'ref'];
function rememberSource() {
  const q = new URLSearchParams(window.location.search);
  const found: Record<string, string> = {};
  SRC_PARAMS.forEach((k) => q.get(k) && (found[k] = q.get(k)!.slice(0, 120)));
  if (Object.keys(found).length) {
    try {
      localStorage.setItem(SRC_KEY, JSON.stringify(found));
    } catch {
      /* приватный режим */
    }
  }
}
function signupSource(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(SRC_KEY) || '{}');
  } catch {
    return {};
  }
}
rememberSource();

export function Signup() {
  const { t, lang } = useI18n();
  const { applyAuth } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ company: '', full_name: '', email: '', password: '', country: '' });
  const [hp, setHp] = useState(''); // ловушка для ботов — люди это поле не видят
  const { busy, err, run } = useSubmit();
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const data = await api('auth/signup', { method: 'POST', body: { ...f, email: f.email.trim(), language: lang, source: signupSource(), hp }, auth: false });
      applyAuth(data);
      nav('/app', { replace: true });
    });
  };
  return (
    <AuthShell>
      <div>
        <h1>{t('auth.signupTitle')}</h1>
        <p className="muted" style={{ margin: '8px 0 0' }}>
          {t('auth.signupSub')}
        </p>
      </div>
      <form className="stack" onSubmit={submit}>
        <input className="hp-field" type="text" name="company_site" tabIndex={-1} autoComplete="off" aria-hidden="true" value={hp} onChange={(e) => setHp(e.target.value)} />
        {err && !err.fields && <Alert kind="danger">{err.message}</Alert>}
        <Field label={t('auth.company')} error={err?.fieldError('company')}>
          <input className="input" required value={f.company} onChange={set('company')} autoComplete="organization" />
        </Field>
        <Field label={t('auth.fullName')} error={err?.fieldError('full_name')}>
          <input className="input" required value={f.full_name} onChange={set('full_name')} autoComplete="name" />
        </Field>
        <Field label={t('auth.email')} error={err?.fieldError('email')}>
          <input className="input" type="email" required value={f.email} onChange={set('email')} autoComplete="email" />
          {(err?.code === 'email_taken') && (
            <div className="small" style={{ marginTop: 6 }}>
              <Link to="/login">{t('auth.goLogin')}</Link> · <Link to="/forgot">{t('auth.forgot')}</Link>
            </div>
          )}
        </Field>
        <Field label={t('auth.password')} hint={t('auth.passwordHint')} error={err?.fieldError('password') || err?.fieldError('non_field_errors')}>
          <input className="input" type="password" required minLength={8} value={f.password} onChange={set('password')} autoComplete="new-password" />
        </Field>
        <button className="btn lg block" disabled={busy}>
          {t('auth.create')}
        </button>
        <p className="tiny muted" style={{ margin: 0 }}>
          {t('auth.termsA')}{' '}
          <a href={legalUrl('terms')} target="_blank" rel="noreferrer">
            {t('auth.termsDoc')}
          </a>{' '}
          {t('auth.termsAnd')}{' '}
          <a href={legalUrl('privacy')} target="_blank" rel="noreferrer">
            {t('auth.privacyDoc')}
          </a>
          .
        </p>
        <div className="small">
          {t('auth.haveAccount')} <Link to="/login">{t('auth.login')}</Link>
        </div>
      </form>
    </AuthShell>
  );
}

export function Forgot() {
  const { t } = useI18n();
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const { busy, err, run } = useSubmit();
  return (
    <AuthShell>
      <div>
        <h1>{t('auth.forgotTitle')}</h1>
        <p className="muted">{t('auth.forgotSub')}</p>
      </div>
      {sent ? (
        <Alert kind="ok">{t('auth.sent')}</Alert>
      ) : (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              await api('auth/password-reset', { method: 'POST', body: { email }, auth: false });
              setSent(true);
            });
          }}
        >
          {err && <Alert kind="danger">{err.message}</Alert>}
          <Field label={t('auth.email')}>
            <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <button className="btn lg block" disabled={busy}>
            {t('auth.send')}
          </button>
        </form>
      )}
      <Link to="/login" className="small">
        ← {t('auth.login')}
      </Link>
    </AuthShell>
  );
}

export function Reset() {
  const { t } = useI18n();
  const { uid, token } = useParams();
  const { applyAuth } = useAuth();
  const nav = useNavigate();
  const [password, setPassword] = useState('');
  const { busy, err, run } = useSubmit();
  return (
    <AuthShell>
      <h1>{t('auth.resetTitle')}</h1>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            const data = await api('auth/password-reset/confirm', { method: 'POST', body: { uid, token, password }, auth: false });
            applyAuth(data);
            nav('/app', { replace: true });
          });
        }}
      >
        {err && <Alert kind="danger">{err.fieldError('password') || err.message}</Alert>}
        <Field label={t('auth.newPassword')} hint={t('auth.passwordHint')}>
          <input className="input" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
        </Field>
        <button className="btn lg block" disabled={busy}>
          {t('auth.setPassword')}
        </button>
      </form>
    </AuthShell>
  );
}

export function Invite() {
  const { t, lang } = useI18n();
  const { token } = useParams();
  const { applyAuth } = useAuth();
  const nav = useNavigate();
  const [info, setInfo] = useState<any>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [f, setF] = useState({ full_name: '', password: '' });
  const { busy, err, run } = useSubmit();
  useEffect(() => {
    api(`auth/invite/${token}`, { auth: false })
      .then(setInfo)
      .catch((e) => setLoadErr(e.message));
  }, [token]);
  return (
    <AuthShell>
      <h1>{t('auth.inviteTitle')}</h1>
      {loadErr ? (
        <Alert kind="danger">{loadErr}</Alert>
      ) : !info ? (
        <Loading />
      ) : (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const data = await api(`auth/invite/${token}/accept`, { method: 'POST', body: { ...f, language: lang }, auth: false });
              applyAuth(data);
              nav('/app', { replace: true });
            });
          }}
        >
          <p className="muted" style={{ margin: 0 }}>
            {t('auth.inviteSub', { org: info.organization, role: t(`role.${info.role}`) })}
          </p>
          {err && <Alert kind="danger">{err.fieldError('password') || err.message}</Alert>}
          <Field label={t('auth.email')}>
            <input className="input" value={info.email} disabled />
          </Field>
          {info.user_exists ? (
            <Alert>{t('auth.existingUser')}</Alert>
          ) : (
            <Field label={t('auth.fullName')}>
              <input className="input" required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
            </Field>
          )}
          <Field label={t('auth.password')} hint={info.user_exists ? undefined : t('auth.passwordHint')}>
            <input className="input" type="password" required minLength={8} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
          </Field>
          <button className="btn lg block" disabled={busy}>
            {t('auth.accept')}
          </button>
        </form>
      )}
    </AuthShell>
  );
}

export function Verify() {
  const { t } = useI18n();
  const { token } = useParams();
  const { me, refresh } = useAuth();
  const [state, setState] = useState<'checking' | 'ok' | 'fail'>('checking');
  const [msg, setMsg] = useState('');
  useEffect(() => {
    api('auth/verify-email', { method: 'POST', body: { token }, auth: false })
      .then(() => {
        setState('ok');
        refresh();
      })
      .catch((e: any) => {
        setState('fail');
        setMsg(e.message);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);
  return (
    <AuthShell>
      {state === 'checking' && <p className="muted">{t('verify.checking')}</p>}
      {state === 'ok' && (
        <>
          <h1>{t('verify.ok')}</h1>
          <p className="muted">{t('verify.okText')}</p>
          <Link className="btn lg block" to={me ? '/app' : '/login'}>
            {me ? t('verify.toApp') : t('auth.goLogin')}
          </Link>
        </>
      )}
      {state === 'fail' && (
        <>
          <h1>{t('verify.fail')}</h1>
          <Alert kind="danger">{msg}</Alert>
          <Link className="btn lg block" to={me ? '/app' : '/login'}>
            {me ? t('verify.toApp') : t('auth.goLogin')}
          </Link>
        </>
      )}
    </AuthShell>
  );
}
