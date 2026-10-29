import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { HeartPulse, LifeBuoy, Lock } from 'lucide-react';
import { api } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { Alert, ErrorBox, Loading, Modal, useToast } from '../../components/ui';
import { Spark } from '../../components/charts';
import { Bars, HelpForm, PShell, Privacy } from './Pulse';

const pub = <T,>(path: string, opts: any = {}) => api<T>(path, { ...opts, auth: false });

export default function Me() {
  const { token = '' } = useParams();
  const { t, lang, setLang } = useI18n();
  const toast = useToast();
  const q = useQuery({ queryKey: ['me-pulse', token, lang], queryFn: () => pub<any>(`public/me/${token}?lang=${lang}`), retry: false });
  const [open, setOpen] = useState(false);
  const [help, setHelp] = useState<any>({ need: 'anonymous', recipient: 'hr', urgency: '3days' });
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (q.data && !sessionStorage.getItem('lcv.p.lang')) {
      sessionStorage.setItem('lcv.p.lang', '1');
      if (q.data.default_language !== lang) setLang(q.data.default_language);
    }
  }, [q.data]); // eslint-disable-line react-hooks/exhaustive-deps

  if (q.isLoading) return <Loading />;
  if (q.error)
    return (
      <PShell>
        <ErrorBox error={q.error} />
      </PShell>
    );
  const d = q.data;
  const hist = d.history as any[];
  const last = hist[hist.length - 1];
  const prev = hist.length > 1 ? hist[hist.length - 2] : null;

  const send = async () => {
    if (!help.topic) return setErr(t('p.pickTopic'));
    setBusy(true);
    setErr('');
    try {
      await pub(`public/me/${token}/help`, { method: 'POST', body: help });
      setOpen(false);
      setHelp({ need: 'anonymous', recipient: 'hr', urgency: '3days' });
      toast(t('p.helpSent'));
      q.refetch();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <PShell title={d.org}>
      <div className="hero-cand">
        <span className="section-pill" style={{ background: 'rgba(255,255,255,.12)', color: '#fff' }}>
          <HeartPulse size={14} /> {t('nav.health')}
        </span>
        <h1 className="display" style={{ margin: '14px 0 4px', fontSize: 26 }}>
          {d.name}
        </h1>
        <p style={{ margin: 0 }}>{[d.position, d.team, d.org].filter(Boolean).join(' · ')}</p>
        <div className="row" style={{ gap: 10, marginTop: 16, flexWrap: 'wrap' }}>
          {d.open_survey ? (
            <Link className="btn yellow" to={`/p/${d.open_survey}`}>
              {t('p.takeNow')}
            </Link>
          ) : (
            <span className="small" style={{ color: 'rgba(255,255,255,.75)' }}>
              {t('p.noOpen')}
            </span>
          )}
          {d.open_adaptation && (
            <Link className="btn yellow" to={`/a/${d.open_adaptation}`}>
              {t('a.takeNow')}
            </Link>
          )}
          <button className="btn secondary" onClick={() => setOpen(true)}>
            <LifeBuoy size={16} />
            {t('p.needHelp')}
          </button>
        </div>
        {d.open_survey && (
          <p className="tiny" style={{ margin: '10px 0 0', color: 'rgba(255,255,255,.65)' }}>
            {t('p.until', { d: fmtDate(d.open_closes_at, lang) })}
          </p>
        )}
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>{t('p.myTrend')}</h3>
        {!last ? (
          <p className="muted small">{t('p.noHistory')}</p>
        ) : (
          <>
            <p className="small muted">{t('p.myTrendHelp', { d: fmtDate(last.date, lang) })}</p>
            <Bars indices={last.indices} labels={d.labels} prev={prev?.indices} />
            {hist.length > 2 && (
              <div className="pspark">
                {Object.keys(d.labels)
                  .filter((k) => hist.filter((h) => h.indices[k] != null).length > 1)
                  .slice(0, 4)
                  .map((k) => (
                    <div key={k} className="pspark__item">
                      <span className="tiny muted">{d.labels[k]}</span>
                      <Spark points={hist.map((h) => h.indices[k] ?? null)} w={130} h={30} />
                    </div>
                  ))}
              </div>
            )}
          </>
        )}
      </div>

      {d.help.length > 0 && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>{t('p.myRequests')}</h3>
          <div className="stack" style={{ gap: 10 }}>
            {d.help.map((h: any) => (
              <div key={h.id} className="preq">
                <div className="row between">
                  <b className="small">{h.topic}</b>
                  <span className={`badge ${h.status === 'new' ? 'amber' : h.status === 'closed' ? 'green' : 'blue'}`}>{t(`h.hs.${h.status}`)}</span>
                </div>
                <div className="tiny muted">
                  {h.recipient} · {h.mode === 'anonymous' ? t('h.anonymous') : t('p.withContact')} · {fmtDate(h.created_at, lang)}
                </div>
                {h.reply && <p className="small" style={{ margin: '6px 0 0' }}>{h.reply}</p>}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        <h3 style={{ marginTop: 0 }}>
          <Lock size={16} style={{ verticalAlign: '-2px' }} /> {t('p.privacyTitle')}
        </h3>
        <Privacy items={d.privacy} />
        <p className="tiny muted" style={{ marginBottom: 0 }}>
          {d.emergency}
          {d.emergency_note && ` ${d.emergency_note}`}
        </p>
      </div>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={t('p.needHelp')}
        footer={
          <>
            <button className="btn secondary" onClick={() => setOpen(false)}>
              {t('common.cancel')}
            </button>
            <button className="btn" onClick={send} disabled={busy}>
              {t('p.sendHelp')}
            </button>
          </>
        }
      >
        {err && <Alert kind="danger">{err}</Alert>}
        <HelpForm options={d.help_options} hasManager={d.has_manager} emergency={d.emergency} emergencyNote={d.emergency_note} value={help} onChange={setHelp} allowNo={false} />
      </Modal>
    </PShell>
  );
}
