import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Laptop, Smartphone } from 'lucide-react';
import { fmtDate } from '../../lib/format';
import { api, ApiError, tokens } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { Alert, Field, Seg, Switch, Tabs, useToast } from '../../components/ui';
import { BillingPanel } from './Credits';

type Tab = 'org' | 'profile' | 'plan';

export default function Settings() {
  const { t } = useI18n();
  const [sp, setSp] = useSearchParams();
  const tab = (sp.get('tab') as Tab) || 'org';
  return (
    <>
      <div className="page-head">
        <h1>{t('settings.title')}</h1>
      </div>
      <Tabs
        tabs={[
          { key: 'org', label: t('settings.org') },
          { key: 'profile', label: t('settings.profile') },
          { key: 'plan', label: t('settings.plan') },
        ]}
        value={tab}
        onChange={(v) => setSp({ tab: v }, { replace: true })}
      />
      <div style={{ maxWidth: 720 }}>
        {tab === 'org' && <OrgTab />}
        {tab === 'profile' && <ProfileTab />}
        {tab === 'plan' && <PlanTab />}
      </div>
    </>
  );
}

function OrgTab() {
  const { t } = useI18n();
  const { me, can, refresh } = useAuth();
  const toast = useToast();
  const org = me!.organization!;
  const [f, setF] = useState({ name: org.name, country: org.country, website: org.website, data_retention_days: org.data_retention_days, ai_enabled: org.ai_enabled, notify_new_applications: org.notify_new_applications, reply_to_email: org.reply_to_email || '' });
  const [err, setErr] = useState<ApiError | null>(null);
  const save = useMutation({
    mutationFn: () => api('org', { method: 'PATCH', body: f }),
    onSuccess: () => {
      refresh();
      toast(t('common.saved'));
    },
    onError: (e: any) => setErr(e),
  });
  const ro = !can('manage_org');
  return (
    <div className="card stack">
      {err && <Alert kind="danger">{err.fieldError('data_retention_days') || err.message}</Alert>}
      <Field label={t('auth.company')}>
        <input className="input" disabled={ro} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
      </Field>
      <div className="form-grid">
        <Field label={t('auth.country')}>
          <input className="input" disabled={ro} value={f.country} onChange={(e) => setF({ ...f, country: e.target.value })} />
        </Field>
        <Field label={t('settings.website')}>
          <input className="input" disabled={ro} value={f.website} onChange={(e) => setF({ ...f, website: e.target.value })} />
        </Field>
      </div>
      <Field label={t('settings.retention')} hint={t('settings.retentionHint')}>
        <select className="input" disabled={ro} value={f.data_retention_days} onChange={(e) => setF({ ...f, data_retention_days: Number(e.target.value) })}>
          {[0, 180, 365, 730].concat([0, 180, 365, 730].includes(f.data_retention_days) ? [] : [f.data_retention_days]).map((d) => (
            <option key={d} value={d}>
              {d === 0 ? t('settings.retentionKeep') : t('settings.retentionDays', { n: d })}
            </option>
          ))}
        </select>
      </Field>
      <Switch checked={f.ai_enabled} onChange={(v) => !ro && setF({ ...f, ai_enabled: v })} label={t('settings.ai')} />
      <Field label={t('settings.replyTo')} hint={t('settings.replyToHint')} error={err?.fieldError('reply_to_email')}>
        <input className="input" type="email" disabled={ro} value={f.reply_to_email} placeholder="hr@company.com" onChange={(e) => setF({ ...f, reply_to_email: e.target.value })} />
      </Field>
      <Switch checked={f.notify_new_applications} onChange={(v) => !ro && setF({ ...f, notify_new_applications: v })} label={t('settings.notifyNew')} />
      {!ro && (
        <button className="btn" style={{ justifySelf: 'start' }} disabled={save.isPending} onClick={() => save.mutate()}>
          {t('common.save')}
        </button>
      )}
    </div>
  );
}

function ProfileTab() {
  const { t, lang, setLang } = useI18n();
  const { me, refresh } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(me!.user.full_name);
  const [pw, setPw] = useState({ old_password: '', new_password: '' });
  const [err, setErr] = useState<ApiError | null>(null);
  const qc = useQueryClient();
  useEffect(() => setName(me!.user.full_name), [me]);
  const save = useMutation({
    mutationFn: () => api('auth/me', { method: 'PATCH', body: { full_name: name, language: lang } }),
    onSuccess: () => {
      refresh();
      toast(t('common.saved'));
    },
  });
  const change = useMutation({
    mutationFn: () => api<any>('auth/change-password', { method: 'POST', body: pw }),
    onSuccess: (d) => {
      tokens.set(d.access, d.refresh);
      qc.invalidateQueries({ queryKey: ['devices'] });
      setPw({ old_password: '', new_password: '' });
      setErr(null);
      toast(t('common.saved'));
    },
    onError: (e: any) => setErr(e),
  });
  return (
    <div className="stack">
      <div className="card stack">
        <Field label={t('auth.fullName')}>
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Email">
          <input className="input" disabled value={me!.user.email} />
        </Field>
        <Field label={t('settings.language')}>
          <Seg value={lang} onChange={(l) => setLang(l)} options={[{ value: 'ru', label: 'Русский' }, { value: 'en', label: 'English' }]} />
        </Field>
        <button className="btn" style={{ justifySelf: 'start' }} onClick={() => save.mutate()}>
          {t('common.save')}
        </button>
      </div>
      <div className="card stack">
        <h3>{t('settings.password')}</h3>
        {err && <Alert kind="danger">{err.fieldError('old_password') || err.fieldError('non_field_errors') || err.message}</Alert>}
        <Field label={t('settings.oldPassword')}>
          <input className="input" type="password" value={pw.old_password} onChange={(e) => setPw({ ...pw, old_password: e.target.value })} autoComplete="current-password" />
        </Field>
        <Field label={t('auth.newPassword')} hint={t('auth.passwordHint')}>
          <input className="input" type="password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} autoComplete="new-password" />
        </Field>
        <button className="btn secondary" style={{ justifySelf: 'start' }} disabled={!pw.old_password || pw.new_password.length < 8} onClick={() => change.mutate()}>
          {t('auth.setPassword')}
        </button>
      </div>
      <Devices />
    </div>
  );
}

type Dev = { id: number; name: string; ip: string | null; last_seen: string; current: boolean };

function Devices() {
  const { t, lang } = useI18n();
  const toast = useToast();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['devices'], queryFn: () => api<Dev[]>('auth/devices') });
  const out = useMutation({
    mutationFn: (id: number) => api(`auth/devices/${id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['devices'] }),
    onError: (e: any) => toast(e.message, 'error'),
  });
  const others = useMutation({
    mutationFn: () => api('auth/devices/revoke-others', { method: 'POST' }),
    onSuccess: () => {
      toast(t('dev.outDone'));
      qc.invalidateQueries({ queryKey: ['devices'] });
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  const rows = q.data || [];
  const hasOthers = rows.some((d) => !d.current);
  return (
    <div className="card stack">
      <div>
        <h3>{t('dev.title')}</h3>
        <p className="small muted" style={{ margin: '4px 0 0' }}>
          {t('dev.lead')}
        </p>
      </div>
      <ul className="devs">
        {rows.map((d) => {
          const mobile = /iPhone|iPad|Android/.test(d.name);
          const Icon = mobile ? Smartphone : Laptop;
          return (
            <li key={d.id} className={d.current ? 'is-current' : ''}>
              <span className="devs__icon" aria-hidden="true">
                <Icon size={18} />
              </span>
              <span className="devs__txt">
                <b>
                  {d.name}
                  {d.current && <span className="badge green">{t('dev.current')}</span>}
                </b>
                <span className="tiny muted">
                  {t('dev.last', { d: fmtDate(d.last_seen, lang, true) })}
                  {d.ip ? ` · ${d.ip}` : ''}
                </span>
              </span>
              {!d.current && (
                <button className="btn sm secondary" disabled={out.isPending} onClick={() => out.mutate(d.id)}>
                  {t('dev.out')}
                </button>
              )}
            </li>
          );
        })}
      </ul>
      {q.isSuccess && !hasOthers && <p className="tiny muted" style={{ margin: 0 }}>{t('dev.none')}</p>}
      {hasOthers && (
        <button className="btn secondary" style={{ justifySelf: 'start' }} disabled={others.isPending} onClick={() => others.mutate()}>
          {t('dev.outOthers')}
        </button>
      )}
    </div>
  );
}

function PlanTab() {
  return <BillingPanel />;
}
