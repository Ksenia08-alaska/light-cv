import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useParams } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Clock, FileUp, ShieldCheck, Sparkles } from 'lucide-react';
import { api, ApiError, legalUrl } from '../../lib/api';
import { useI18n, type Lang } from '../../lib/i18n';
import { filterInstagram, filterNickInput, filterPhoneInput, instagramOk, nickOk, phoneOk } from '../../lib/contact';
import { Alert, Field, Loading, Logo, Modal, Spinner } from '../../components/ui';

type Info = {
  title: string;
  description: string;
  organization: string;
  kind: string;
  roles: string[];
  language: Lang;
  is_open: boolean;
  closed_reason: string | null;
  collect_telegram: boolean;
  collect_instagram: boolean;
  strict_mode: boolean;
  strict_grace_seconds: number;
  ai_policy: string;
  require_cv: boolean;
  estimate_minutes: number;
};

const key = (token: string) => `lcv.c.${token}`;
function store(token: string, v: string | null) {
  try {
    if (v) localStorage.setItem(key(token), v);
    else localStorage.removeItem(key(token));
  } catch {
    /* ignore */
  }
}
function load(token: string) {
  try {
    return localStorage.getItem(key(token));
  } catch {
    return null;
  }
}

function capi<T = any>(path: string, sessionToken: string | null, opts: { method?: string; body?: unknown; form?: FormData } = {}) {
  return api<T>(path, { ...opts, auth: false, headers: sessionToken ? { 'X-Candidate-Token': sessionToken } : {} });
}

export default function CandidateFlow() {
  const { token = '' } = useParams();
  const { t, setLang } = useI18n();
  const [info, setInfo] = useState<Info | null>(null);
  const [infoErr, setInfoErr] = useState<string | null>(null);
  const [session, setSession] = useState<string | null>(load(token));
  const [state, setState] = useState<any>(null);
  const [phase, setPhase] = useState<'loading' | 'start' | 'quiz' | 'done' | 'already'>('loading');
  const [annulledNote, setAnnulledNote] = useState(false);

  const applyState = useCallback(
    (s: any) => {
      if (s.token && s.token !== session) {
        setSession(s.token);
        store(token, s.token);
      }
      if (s.annulled) setAnnulledNote(true);
      setState(s);
      setPhase(s.status === 'submitted' ? 'done' : 'quiz');
    },
    [session, token],
  );

  useEffect(() => {
    api<Info>(`public/c/${token}`, { auth: false })
      .then((i) => {
        setInfo(i);
        if (!load('lang-set')) setLang(i.language);
        const s = load(token);
        if (!s) return setPhase('start');
        capi('public/session', s)
          .then((st) => {
            if (st.status === 'submitted') setPhase('done');
            else applyState(st);
          })
          .catch(() => {
            store(token, null);
            setSession(null);
            setPhase('start');
          });
      })
      .catch((e) => setInfoErr(e.status === 404 ? t('c.notFound') : e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  if (infoErr)
    return (
      <Shell>
        <Alert kind="danger">{infoErr}</Alert>
      </Shell>
    );
  if (!info || phase === 'loading')
    return (
      <Shell>
        <Loading />
      </Shell>
    );

  if (phase === 'start')
    return (
      <Start
        info={info}
        token={token}
        onStarted={(s) => applyState(s)}
        onAlready={() => setPhase('already')}
      />
    );
  if (phase === 'already')
    return (
      <Shell title={info.organization}>
        <div className="hero-cand">
          <CheckCircle2 size={34} color="#F7C948" />
          <h1 style={{ marginTop: 12 }}>{t('c.already')}</h1>
        </div>
      </Shell>
    );
  if (phase === 'done') return <Report token={session!} info={info} />;
  return (
    <Quiz
      info={info}
      session={session!}
      state={state}
      setState={applyState}
      annulledNote={annulledNote}
      dismissAnnulled={() => setAnnulledNote(false)}
      onSubmitted={() => setPhase('done')}
    />
  );
}

function Shell({ children, title, progress, foot }: { children: ReactNode; title?: string; progress?: number; foot?: ReactNode }) {
  const { lang, setLang } = useI18n();
  return (
    <div className="cand" style={{ ['--mark-gap' as string]: '#ffffff' }}>
      <div className="cand__top">
        <div className="cand__top-in">
          <Logo dark={false} size={22} />
          <span className="small muted" style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', textAlign: 'right' }}>
            {title}
          </span>
          <div className="seg">
            {(['ru', 'en', 'id'] as Lang[]).map((l) => (
              <button
                key={l}
                className={lang === l ? 'on' : ''}
                onClick={() => {
                  setLang(l);
                  try {
                    localStorage.setItem('lcv.c.lang-set', '1');
                  } catch {
                    /* ignore */
                  }
                }}
              >
                {l.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        {progress !== undefined && (
          <div className="cand__progress">
            <i style={{ width: `${progress}%` }} />
          </div>
        )}
      </div>
      <div className="cand__body">{children}</div>
      {foot && (
        <div className="cand__foot">
          <div className="cand__foot-in">{foot}</div>
        </div>
      )}
    </div>
  );
}

// ---------------- стартовый экран ----------------
function Start({ info, token, onStarted, onAlready }: { info: Info; token: string; onStarted: (s: any) => void; onAlready: () => void }) {
  const { t, lang } = useI18n();
  const [f, setF] = useState({ full_name: '', phone: '', email: '', telegram: '', no_telegram: false, instagram: '', no_instagram: false });
  const [consent, setConsent] = useState(false);
  const [opt, setOpt] = useState<Record<string, boolean>>({ pool: false, offers: false, references: false, research: false });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const [bad, setBad] = useState<Record<string, string>>({});

  /** Проверка контактов до отправки — те же правила, что на сервере. */
  const check = (k: 'phone' | 'email' | 'telegram' | 'instagram', v: string): string => {
    const s = v.trim();
    if (!s) return '';
    if (k === 'phone') return phoneOk(s) ? '' : t('rq.badPhone');
    if (k === 'email') return /^[^\s@]+@[^\s@]+\.[A-Za-z]{2,}$/.test(s) ? '' : t('rq.badEmail');
    if (k === 'telegram') return nickOk(s) ? '' : t('rq.badTelegram');
    return instagramOk(s) ? '' : t('c.badInstagram');
  };
  const blur = (k: 'phone' | 'email' | 'telegram' | 'instagram') => () => setBad((b) => ({ ...b, [k]: check(k, f[k]) }));
  const fieldErr = (k: string) => bad[k] || err?.fieldError(k);

  if (!info.is_open)
    return (
      <Shell title={info.organization}>
        <div className="hero-cand">
          <AlertTriangle size={30} color="#F7C948" />
          <h1 style={{ marginTop: 12 }}>{info.closed_reason ? t('c.closed') : t('c.paused')}</h1>
          <p>
            {info.organization} · {info.title}
          </p>
        </div>
      </Shell>
    );

  const submit = async () => {
    const found: Record<string, string> = {};
    (['phone', 'email', 'telegram', 'instagram'] as const).forEach((k) => {
      const m = check(k, f[k]);
      if (m) found[k] = m;
    });
    if (!f.phone.trim()) found.phone = t('rq.badPhone');
    setBad(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    setErr(null);
    try {
      const s = await api(`public/c/${token}/start`, {
        method: 'POST',
        auth: false,
        body: { ...f, language: lang, consent_processing: consent, consents: opt },
      });
      store(token, s.token);
      onStarted(s);
    } catch (e: any) {
      if (e.status === 409) onAlready();
      else setErr(e);
    } finally {
      setBusy(false);
    }
  };

  const optional = info.kind === 'pool' ? ['pool', 'offers', 'references', 'research'] : ['offers', 'pool', 'references', 'research'];

  return (
    <Shell
      title={info.organization}
      foot={
        <button className="btn lg block" disabled={!consent || busy || !f.full_name.trim() || !f.phone.trim()} onClick={submit}>
          {busy ? <Spinner /> : t('c.start')}
        </button>
      }
    >
      <div className="hero-cand">
        <div className="small" style={{ color: 'rgba(255,255,255,.6)', fontWeight: 700 }}>
          {info.organization}
        </div>
        <h1 style={{ marginTop: 6 }}>{info.title}</h1>
        {info.roles.length > 1 && <p className="small">{info.roles.join(' · ')}</p>}
        {info.description && <p style={{ whiteSpace: 'pre-wrap' }}>{info.description}</p>}
        <div className="row small" style={{ color: 'rgba(255,255,255,.8)', gap: 8 }}>
          <Clock size={15} /> {t('c.estimate', { n: info.estimate_minutes })}
        </div>
      </div>
      {info.strict_mode && <Alert kind="warn">{t('c.strictWarn', { s: info.strict_grace_seconds })}</Alert>}
      <Alert>{t(`c.aiPolicy.${info.ai_policy}`)}</Alert>
      {err && <Alert kind="danger">{err.fields ? Object.values(err.fields).flat().join(' ') : err.message}</Alert>}
      <div className="card stack">
        <Field label={t('auth.fullName')} error={err?.fieldError('full_name')}>
          <input className="input" autoComplete="name" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
        </Field>
        <Field label={t('c.phone')} error={fieldErr('phone')}>
          <input
            className="input"
            type="tel"
            autoComplete="tel"
            inputMode="tel"
            maxLength={20}
            placeholder={t('c.phonePh')}
            value={f.phone}
            aria-invalid={!!fieldErr('phone')}
            onBlur={blur('phone')}
            onChange={(e) => {
              setF({ ...f, phone: filterPhoneInput(e.target.value) });
              setBad((b) => ({ ...b, phone: /[^\d+()\-\s]/.test(e.target.value) ? t('rq.digitsOnly') : '' }));
            }}
          />
        </Field>
        <Field label={`${t('c.email')} (${t('common.optional')})`} hint={t('c.emailHint')} error={fieldErr('email')}>
          <input
            className="input"
            type="email"
            autoComplete="email"
            maxLength={120}
            value={f.email}
            onBlur={blur('email')}
            onChange={(e) => {
              setF({ ...f, email: e.target.value.replace(/\s/g, '') });
              setBad((b) => ({ ...b, email: '' }));
            }}
          />
        </Field>
        {info.collect_telegram && (
          <Field label={t('c.telegram')} error={fieldErr('telegram')}>
            <input
              className="input"
              placeholder="@username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              maxLength={60}
              disabled={f.no_telegram}
              value={f.telegram}
              onBlur={blur('telegram')}
              onChange={(e) => {
                const raw = e.target.value;
                setF({ ...f, telegram: filterNickInput(raw) });
                setBad((b) => ({ ...b, telegram: /[А-Яа-яЁё]/.test(raw) ? t('rq.latinOnly') : '' }));
              }}
            />
            <label className="check small">
              <input type="checkbox" checked={f.no_telegram} onChange={(e) => {
                  setF({ ...f, no_telegram: e.target.checked, telegram: '' });
                  setBad((b) => ({ ...b, telegram: '' }));
                }} />
              {t('c.noTelegram')}
            </label>
          </Field>
        )}
        {info.collect_instagram && (
          <Field label={t('c.instagram')} error={fieldErr('instagram')}>
            <input
              className="input"
              placeholder="@username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              maxLength={60}
              disabled={f.no_instagram}
              value={f.instagram}
              onBlur={blur('instagram')}
              onChange={(e) => {
                const raw = e.target.value;
                setF({ ...f, instagram: filterInstagram(raw) });
                setBad((b) => ({ ...b, instagram: /[А-Яа-яЁё]/.test(raw) ? t('rq.latinOnly') : '' }));
              }}
            />
            <label className="check small">
              <input type="checkbox" checked={f.no_instagram} onChange={(e) => {
                  setF({ ...f, no_instagram: e.target.checked, instagram: '' });
                  setBad((b) => ({ ...b, instagram: '' }));
                }} />
              {t('c.noInstagram')}
            </label>
          </Field>
        )}
      </div>
      <div className="card stack">
        <label className="check">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span className="small">
            <ShieldCheck size={14} style={{ verticalAlign: '-2px', marginRight: 4, color: 'var(--blue-500)' }} />
            {t('c.consent')}
          </span>
        </label>
        <div className="tiny" style={{ marginTop: -4, paddingLeft: 30 }}>
          <a href={legalUrl('candidate-consent')} target="_blank" rel="noreferrer">
            {t('c.consentFull')}
          </a>
          {' · '}
          <a href={legalUrl('privacy')} target="_blank" rel="noreferrer">
            {t('c.privacyDoc')}
          </a>
        </div>
        <details>
          <summary className="small strong" style={{ cursor: 'pointer' }}>
            {t('c.optional')}
          </summary>
          <div className="stack mt" style={{ gap: 10 }}>
            {optional.map((k) => (
              <label key={k} className="check small">
                <input type="checkbox" checked={opt[k]} onChange={(e) => setOpt({ ...opt, [k]: e.target.checked })} />
                {t(`c.opt.${k}`)}
              </label>
            ))}
          </div>
        </details>
      </div>
      <p className="tiny muted" style={{ textAlign: 'center' }}>
        {t('c.poweredBy')}
      </p>
    </Shell>
  );
}

// ---------------- вопросы ----------------
function Quiz({ info, session, state, setState, annulledNote, dismissAnnulled, onSubmitted }: { info: Info; session: string; state: any; setState: (s: any) => void; annulledNote: boolean; dismissAnnulled: () => void; onSubmitted: () => void }) {
  const { t } = useI18n();
  const q = state.question;
  const [value, setValue] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [offline, setOffline] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const shownAt = useRef(Date.now());
  const hiddenAt = useRef<number | null>(null);
  const tokenRef = useRef(session);
  tokenRef.current = state.token || session;

  useEffect(() => {
    setValue(null);
    setErr(null);
    shownAt.current = Date.now();
    window.scrollTo({ top: 0 });
  }, [q?.qid]);

  // heartbeat + integrity: переключение вкладок
  useEffect(() => {
    const beat = () => {
      if (document.visibilityState !== 'visible') return;
      capi('public/session/heartbeat', tokenRef.current, { method: 'POST' })
        .then((r) => {
          if (r.annulled || r.token !== tokenRef.current) capi('public/session', r.token).then(setState);
        })
        .catch(() => {});
    };
    const onVis = () => {
      if (document.visibilityState === 'hidden') hiddenAt.current = Date.now();
      else if (hiddenAt.current) {
        const ms = Date.now() - hiddenAt.current;
        hiddenAt.current = null;
        capi('public/session/event', tokenRef.current, { method: 'POST', body: { kind: 'tab_hidden', qid: q?.qid, detail: { ms } } }).catch(() => {});
        capi('public/session', tokenRef.current).then(setState).catch(() => {});
      }
    };
    const iv = setInterval(beat, 15000);
    document.addEventListener('visibilitychange', onVis);
    return () => {
      clearInterval(iv);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [q?.qid, setState]);

  const send = async (v: any) => {
    setBusy(true);
    setErr(null);
    try {
      const s = await capi('public/session/answer', tokenRef.current, { method: 'POST', body: { qid: q.qid, value: v, time_ms: Date.now() - shownAt.current } });
      setOffline(false);
      setState(s);
    } catch (e: any) {
      if (e.status === 0) setOffline(true);
      else if (e.status === 409 && e.code === 'out_of_order') capi('public/session', tokenRef.current).then(setState);
      else setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const submit = async () => {
    setBusy(true);
    try {
      await capi('public/session/submit', tokenRef.current, { method: 'POST' });
      onSubmitted();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const progress = state.total ? (state.index / state.total) * 100 : 0;
  const left = Math.max(1, Math.round(info.estimate_minutes * (1 - state.index / Math.max(1, state.total))));

  if (state.ready_to_submit)
    return (
      <Shell
        title={info.organization}
        progress={100}
        foot={
          <button className="btn lg block" disabled={busy} onClick={submit}>
            {busy ? <Spinner /> : t('c.submit')}
          </button>
        }
      >
        <div className="hero-cand">
          <CheckCircle2 size={34} color="#F7C948" />
          <h1 style={{ marginTop: 12 }}>{t('c.submitTitle')}</h1>
          <p>{t('c.submitText')}</p>
        </div>
        {err && <Alert kind="danger">{err}</Alert>}
      </Shell>
    );

  if (!q) return <Shell title={info.organization}><Loading /></Shell>;

  const foot =
    q.type === 'cv' ? null : (
      <button className="btn lg block" disabled={busy || value === null || value === '' || (q.type === 'open' && String(value).trim().length < 2)} onClick={() => send(value)}>
        {busy ? <Spinner /> : t('common.next')}
      </button>
    );

  return (
    <Shell title={info.organization} progress={progress} foot={foot}>
      {annulledNote && (
        <Modal open onClose={dismissAnnulled} title={<AlertTriangle color="var(--amber)" />} footer={<button className="btn" onClick={dismissAnnulled}>OK</button>}>
          <p style={{ margin: 0 }}>{t('c.annulled')}</p>
        </Modal>
      )}
      <div className="row between">
        <span className="section-pill">{t(`c.section.${q.section}`)}</span>
        <span className="tiny muted">
          {t('c.question', { i: state.index + 1, n: state.total })} · {t('c.left', { n: left })}
        </span>
      </div>
      {offline && <Alert kind="warn">{t('c.offline')}</Alert>}
      {err && <Alert kind="danger">{err}</Alert>}
      {q.type === 'cv' ? (
        <CvStep q={q} session={tokenRef.current} onDone={setState} />
      ) : (
        <>
          {q.role && <span className="badge blue" style={{ justifySelf: 'start' }}>{q.role}</span>}
          <div className="q-text">{q.text}</div>
          {q.type === 'likert' && <div className="small muted">{t('c.likertHint')}</div>}
          {(q.type === 'choice' || q.type === 'likert') && (
            <div className={q.type === 'likert' ? 'likert' : 'opts'}>
              {q.options.map((o: any) => (
                <button
                  key={o.value}
                  type="button"
                  className={`opt ${value === o.value ? 'on' : ''}`}
                  disabled={busy}
                  onClick={() => {
                    setValue(o.value);
                    if (q.type === 'likert') setTimeout(() => send(o.value), 180);
                  }}
                >
                  <span className="radio" />
                  {o.label}
                </button>
              ))}
            </div>
          )}
          {q.type === 'open' && (
            <>
              <textarea
                className="textarea"
                style={{ minHeight: 200, fontSize: 16 }}
                placeholder={t('c.answerPh')}
                maxLength={q.max_length}
                value={value ?? ''}
                onChange={(e) => setValue(e.target.value)}
                onPaste={(e) => {
                  const length = e.clipboardData.getData('text').length;
                  if (length > 40) capi('public/session/event', tokenRef.current, { method: 'POST', body: { kind: 'paste', qid: q.qid, detail: { length } } }).catch(() => {});
                }}
              />
              <div className="tiny muted" style={{ textAlign: 'right' }}>
                {t('c.chars', { n: String(value ?? '').length })}
              </div>
            </>
          )}
        </>
      )}
    </Shell>
  );
}

function CvStep({ q, session, onDone }: { q: any; session: string; onDone: (s: any) => void }) {
  const { t } = useI18n();
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const upload = async (skip = false) => {
    setBusy(true);
    setErr(null);
    try {
      let s;
      if (skip) s = await capi('public/session/cv', session, { method: 'POST', body: { skip: true } });
      else {
        const fd = new FormData();
        fd.append('file', file!);
        s = await capi('public/session/cv', session, { method: 'POST', form: fd });
      }
      onDone(s);
    } catch (e: any) {
      setErr(e.fieldError?.('file') || e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="stack">
      <h1>{t('c.cvTitle')}</h1>
      <p className="muted" style={{ margin: 0 }}>
        {t('c.cvText')}
      </p>
      {err && <Alert kind="danger">{err}</Alert>}
      <div
        className={`dropzone ${over ? 'over' : ''}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
        }}
      >
        <FileUp size={34} color="var(--blue-500)" />
        <b>{file ? file.name : t('c.cvChoose')}</b>
        {file && <span className="tiny muted">{(file.size / 1024 / 1024).toFixed(2)} MB</span>}
        <input ref={input} type="file" hidden accept=".pdf,.docx,.txt" onChange={(e) => setFile(e.target.files?.[0] || null)} />
      </div>
      <button className="btn lg block" disabled={!file || busy} onClick={() => upload(false)}>
        {busy ? <Spinner /> : t('c.cvUpload')}
      </button>
      {q.required ? (
        <p className="tiny muted" style={{ textAlign: 'center' }}>
          {t('c.cvRequired')}
        </p>
      ) : (
        <button className="btn ghost block" disabled={busy} onClick={() => upload(true)}>
          {t('c.cvSkip')}
        </button>
      )}
    </div>
  );
}

// ---------------- отчёт кандидату ----------------
function Report({ token, info }: { token: string; info: Info }) {
  const { t } = useI18n();
  const [r, setR] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [req, setReq] = useState<string | null>(null);
  const [msg, setMsg] = useState('');
  const [sent, setSent] = useState(false);
  useEffect(() => {
    let tries = 0;
    const loadReport = () =>
      capi('public/session/report', token)
        .then(setR)
        .catch((e) => {
          if (tries++ < 3) setTimeout(loadReport, 1500);
          else setErr(e.message);
        });
    loadReport();
  }, [token]);
  const sendReq = async () => {
    await capi('public/session/request', token, { method: 'POST', body: { kind: req, message: msg } });
    setSent(true);
    setReq(null);
    setMsg('');
  };
  return (
    <Shell title={info.organization} progress={100}>
      {err && <Alert kind="danger">{err}</Alert>}
      {!r ? (
        <Loading />
      ) : (
        <>
          <div className="hero-cand">
            <Sparkles size={30} color="#F7C948" />
            <h1 style={{ marginTop: 12 }}>{t('c.thanks', { name: r.candidate.split(' ')[0] })}</h1>
            <p>{t('c.thanksText', { org: r.organization })}</p>
            {r.response_time && <p style={{ marginTop: 8, fontWeight: 700 }}>{t('c.wait', { t: r.response_time })}</p>}
          </div>
          <div className="card stack">
            <h3>{t('c.nowYouCan')}:</h3>
            <ul className="list">
              <li>
                <CheckCircle2 size={16} color="var(--green)" />
                {t('c.nowReport')}
              </li>
            </ul>
            <p className="small" style={{ margin: 0 }}>
              {t('c.nowActions')}
            </p>
            {sent && <Alert kind="ok">{t('c.reqSent')}</Alert>}
            <div className="row">
              <button className="btn secondary sm" onClick={() => setReq('review')}>
                {t('c.reqReview')}
              </button>
              <button className="btn secondary sm" onClick={() => setReq('correction')}>
                {t('c.reqCorrect')}
              </button>
              <button className="btn danger sm" onClick={() => setReq('deletion')}>
                {t('c.reqDelete')}
              </button>
            </div>
          </div>
          {(r.strengths?.length > 0 || r.style?.length > 0 || r.growth?.length > 0) && <h2 style={{ margin: '8px 0 0', fontSize: '1.2rem' }}>{t('c.reportTitle')}</h2>}
          {r.strengths?.length > 0 && (
            <div className="card">
              <h3 className="mb">{t('c.strengths')}</h3>
              <ul className="list">
                {r.strengths.map((s: string, i: number) => (
                  <li key={i}>
                    <CheckCircle2 size={16} color="var(--green)" />
                    {s}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {r.style?.length > 0 && (
            <div className="card">
              <h3 className="mb">{t('c.style')}</h3>
              <ul className="list">
                {r.style.map((s: string, i: number) => (
                  <li key={i}>
                    <span style={{ color: 'var(--blue-500)' }}>●</span>
                    {s}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {r.growth?.length > 0 && (
            <div className="card">
              <h3 className="mb">{t('c.growth')}</h3>
              <ul className="list">
                {r.growth.map((s: string, i: number) => (
                  <li key={i}>
                    <span style={{ color: '#c49000' }}>↗</span>
                    {s}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {r.usage && (
            <details className="card">
              <summary className="small strong" style={{ cursor: 'pointer' }}>
                {t('c.rights')}
              </summary>
              <p className="small muted" style={{ margin: '8px 0 0' }}>
                {r.usage}
              </p>
            </details>
          )}
          <p className="tiny muted" style={{ textAlign: 'center' }}>
            {t('c.poweredBy')}
          </p>
          {req && (
            <Modal
              open
              onClose={() => setReq(null)}
              title={t(`req.kind.${req}`)}
              footer={
                <>
                  <button className="btn secondary" onClick={() => setReq(null)}>
                    {t('common.cancel')}
                  </button>
                  <button className="btn" onClick={sendReq}>
                    {t('common.confirm')}
                  </button>
                </>
              }
            >
              <Field label={t('c.reqMessage')}>
                <textarea className="textarea" value={msg} onChange={(e) => setMsg(e.target.value)} />
              </Field>
            </Modal>
          )}
        </>
      )}
    </Shell>
  );
}
