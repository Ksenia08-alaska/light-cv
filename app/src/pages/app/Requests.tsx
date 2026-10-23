import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Inbox } from 'lucide-react';
import { api } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { Empty, ErrorBox, Loading, useToast } from '../../components/ui';

export default function Requests() {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ['requests'], queryFn: () => api<any[]>('org/data-requests') });
  const [resp, setResp] = useState<Record<number, string>>({});
  const upd = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) => api(`org/data-requests/${id}`, { method: 'PATCH', body: { status, response: resp[id] || '' } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['requests'] });
      toast(t('common.saved'));
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <>
      <div className="page-head">
        <h1>{t('req.title')}</h1>
      </div>
      {!q.data!.length ? (
        <div className="card">
          <Empty icon={<Inbox size={34} />}>{t('req.empty')}</Empty>
        </div>
      ) : (
        <div className="stack">
          {q.data!.map((r) => (
            <div key={r.id} className="card">
              <div className="row between">
                <div className="row">
                  <span className={`badge ${r.kind === 'deletion' ? 'red' : 'blue'}`}>{t(`req.kind.${r.kind}`)}</span>
                  <b>{r.candidate}</b>
                  <span className="small muted">
                    {r.contact} · {fmtDate(r.at, lang, true)}
                  </span>
                </div>
                <span className={`badge ${r.status === 'open' ? 'amber' : r.status === 'done' ? 'green' : ''}`}>{t(`req.status.${r.status}`)}</span>
              </div>
              {r.message && <p style={{ margin: '10px 0 0' }}>{r.message}</p>}
              {r.application_id && (
                <Link className="small" to={`/app/applications/${r.application_id}`}>
                  {t('common.open')} →
                </Link>
              )}
              {r.status === 'open' ? (
                <div className="stack mt" style={{ gap: 8 }}>
                  <input className="input" placeholder={t('req.response')} value={resp[r.id] || ''} onChange={(e) => setResp({ ...resp, [r.id]: e.target.value })} />
                  <div className="row">
                    <button className="btn sm" onClick={() => upd.mutate({ id: r.id, status: 'done' })}>
                      {t('req.markDone')}
                    </button>
                    <button className="btn sm secondary" onClick={() => upd.mutate({ id: r.id, status: 'declined' })}>
                      {t('req.decline')}
                    </button>
                  </div>
                </div>
              ) : (
                r.response && <p className="small muted">{r.response}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </>
  );
}
