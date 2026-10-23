import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { UsersRound } from 'lucide-react';
import { api } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { Alert, Empty, ErrorBox, Fit, Loading } from '../../components/ui';

export default function Pool() {
  const { t, lang } = useI18n();
  const nav = useNavigate();
  const [role, setRole] = useState('');
  const q = useQuery({ queryKey: ['pool', role], queryFn: () => api<any>(`pool${role ? `?role=${role}` : ''}`) });
  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('pool.title')}</h1>
          <p>{t('pool.hint')}</p>
        </div>
        {q.data?.roles?.length > 0 && (
          <select className="select" style={{ width: 'auto', minWidth: 260 }} value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="">{t('pool.selectRole')}</option>
            {q.data.roles.map((r: any) => (
              <option key={r.id} value={r.id}>
                {r.title} — {r.campaign}
              </option>
            ))}
          </select>
        )}
      </div>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorBox error={q.error} />
      ) : !q.data.results.length ? (
        <div className="card">
          <Empty icon={<UsersRound size={34} />}>{t('pool.empty')}</Empty>
        </div>
      ) : (
        <>
          {role && (
            <div className="mb">
              <Alert>{t('cand.onlyInRole')}</Alert>
            </div>
          )}
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{t('cand.name')}</th>
                  {role && <th>{t('cand.fit')}</th>}
                  <th>{t('cand.cognitive')}</th>
                  <th>SJT</th>
                  <th>{t('nav.campaigns')}</th>
                  <th>{t('dash.submitted')}</th>
                </tr>
              </thead>
              <tbody>
                {q.data.results.map((r: any) => (
                  <tr key={r.id} className="click" onClick={() => nav(`/app/applications/${r.id}`)}>
                    <td>
                      <b>{r.candidate}</b>
                      <div className="row" style={{ gap: 4 }}>
                        {r.future_offers && <span className="badge green tiny">offers ✓</span>}
                        {r.stale && <span className="badge amber">{t('pool.stale')}</span>}
                      </div>
                    </td>
                    {role && (
                      <td>
                        <Fit value={r.fit} low={r.low} high={r.high} insufficient={r.insufficient} />
                      </td>
                    )}
                    <td>{r.cognitive != null ? `${Math.round(r.cognitive)}%` : '—'}</td>
                    <td>{r.interview != null ? `${Math.round(r.interview)}%` : '—'}</td>
                    <td className="small">{r.campaign}</td>
                    <td className="small nowrap">{fmtDate(r.submitted_at, lang)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
