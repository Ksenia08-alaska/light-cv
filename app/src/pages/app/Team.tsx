import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Copy, Mail, Plus } from 'lucide-react';
import { api, ApiError } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { copy, fmtDate } from '../../lib/format';
import { Alert, ErrorBox, Field, Loading, Modal, useToast } from '../../components/ui';

export default function Team() {
  const { t, lang } = useI18n();
  const { can, me } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ['members'], queryFn: () => api<any>('org/members') });
  const manage = can('manage_team');
  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: any }) => api(`org/members/${id}`, { method: 'PATCH', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['members'] }),
    onError: (e: any) => toast(e.message, 'error'),
  });
  const inv = useMutation({
    mutationFn: ({ id, method }: { id: number; method: string }) => api(`org/invitations/${id}`, { method }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['members'] });
      toast(t('common.saved'));
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const roles = q.data.roles.filter((r: any) => r.value !== 'owner' || me?.role === 'owner');
  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('members.title')}</h1>
          <p style={{ maxWidth: 720 }}>{t('members.rolesHelp')}</p>
        </div>
        {manage && (
          <button className="btn" onClick={() => setOpen(true)}>
            <Plus size={18} />
            {t('members.invite')}
          </button>
        )}
      </div>
      <div className="table-wrap mb">
        <table className="table">
          <thead>
            <tr>
              <th>{t('auth.fullName')}</th>
              <th>Email</th>
              <th>{t('q.role')}</th>
              <th>{t('members.lastLogin')}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {q.data.members.map((m: any) => {
              const self = m.user_id === me?.user.id;
              return (
                <tr key={m.id} style={!m.is_active ? { opacity: 0.5 } : undefined}>
                  <td>
                    <b>{m.full_name || '—'}</b> {self && <span className="badge">{t('members.you')}</span>}
                    {!m.is_active && <span className="badge red">{t('members.disabled')}</span>}
                  </td>
                  <td className="small">{m.email}</td>
                  <td>
                    {manage && !self && (m.role !== 'owner' || me?.role === 'owner') ? (
                      <select className="select" style={{ width: 'auto' }} value={m.role} onChange={(e) => update.mutate({ id: m.id, body: { role: e.target.value } })}>
                        {roles.map((r: any) => (
                          <option key={r.value} value={r.value}>
                            {t(`role.${r.value}`)}
                          </option>
                        ))}
                      </select>
                    ) : (
                      t(`role.${m.role}`)
                    )}
                  </td>
                  <td className="small">{fmtDate(m.last_login, lang, true)}</td>
                  <td className="num">
                    {manage && !self && m.role !== 'owner' && (
                      <button className="btn sm ghost" onClick={() => update.mutate({ id: m.id, body: { is_active: !m.is_active } })}>
                        {m.is_active ? t('members.disable') : t('members.enable')}
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {q.data.invitations.length > 0 && (
        <div className="card">
          <h3 className="mb">{t('members.pending')}</h3>
          <div className="stack" style={{ gap: 10 }}>
            {q.data.invitations.map((i: any) => (
              <div key={i.id} className="row between">
                <div>
                  <b>{i.email}</b> · <span className="small">{t(`role.${i.role}`)}</span>
                  <div className="tiny muted">{i.expired ? t('members.expired') : fmtDate(i.expires_at, lang)}</div>
                </div>
                {manage && (
                  <div className="row" style={{ gap: 6 }}>
                    <button className="btn sm ghost" onClick={() => copy(i.link).then(() => toast(t('common.copied')))}>
                      <Copy size={14} />
                    </button>
                    <button className="btn sm secondary" onClick={() => inv.mutate({ id: i.id, method: 'POST' })}>
                      <Mail size={14} />
                      {t('members.resend')}
                    </button>
                    <button className="btn sm danger" onClick={() => inv.mutate({ id: i.id, method: 'DELETE' })}>
                      {t('members.revoke')}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
      {open && <InviteModal roles={roles.filter((r: any) => r.value !== 'owner')} onClose={() => setOpen(false)} />}
    </>
  );
}

function InviteModal({ roles, onClose }: { roles: any[]; onClose: () => void }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('recruiter');
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const send = useMutation({
    mutationFn: () => api('org/invitations', { method: 'POST', body: { email, role } }),
    onSuccess: (d) => {
      setRes(d);
      qc.invalidateQueries({ queryKey: ['members'] });
    },
    onError: (e: any) => setErr(e),
  });
  return (
    <Modal
      open
      onClose={onClose}
      title={t('members.inviteTitle')}
      footer={
        res ? (
          <button className="btn" onClick={onClose}>
            {t('common.close')}
          </button>
        ) : (
          <>
            <button className="btn secondary" onClick={onClose}>
              {t('common.cancel')}
            </button>
            <button className="btn" disabled={!email || send.isPending} onClick={() => send.mutate()}>
              {t('members.invite')}
            </button>
          </>
        )
      }
    >
      {res ? (
        <>
          <Alert kind="ok">{t('members.linkNote')}</Alert>
          <div className="linkbox">
            <span>{res.link}</span>
            <button className="btn sm secondary" onClick={() => copy(res.link)}>
              <Copy size={14} />
            </button>
          </div>
        </>
      ) : (
        <>
          {err && <Alert kind="danger">{err.fieldError('email') || err.fieldError('role') || err.message}</Alert>}
          <Field label="Email">
            <input className="input" type="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Field label={t('q.role')}>
            <select className="select" value={role} onChange={(e) => setRole(e.target.value)}>
              {roles.map((r: any) => (
                <option key={r.value} value={r.value}>
                  {t(`role.${r.value}`)}
                </option>
              ))}
            </select>
          </Field>
        </>
      )}
    </Modal>
  );
}
