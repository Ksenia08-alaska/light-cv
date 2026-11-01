import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Check, Eye, Sprout } from 'lucide-react';
import { api, legalUrl } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { Alert, ErrorBox, Field, Loading } from '../../components/ui';
import { PShell } from './Pulse';

const pub = <T,>(path: string, opts: any = {}) => api<T>(path, { ...opts, auth: false });

/** Опрос адаптации новичка (7/30/90/180 дней). Не анонимный — об этом сказано до начала. */
export default function Adapt() {
  const { token = '' } = useParams();
  const { t, lang, setLang } = useI18n();
  const q = useQuery({ queryKey: ['adapt', token, lang], queryFn: () => pub<any>(`public/a/${token}?lang=${lang}`), retry: false });
  const [i, setI] = useState(-1);
  const [answers, setAnswers] = useState<Record<string, number | null>>({});
  const [comment, setComment] = useState('');
  const [contact, setContact] = useState('none');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (q.data && !sessionStorage.getItem('lcv.p.lang')) {
      sessionStorage.setItem('lcv.p.lang', '1');
      if (q.data.default_language !== lang) setLang(q.data.default_language);
    }
  }, [q.data]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => window.scrollTo({ top: 0 }), [i]);

  if (q.isLoading) return <Loading />;
  if (q.error)
    return (
      <PShell>
        <ErrorBox error={q.error} />
      </PShell>
    );
  const d = q.data;
  const items = d.form.items as any[];
  const total = items.length + 1;

  if (done || d.state === 'done' || d.state === 'expired')
    return (
      <PShell title={d.org}>
        <div className="hero-cand">
          {d.state === 'expired' && !done ? (
            <h1 className="display" style={{ margin: 0, fontSize: 24 }}>
              {t('a.expired')}
            </h1>
          ) : (
            <>
              <div className="pdone">
                <Check size={26} />
              </div>
              <h1 className="display" style={{ margin: '12px 0 6px', fontSize: 26 }}>
                {t('p.thanks')}
              </h1>
              <p style={{ margin: 0 }}>{t('a.thanksLead')}</p>
            </>
          )}
        </div>
        <Link className="btn lg" to={`/me/${d.me}`}>
          {t('p.toMyPage')}
        </Link>
      </PShell>
    );

  if (i < 0)
    return (
      <PShell
        title={d.org}
        foot={
          <button className="btn lg" style={{ width: '100%' }} onClick={() => setI(0)}>
            {t('p.start')}
          </button>
        }
      >
        <div className="hero-cand">
          <span className="section-pill" style={{ background: 'rgba(255,255,255,.12)', color: '#fff' }}>
            <Sprout size={14} /> {d.form.title}
          </span>
          <h1 className="display" style={{ margin: '14px 0 8px', fontSize: 26 }}>
            {t('a.hello', { name: d.name })}
          </h1>
          <p style={{ margin: 0 }}>{t('a.lead', { n: items.length })}</p>
        </div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>
            <Eye size={16} style={{ verticalAlign: '-2px' }} /> {t('a.whoSees')}
          </h3>
          <p className="small" style={{ margin: 0 }}>
            {d.note}
          </p>
          <p className="tiny" style={{ margin: '10px 0 0' }}>
            <a href={legalUrl('employee-notice')} target="_blank" rel="noreferrer">
              {t('p.noticeDoc')}
            </a>
          </p>
        </div>
      </PShell>
    );

  const go = (n: number) => setI(Math.max(0, Math.min(total - 1, n)));
  const submit = async () => {
    setBusy(true);
    setErr('');
    try {
      await pub(`public/a/${token}/submit`, { method: 'POST', body: { answers, comment, contact } });
      setDone(true);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (i === total - 1)
    return (
      <PShell
        title={d.org}
        progress={100}
        foot={
          <div className="row" style={{ gap: 10 }}>
            <button className="btn secondary lg" onClick={() => go(i - 1)} aria-label={t('common.back')}>
              <ArrowLeft size={18} />
            </button>
            <button className="btn lg" style={{ flex: 1 }} onClick={submit} disabled={busy}>
              {t('p.send')}
            </button>
          </div>
        }
      >
        {err && <Alert kind="danger">{err}</Alert>}
        <Field label={d.form.open}>
          <textarea className="textarea" maxLength={1500} value={comment} onChange={(e) => setComment(e.target.value)} />
        </Field>
        <div className="q-text" style={{ fontSize: 18 }}>
          {t('a.talk')}
        </div>
        <div className="opts">
          {d.form.contact
            .filter((o: any) => o.value !== 'manager' || d.has_manager)
            .map((o: any) => (
              <button key={o.value} type="button" className={`opt ${contact === o.value ? 'on' : ''}`} onClick={() => setContact(o.value)}>
                <span className="radio" />
                {o.label}
              </button>
            ))}
        </div>
      </PShell>
    );

  const it = items[i];
  const val = answers[it.code];
  const pick = (v: number | null) => {
    setAnswers({ ...answers, [it.code]: v });
    setTimeout(() => go(i + 1), 170);
  };
  const scale = [t('a.s1'), t('a.s2'), t('a.s3'), t('a.s4'), t('a.s5')];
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
            {i + 1} / {items.length}
          </span>
          {it.code in answers && (
            <button className="btn secondary lg" onClick={() => go(i + 1)}>
              {t('common.next')}
            </button>
          )}
        </div>
      }
    >
      <span className="section-pill">{d.form.title}</span>
      <div className="q-text">{it.text}</div>
      <div className="likert">
        {scale.map((label, k) => (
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
