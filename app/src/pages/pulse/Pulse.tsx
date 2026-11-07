import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Check, HeartPulse, LifeBuoy, Lock, ShieldCheck } from 'lucide-react';
import { api, legalUrl } from '../../lib/api';
import { useI18n, type Lang } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { Alert, ErrorBox, Field, Loading, Logo } from '../../components/ui';

const pub = <T,>(path: string, opts: any = {}) => api<T>(path, { ...opts, auth: false });
const toneOf = (v?: number | null) => (v == null ? '' : v >= 70 ? 'green' : v >= 50 ? 'amber' : 'red');

export function PShell({ children, title, progress, foot }: { children: ReactNode; title?: string; progress?: number; foot?: ReactNode }) {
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
              <button key={l} className={lang === l ? 'on' : ''} onClick={() => setLang(l)}>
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

export function Privacy({ items }: { items: string[] }) {
  const { t } = useI18n();
  return (
    <>
      <ul className="pprivacy">
        {items.map((x, i) => (
          <li key={i}>
            <ShieldCheck size={16} />
            <span>{x}</span>
          </li>
        ))}
      </ul>
      <p className="tiny" style={{ margin: '12px 0 0' }}>
        <a href={legalUrl('employee-notice')} target="_blank" rel="noreferrer">
          {t('p.noticeDoc')}
        </a>
      </p>
    </>
  );
}

export function HelpForm({ options, hasManager, emergency, emergencyNote, value, onChange, allowNo = true }: { options: any; hasManager: boolean; emergency: string; emergencyNote?: string; value: any; onChange: (v: any) => void; allowNo?: boolean }) {
  const { t } = useI18n();
  const set = (k: string, v: any) => onChange({ ...value, [k]: v });
  const recips = options.recipients.filter((r: any) => r.value !== 'manager' || hasManager);
  return (
    <div className="stack" style={{ gap: 14 }}>
      <div className="opts">
        {[
          ...(allowNo ? [['no', t('p.helpNo')]] : []),
          ['anonymous', t('p.helpAnon')],
          ['contact', t('p.helpContact')],
        ].map(([k, label]) => (
          <button key={k} type="button" className={`opt ${value.need === k ? 'on' : ''}`} onClick={() => set('need', k)}>
            <span className="radio" />
            {label}
          </button>
        ))}
      </div>
      {value.need && value.need !== 'no' && (
        <>
          <Field label={t('p.helpTopic')}>
            <div className="pchips">
              {options.topics.map((o: any) => (
                <button key={o.value} type="button" className={`pchip ${value.topic === o.value ? 'on' : ''}`} onClick={() => set('topic', o.value)}>
                  {o.label}
                </button>
              ))}
            </div>
          </Field>
          {value.topic === 'safety' && (
            <Alert kind="danger">
              {emergency}
              {emergencyNote && (
                <>
                  <br />
                  <b>{emergencyNote}</b>
                </>
              )}
            </Alert>
          )}
          <Field label={t('p.helpTo')}>
            <div className="pchips">
              {recips.map((o: any) => (
                <button key={o.value} type="button" className={`pchip ${value.recipient === o.value ? 'on' : ''}`} onClick={() => set('recipient', o.value)}>
                  {o.label}
                </button>
              ))}
            </div>
          </Field>
          {value.need === 'contact' && (
            <Field label={t('p.helpWhen')}>
              <div className="pchips">
                {options.urgency
                  .filter((o: any) => o.value !== 'none')
                  .map((o: any) => (
                    <button key={o.value} type="button" className={`pchip ${value.urgency === o.value ? 'on' : ''}`} onClick={() => set('urgency', o.value)}>
                      {o.label}
                    </button>
                  ))}
              </div>
            </Field>
          )}
          <Field label={t('p.helpComment')} hint={value.need === 'anonymous' ? t('p.helpAnonHint') : undefined}>
            <textarea className="textarea" maxLength={1000} value={value.comment || ''} onChange={(e) => set('comment', e.target.value)} />
          </Field>
        </>
      )}
    </div>
  );
}

export function Bars({ indices, labels, prev }: { indices: Record<string, number>; labels: Record<string, string>; prev?: Record<string, number> }) {
  const keys = Object.keys(labels).filter((k) => indices[k] != null);
  return (
    <div className="pbars">
      {keys.map((k) => {
        const v = indices[k];
        const d = prev && prev[k] != null ? v - prev[k] : null;
        return (
          <div key={k} className="pbar">
            <div className="row between">
              <span className="small">{labels[k]}</span>
              <span className="small strong">
                {Math.round(v)}
                {d != null && Math.abs(d) >= 1 && <span className={`hdelta ${d > 0 ? 'up' : 'down'}`}> {d > 0 ? '▲' : '▼'}{Math.abs(Math.round(d))}</span>}
              </span>
            </div>
            <div className={`hbar ${toneOf(v)}`}>
              <i style={{ width: `${Math.max(3, v)}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

type Step = { kind: 'q'; item: any; section: string } | { kind: 'help' };

export default function Pulse() {
  const { token = '' } = useParams();
  const { t, lang, setLang } = useI18n();
  const key = `lcv.p.${token}`;
  const q = useQuery({ queryKey: ['pulse', token, lang], queryFn: () => pub<any>(`public/p/${token}?lang=${lang}`), retry: false });
  const [answers, setAnswers] = useState<Record<string, number | null>>(() => {
    try {
      return JSON.parse(localStorage.getItem(key) || '{}');
    } catch {
      return {};
    }
  });
  const [i, setI] = useState(-1);
  const [help, setHelp] = useState<any>({ need: '', recipient: 'hr', urgency: '3days' });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [done, setDone] = useState<any>(null);

  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify(answers));
    } catch {
      /* приватный режим */
    }
  }, [answers, key]);
  useEffect(() => {
    if (q.data && !sessionStorage.getItem('lcv.p.lang')) {
      sessionStorage.setItem('lcv.p.lang', '1');
      if (q.data.default_language !== lang) setLang(q.data.default_language);
    }
  }, [q.data]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => window.scrollTo({ top: 0 }), [i]);

  const steps: Step[] = useMemo(() => {
    if (!q.data) return [];
    const s = q.data.survey;
    return [
      ...s.core.map((it: any) => ({ kind: 'q' as const, item: it, section: t('p.core') })),
      ...s.block.items.map((it: any) => ({ kind: 'q' as const, item: it, section: s.block.title })),
      ...(s.custom || []).map((it: any) => ({ kind: 'q' as const, item: it, section: t('p.ownSection') })),
      { kind: 'help' as const },
    ];
  }, [q.data, t]);

  if (q.isLoading) return <Loading />;
  if (q.error)
    return (
      <PShell>
        <ErrorBox error={q.error} />
      </PShell>
    );
  const d = q.data;
  const meLink = `/me/${d.me}`;

  if (done || d.state === 'done')
    return (
      <PShell title={d.org}>
        <div className="hero-cand">
          <div className="pdone">
            <Check size={26} />
          </div>
          <h1 className="display" style={{ margin: '12px 0 6px', fontSize: 26 }}>
            {t('p.thanks')}
          </h1>
          <p style={{ margin: 0 }}>{d.preview ? t('p.previewDone') : t('p.thanksLead')}</p>
        </div>
        {done?.personal && Object.keys(done.personal).length > 0 && (
          <div className="card">
            <h3 style={{ marginTop: 0 }}>{t('p.yourResult')}</h3>
            <p className="small muted">{t('p.yourResultHelp')}</p>
            <Bars indices={done.personal} labels={done.labels} />
          </div>
        )}
        {!d.preview && (
          <Link className="btn lg" to={meLink}>
            {t('p.toMyPage')}
          </Link>
        )}
      </PShell>
    );

  if (d.state === 'closed')
    return (
      <PShell title={d.org}>
        <div className="card">
          <h2 style={{ marginTop: 0 }}>{t('p.closed')}</h2>
          <p className="muted">{t('p.closedLead')}</p>
          <Link className="btn" to={meLink}>
            {t('p.toMyPage')}
          </Link>
        </div>
      </PShell>
    );

  if (i < 0)
    return (
      <PShell
        title={d.org}
        foot={
          <button className="btn lg" style={{ width: '100%' }} onClick={() => setI(Math.min(Object.keys(answers).length, steps.length - 1))}>
            {Object.keys(answers).length ? t('p.continue') : t('p.start')}
          </button>
        }
      >
        <div className="hero-cand">
          <span className="section-pill" style={{ background: 'rgba(255,255,255,.12)', color: '#fff' }}>
            <HeartPulse size={14} /> {d.preview ? t('p.previewPill') : t('p.pill', { n: d.cycle })}
          </span>
          <h1 className="display" style={{ margin: '14px 0 8px', fontSize: 26 }}>
            {d.name ? t('p.hello', { name: d.name }) : t('p.helloAnon')}
          </h1>
          <p style={{ margin: 0 }}>{t('p.introLead', { org: d.org })}</p>
          {!d.preview && (
            <p className="small" style={{ margin: '10px 0 0' }}>
              {t('p.until', { d: fmtDate(d.closes_at, lang) })}
            </p>
          )}
        </div>
        {d.preview && <Alert kind="yellow">{t('p.previewNote')}</Alert>}
        <div className="card">
          <h3 style={{ marginTop: 0 }}>
            <Lock size={16} style={{ verticalAlign: '-2px' }} /> {t('p.privacyTitle')}
          </h3>
          <Privacy items={d.privacy} />
        </div>
      </PShell>
    );

  const step = steps[i];
  const total = steps.length;
  const go = (n: number) => setI(Math.max(0, Math.min(total - 1, n)));
  const submit = async () => {
    setBusy(true);
    setErr('');
    try {
      const body: any = { answers };
      if (help.need === 'anonymous' || help.need === 'contact') {
        if (!help.topic) {
          setErr(t('p.pickTopic'));
          setBusy(false);
          return;
        }
        body.help = help;
      }
      const r = await pub<any>(`public/p/${token}/submit`, { method: 'POST', body });
      try {
        localStorage.removeItem(key);
      } catch {
        /* ignore */
      }
      setDone(r);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (step.kind === 'help')
    return (
      <PShell
        title={d.org}
        progress={100}
        foot={
          <div className="row" style={{ gap: 10 }}>
            <button className="btn secondary lg" onClick={() => go(i - 1)} aria-label={t('common.back')}>
              <ArrowLeft size={18} />
            </button>
            <button className="btn lg" style={{ flex: 1 }} onClick={submit} disabled={busy || !help.need}>
              {t('p.send')}
            </button>
          </div>
        }
      >
        <span className="section-pill">
          <LifeBuoy size={14} /> {t('p.helpPill')}
        </span>
        <div className="q-text">{t('p.helpQ')}</div>
        {err && <Alert kind="danger">{err}</Alert>}
        <HelpForm options={d.survey.help} hasManager={d.has_manager} emergency={d.emergency} emergencyNote={d.emergency_note} value={help} onChange={setHelp} />
      </PShell>
    );

  const it = step.item;
  const val = answers[it.code];
  const pick = (v: number | null) => {
    setAnswers({ ...answers, [it.code]: v });
    setTimeout(() => go(i + 1), 170);
  };
  return (
    <PShell
      title={d.org}
      progress={Math.round((100 * i) / total)}
      foot={
        <div className="row" style={{ gap: 10 }}>
          <button className="btn secondary lg" onClick={() => go(i - 1)} disabled={i === 0} aria-label={t('common.back')}>
            <ArrowLeft size={18} />
          </button>
          <span className="small muted" style={{ flex: 1, textAlign: 'center' }}>
            {i + 1} / {total - 1}
          </span>
          {it.code in answers && (
            <button className="btn secondary lg" onClick={() => go(i + 1)}>
              {t('common.next')}
            </button>
          )}
        </div>
      }
    >
      <span className="section-pill">{step.section}</span>
      <div className="q-text">{it.text}</div>
      <div className="small muted">{t('p.period')}</div>
      <div className="likert">
        {d.survey.scale.map((label: string, k: number) => (
          <button key={k} type="button" className={`opt ${val === k + 1 ? 'on' : ''}`} onClick={() => pick(k + 1)}>
            <span className="radio" />
            {label}
          </button>
        ))}
        {it.skip && (
          <button type="button" className={`opt opt--skip ${it.code in answers && val === null ? 'on' : ''}`} onClick={() => pick(null)}>
            <span className="radio" />
            {it.skip_label}
          </button>
        )}
      </div>
    </PShell>
  );
}
