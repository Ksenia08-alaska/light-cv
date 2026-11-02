import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api, API_URL, ApiError, SITE_URL, legalUrl } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { deviceId } from '../../lib/device';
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

type Challenge = { id: string; purpose: 'signup' | 'login' | 'reset'; email: string; resend_in: number };
const CH_KEY = 'lcv.challenge';

/** Незавершённое подтверждение переживает перезагрузку страницы (15 минут). */
function saveChallenge(ch: Challenge | null) {
  try {
    if (ch) sessionStorage.setItem(CH_KEY, JSON.stringify({ ...ch, ts: Date.now() }));
    else sessionStorage.removeItem(CH_KEY);
  } catch {
    /* приватный режим */
  }
}
function loadChallenge(purposes: Challenge['purpose'][]): Challenge | null {
  try {
    const v = JSON.parse(sessionStorage.getItem(CH_KEY) || 'null');
    if (v && purposes.includes(v.purpose) && Date.now() - v.ts < 14 * 60 * 1000) return { ...v, resend_in: 0 };
  } catch {
    /* ignore */
  }
  return null;
}

/**
 * Шаг «введите код из письма». Параллельно раз в 3 секунды спрашиваем сервер, не подтвердили ли вход кнопкой
 * из письма (например, с телефона) — тогда эта страница сама продолжает вход.
 */
function CodeStep({ ch, onDone, onReset, onBack }: { ch: Challenge; onDone: (data: any) => void; onReset?: () => void; onBack: () => void }) {
  const { t } = useI18n();
  const { refresh } = useAuth();
  const nav = useNavigate();
  const [code, setCode] = useState('');
  const [wait, setWait] = useState(ch.resend_in);
  const [info, setInfo] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const { busy, err, run } = useSubmit();
  const finished = useRef(false);
  const input = useRef<HTMLInputElement>(null);

  const handle = useCallback(
    (data: any) => {
      if (finished.current) return;
      if (data?.access) {
        finished.current = true;
        saveChallenge(null);
        onDone(data);
      } else if (data?.confirmed && data.purpose === 'reset') {
        finished.current = true;
        onReset?.();
      } else if (data?.used) {
        // вход завершён в другой вкладке этого браузера
        finished.current = true;
        saveChallenge(null);
        refresh().then(() => nav('/app', { replace: true }));
      } else if (data?.expired) setExpired(true);
    },
    [onDone, onReset, refresh, nav],
  );

  useEffect(() => {
    const poll = () => {
      if (finished.current || document.visibilityState === 'hidden') return;
      api('auth/code/status', { method: 'POST', body: { id: ch.id, device: deviceId() }, auth: false })
        .then(handle)
        .catch(() => undefined);
    };
    const timer = window.setInterval(poll, 3000);
    const onVis = () => document.visibilityState === 'visible' && poll();
    document.addEventListener('visibilitychange', onVis);
    window.addEventListener('focus', onVis);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVis);
      window.removeEventListener('focus', onVis);
    };
  }, [ch.id, handle]);

  useEffect(() => {
    if (wait <= 0) return;
    const id = window.setTimeout(() => setWait((w) => w - 1), 1000);
    return () => window.clearTimeout(id);
  }, [wait]);

  const submit = (value: string) => {
    if (value.length !== 6 || busy) return;
    run(async () => {
      const data = await api('auth/code/verify', { method: 'POST', body: { id: ch.id, code: value, device: deviceId() }, auth: false });
      handle(data);
    });
  };
  useEffect(() => {
    if (err?.code === 'code_expired') setExpired(true);
    if (err) {
      setCode('');
      input.current?.focus();
    }
  }, [err]);

  const resend = () =>
    run(async () => {
      const data: any = await api('auth/code/resend', { method: 'POST', body: { id: ch.id, device: deviceId() }, auth: false });
      setWait(data?.challenge?.resend_in ?? 60);
      setExpired(false);
      setInfo(t('code.resent'));
      setCode('');
      input.current?.focus();
    });

  return (
    <>
      <div>
        <h1>{t(`code.title.${ch.purpose}`)}</h1>
        <p className="muted" style={{ margin: '8px 0 0' }}>
          {ch.purpose === 'login' && (
            <>
              {t('code.newDevice')}{' '}
            </>
          )}
          {t('code.sent', { email: ch.email })}
        </p>
      </div>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          submit(code);
        }}
      >
        {err && err.code !== 'code_expired' && <Alert kind="danger">{err.message}</Alert>}
        {expired && <Alert kind="warn">{t('code.expired')}</Alert>}
        {info && !err && !expired && <Alert kind="ok">{info}</Alert>}
        <Field label={t('code.label')}>
          <input
            ref={input}
            className="input code-input"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]*"
            maxLength={6}
            autoFocus
            value={code}
            aria-label={t('code.label')}
            onChange={(e) => {
              const v = e.target.value.replace(/\D/g, '').slice(0, 6);
              setCode(v);
              if (v.length === 6) submit(v);
            }}
          />
        </Field>
        <button className="btn lg block" disabled={busy || code.length !== 6}>
          {t('code.check')}
        </button>
        <div className="code-wait small">
          <span className="code-wait__dot" aria-hidden="true" />
          <span>{t('code.orLink')}</span>
        </div>
        <div className="row between small" style={{ flexWrap: 'wrap', gap: 8 }}>
          <button type="button" className="link-btn" onClick={onBack}>
            ← {t('code.back')}
          </button>
          <button type="button" className="link-btn" disabled={wait > 0 || busy} onClick={resend}>
            {wait > 0 ? t('code.resendIn', { s: wait }) : t('code.resend')}
          </button>
        </div>
        <p className="tiny muted" style={{ margin: 0 }}>
          {t('code.spam')}
        </p>
      </form>
    </>
  );
}

/** Новый пароль после подтверждения восстановления (код или кнопка в письме). */
function NewPassword({ id, onDone }: { id: string; onDone: (data: any) => void }) {
  const { t } = useI18n();
  const [password, setPassword] = useState('');
  const { busy, err, run } = useSubmit();
  return (
    <>
      <h1>{t('auth.resetTitle')}</h1>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            const data = await api('auth/code/password', { method: 'POST', body: { id, password, device: deviceId() }, auth: false });
            saveChallenge(null);
            onDone(data);
          });
        }}
      >
        <Alert kind="ok">{t('code.confirmedReset')}</Alert>
        {err && <Alert kind="danger">{err.fieldError('password') || err.message}</Alert>}
        <Field label={t('auth.newPassword')} hint={t('auth.passwordHint')}>
          <input className="input" type="password" required minLength={8} autoFocus value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
        </Field>
        <button className="btn lg block" disabled={busy}>
          {t('auth.setPassword')}
        </button>
      </form>
    </>
  );
}

export function Login() {
  const { t } = useI18n();
  const { applyAuth } = useAuth();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [adminOnly, setAdminOnly] = useState(false);
  const [ch, setCh] = useState<Challenge | null>(() => loadChallenge(['login', 'signup']));
  const { busy, err, run } = useSubmit();
  const done = (data: any) => {
    applyAuth(data);
    nav(sp.get('next') || '/app', { replace: true });
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setAdminOnly(false);
    run(async () => {
      const data: any = await api('auth/login', { method: 'POST', body: { email: email.trim(), password, device: deviceId() }, auth: false });
      if (data.challenge) {
        saveChallenge(data.challenge);
        setCh(data.challenge);
        return;
      }
      if (!data.organization && data.user?.is_platform_admin) {
        setAdminOnly(true);
        return;
      }
      done(data);
    });
  };
  if (ch)
    return (
      <AuthShell>
        <CodeStep
          ch={ch}
          onDone={done}
          onBack={() => {
            saveChallenge(null);
            setCh(null);
          }}
        />
      </AuthShell>
    );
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
  const [ch, setCh] = useState<Challenge | null>(() => loadChallenge(['signup']));
  const { busy, err, run } = useSubmit();
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const done = (data: any) => {
    applyAuth(data);
    nav('/app', { replace: true });
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const data: any = await api('auth/signup', {
        method: 'POST',
        body: { ...f, email: f.email.trim(), language: lang, source: signupSource(), hp, device: deviceId() },
        auth: false,
      });
      if (data.challenge) {
        saveChallenge(data.challenge);
        setCh(data.challenge);
        return;
      }
      done(data);
    });
  };
  if (ch)
    return (
      <AuthShell>
        <CodeStep
          ch={ch}
          onDone={done}
          onBack={() => {
            saveChallenge(null);
            setCh(null);
          }}
        />
      </AuthShell>
    );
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
  const { applyAuth } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState('');
  const [ch, setCh] = useState<Challenge | null>(() => loadChallenge(['reset']));
  const [confirmed, setConfirmed] = useState(false);
  const { busy, err, run } = useSubmit();
  const done = (data: any) => {
    applyAuth(data);
    nav('/app', { replace: true });
  };
  if (ch && confirmed)
    return (
      <AuthShell>
        <NewPassword id={ch.id} onDone={done} />
      </AuthShell>
    );
  if (ch)
    return (
      <AuthShell>
        <CodeStep
          ch={ch}
          onDone={done}
          onReset={() => setConfirmed(true)}
          onBack={() => {
            saveChallenge(null);
            setCh(null);
          }}
        />
      </AuthShell>
    );
  return (
    <AuthShell>
      <div>
        <h1>{t('auth.forgotTitle')}</h1>
        <p className="muted">{t('auth.forgotSub')}</p>
      </div>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            const data: any = await api('auth/password-reset', { method: 'POST', body: { email: email.trim(), device: deviceId() }, auth: false });
            saveChallenge(data.challenge);
            setCh(data.challenge);
          });
        }}
      >
        {err && <Alert kind="danger">{err.message}</Alert>}
        <Field label={t('auth.email')}>
          <input className="input" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <button className="btn lg block" disabled={busy}>
          {t('auth.send')}
        </button>
      </form>
      <Link to="/login" className="small">
        ← {t('auth.login')}
      </Link>
    </AuthShell>
  );
}

/** Кнопка «Это я» из письма. На том же устройстве — продолжаем вход здесь; на другом — просим вернуться туда. */
export function Confirm() {
  const { t } = useI18n();
  const { token } = useParams();
  const { applyAuth } = useAuth();
  const nav = useNavigate();
  const [state, setState] = useState<{ kind: 'checking' | 'other' | 'already' | 'reset' | 'fail'; purpose?: string; id?: string; msg?: string }>({
    kind: 'checking',
  });
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const r: any = await api('auth/code/link', { method: 'POST', body: { token, device: deviceId() }, auth: false });
        if (!alive) return;
        if (r.already) return setState({ kind: 'already' });
        if (!r.same_device) return setState({ kind: 'other', purpose: r.purpose });
        if (r.purpose === 'reset') return setState({ kind: 'reset', id: r.id });
        const data: any = await api('auth/code/status', { method: 'POST', body: { id: r.id, device: deviceId() }, auth: false });
        if (data.access) {
          try {
            sessionStorage.removeItem(CH_KEY);
          } catch {
            /* ignore */
          }
          applyAuth(data);
          nav('/app', { replace: true });
        } else setState({ kind: 'already' });
      } catch (e: any) {
        if (alive) setState({ kind: 'fail', msg: e.message });
      }
    })();
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);
  if (state.kind === 'reset')
    return (
      <AuthShell>
        <NewPassword
          id={state.id!}
          onDone={(data) => {
            applyAuth(data);
            nav('/app', { replace: true });
          }}
        />
      </AuthShell>
    );
  return (
    <AuthShell>
      {state.kind === 'checking' && <p className="muted">{t('confirm.checking')}</p>}
      {(state.kind === 'other' || state.kind === 'already') && (
        <div className="confirm-ok">
          <span className="confirm-ok__mark" aria-hidden="true">
            ✓
          </span>
          <h1>{t('confirm.okTitle')}</h1>
          <p className="muted">
            {state.kind === 'already' ? t('confirm.already') : state.purpose === 'reset' ? t('confirm.okReset') : t('confirm.okLogin')}
          </p>
        </div>
      )}
      {state.kind === 'fail' && (
        <>
          <h1>{t('confirm.failTitle')}</h1>
          <Alert kind="danger">{state.msg}</Alert>
          <Link className="btn lg block" to="/login">
            {t('auth.goLogin')}
          </Link>
        </>
      )}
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
