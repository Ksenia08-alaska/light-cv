import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { ErrorBox, Loading } from '../../components/ui';

export default function Audit() {
  const { t, lang } = useI18n();
  const [page, setPage] = useState(1);
  const q = useQuery({ queryKey: ['audit', page], queryFn: () => api<any>(`org/audit?page=${page}`) });
  return (
    <>
      <div className="page-head">
        <h1>{t('audit.title')}</h1>
      </div>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorBox error={q.error} />
      ) : (
        <>
          <div className="table-wrap">
            <table className="table" style={{ fontSize: 13 }}>
              <thead>
                <tr>
                  <th>{t('audit.when')}</th>
                  <th>{t('audit.who')}</th>
                  <th>{t('audit.what')}</th>
                  <th>{t('audit.object')}</th>
                  <th>IP</th>
                </tr>
              </thead>
              <tbody>
                {q.data.results.map((r: any) => (
                  <tr key={r.id}>
                    <td className="nowrap">{fmtDate(r.at, lang, true)}</td>
                    <td>{r.actor || '—'}</td>
                    <td>
                      <code>{r.action}</code>
                      {Object.keys(r.data || {}).length > 0 && <div className="tiny muted" style={{ maxWidth: 420, overflow: 'hidden', textOverflow: 'ellipsis' }}>{JSON.stringify(r.data)}</div>}
                    </td>
                    <td className="small">
                      {r.object_type} {r.object_id}
                    </td>
                    <td className="tiny muted">{r.ip}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="row mt">
            <button className="btn sm secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              ←
            </button>
            <span className="small">
              {page} / {q.data.pages || 1}
            </span>
            <button className="btn sm secondary" disabled={page >= q.data.pages} onClick={() => setPage(page + 1)}>
              →
            </button>
          </div>
        </>
      )}
    </>
  );
}
