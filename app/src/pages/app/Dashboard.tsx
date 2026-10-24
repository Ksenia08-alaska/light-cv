import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, ClipboardList, Plus, Sparkles } from 'lucide-react';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { Alert, Empty, ErrorBox, Fit, Loading } from '../../components/ui';
import { CreditsOut } from './Credits';

export default function Dashboard() {
  const { t, lang } = useI18n();
  const { me, can } = useAuth();
  const q = useQuery({ queryKey: ['dashboard'], queryFn: () => api<any>('dashboard') });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data;
  const name = (me?.user.full_name || '').split(' ')[0] || me?.user.email;
  const isNew = d.campaigns.active + d.campaigns.draft + d.campaigns.closed === 0;
  if (isNew)
    return (
      <div className="welcome card">
        <Sparkles size={30} color="#F7C948" />
        <h1>{t('welcome.title', { name: name || '' })}</h1>
        <p className="muted">{t('welcome.text')}</p>
        <ol className="welcome__steps">
          <li>{t('welcome.s1')}</li>
          <li>{t('welcome.s2')}</li>
          <li>{t('welcome.s3')}</li>
        </ol>
        {can('edit_campaigns') && (
          <Link className="btn lg" to="/app/campaigns/new">
            <Plus size={18} />
            {t('welcome.cta')}
          </Link>
        )}
      </div>
    );
  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('dash.hello', { name: name || '' })}</h1>
          <p>{me?.organization?.name}</p>
        </div>
        {can('edit_campaigns') && (
          <Link className="btn" to="/app/campaigns/new">
            <Plus size={18} />
            {t('camp.new')}
          </Link>
        )}
      </div>

      {me?.organization?.access_state === 'no_credits' && (
        <div className="mb">
          <CreditsOut />
        </div>
      )}
      <div className="grid-4 mb">
        <div className="card stat">
          <b>{d.campaigns.active}</b>
          <span>{t('dash.active')}</span>
        </div>
        <div className="card stat">
          <b>{d.candidates.submitted}</b>
          <span>
            {t('dash.submitted')} · {t('dash.started').toLowerCase()} {d.candidates.started}
          </span>
        </div>
        <div className="card stat">
          <b>{d.candidates.review}</b>
          <span>{t('dash.review')}</span>
        </div>
        <div className="card stat">
          <b>{d.conversion ?? '—'}{d.conversion != null && '%'}</b>
          <span>
            {t('dash.conversion')} · {t('dash.avgTime').toLowerCase()} {d.avg_minutes ?? '—'} {t('common.minutes')}
          </span>
        </div>
      </div>

      <div className="stack mb">
        {d.open_requests > 0 && (
          <Alert kind="yellow">
            <Link to="/app/requests">
              {t('dash.requests')}: <b>{d.open_requests}</b>
            </Link>
          </Alert>
        )}
        {d.candidates.integrity_review > 0 && (
          <Alert kind="warn">
            {t('dash.integrity')}: <b>{d.candidates.integrity_review}</b>
          </Alert>
        )}
        {d.ai_failed > 0 && <Alert kind="warn">{t('dash.aiFailed', { n: d.ai_failed })}</Alert>}
      </div>

      {d.active.length === 0 ? (
        <div className="card">
          <Empty
            icon={<Sparkles size={34} />}
            action={
              can('edit_campaigns') && (
                <Link className="btn" to="/app/campaigns/new">
                  <Plus size={18} />
                  {t('camp.new')}
                </Link>
              )
            }
          >
            {t('dash.noActive')}
          </Empty>
        </div>
      ) : (
        <div className="grid-2">
          {d.active.map((c: any) => (
            <div className="card" key={c.id}>
              <div className="card__head">
                <div style={{ minWidth: 0 }}>
                  <div className="row" style={{ gap: 8 }}>
                    <span className="badge blue">{t(`camp.kind.${c.kind}`)}</span>
                    <span className="tiny muted">{c.deadline ? `${t('camp.deadline')}: ${fmtDate(c.deadline, lang)}` : t('camp.noDeadline')}</span>
                  </div>
                  <h3 style={{ marginTop: 8 }}>
                    <Link to={`/app/campaigns/${c.id}`} style={{ color: 'inherit' }}>
                      {c.title}
                    </Link>
                  </h3>
                </div>
                <Link className="btn sm secondary" to={`/app/campaigns/${c.id}`}>
                  <ArrowRight size={16} />
                </Link>
              </div>
              <div className="row small muted mb" style={{ gap: 16 }}>
                <span>
                  {t('dash.started')}: <b style={{ color: 'var(--ink)' }}>{c.started}</b>
                </span>
                <span>
                  {t('dash.submitted')}: <b style={{ color: 'var(--ink)' }}>{c.submitted}</b>
                </span>
              </div>
              {c.roles.length > 0 && (
                <table className="table" style={{ fontSize: 13 }}>
                  <thead>
                    <tr>
                      <th style={{ paddingLeft: 0 }}>{t('camp.rolesSummary')}</th>
                      <th>{t('dash.strongest')}</th>
                      <th className="num hide-xs">{t('cand.fit')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {c.roles.map((r: any) => (
                      <tr key={r.id}>
                        <td style={{ paddingLeft: 0 }}>
                          {r.title}
                          <div className="tiny muted">
                            {r.filled}/{r.seats} {t('dash.seatsOpen')}
                          </div>
                        </td>
                        <td>
                          {r.best ? <Link to={`/app/applications/${r.best.application_id}`}>{r.best.candidate}</Link> : <span className="muted">—</span>}
                          {r.best && (
                            <div className="show-xs">
                              <Fit value={r.best.fit} />
                            </div>
                          )}
                        </td>
                        <td className="num hide-xs">{r.best ? <Fit value={r.best.fit} /> : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          ))}
        </div>
      )}
      <div className="row mt">
        <Link to="/app/campaigns" className="btn ghost">
          <ClipboardList size={16} />
          {t('nav.campaigns')}
        </Link>
      </div>
    </>
  );
}
