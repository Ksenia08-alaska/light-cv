import { Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ClipboardList, Plus } from 'lucide-react';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { Empty, ErrorBox, Loading } from '../../components/ui';

export function StatusBadge({ status }: { status: string }) {
  const { t } = useI18n();
  const cls = status === 'active' ? 'green' : status === 'draft' ? 'amber' : '';
  return (
    <span className={`badge ${cls}`}>
      <span className="dot" />
      {t(`camp.status.${status}`)}
    </span>
  );
}

export default function Campaigns() {
  const { t, lang } = useI18n();
  const { can } = useAuth();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ['campaigns'], queryFn: () => api<any[]>('campaigns') });
  return (
    <>
      <div className="page-head">
        <h1>{t('camp.title')}</h1>
        {can('edit_campaigns') && (
          <Link className="btn" to="/app/campaigns/new">
            <Plus size={18} />
            {t('camp.new')}
          </Link>
        )}
      </div>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorBox error={q.error} onRetry={() => q.refetch()} />
      ) : !q.data?.length ? (
        <div className="card">
          <Empty icon={<ClipboardList size={34} />}>{t('camp.empty')}</Empty>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>{t('wiz.titleLabel')}</th>
                <th>{t('settings.status')}</th>
                <th>{t('camp.rolesSummary')}</th>
                <th className="num">{t('dash.submitted')}</th>
                <th>{t('camp.deadline')}</th>
              </tr>
            </thead>
            <tbody>
              {q.data.map((c) => (
                <tr key={c.id} className="click" onClick={() => nav(`/app/campaigns/${c.id}`)}>
                  <td>
                    <b>{c.title}</b>
                    <div className="tiny muted">{t(`camp.kind.${c.kind}`)}</div>
                  </td>
                  <td>
                    <StatusBadge status={c.status} />
                  </td>
                  <td className="small">{c.roles.map((r: any) => r.title).join(', ') || '—'}</td>
                  <td className="num">
                    <b>{c.counts.submitted}</b>
                    <span className="muted"> / {c.counts.started}</span>
                  </td>
                  <td className="small nowrap">{c.deadline ? fmtDate(c.deadline, lang) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
