import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { api, ApiError, tokens } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { Alert, Bar, Field, Seg, Switch, Tabs, useToast } from '../../components/ui';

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
        <input className="input" type="number" min={30} max={1095} disabled={ro} value={f.data_retention_days} onChange={(e) => setF({ ...f, data_retention_days: Number(e.target.value) })} />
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
    </div>
  );
}

function PlanTab() {
  const { t, lang } = useI18n();
  const { me } = useAuth();
  const org = me!.organization!;
  const p = org.plan;
  const u = org.usage;
  const rows = [
    { label: t('settings.activeCampaigns'), used: u.active_campaigns, max: p.max_active_campaigns },
    { label: t('settings.candidatesMonth'), used: u.candidates_this_month, max: p.max_candidates_per_month },
    { label: t('settings.users'), used: u.users, max: p.max_users },
  ];
  return (
    <div className="stack">
      <div className="card">
        <div className="row between mb">
          <div>
            <div className="sec-title">{t('settings.plan')}</div>
            <h2 className="display" style={{ fontSize: 24 }}>
              {p.name}
            </h2>
          </div>
          <span className={`badge ${org.can_operate ? 'green' : 'red'}`}>
            {org.access_state === 'trial'
              ? `${t('settings.until')} ${fmtDate(org.trial_ends_at, lang)}`
              : org.access_state === 'active'
                ? org.paid_until
                  ? `${t('settings.until')} ${fmtDate(org.paid_until, lang)}`
                  : 'active'
                : t(`plan.${org.access_state}`).split('.')[0]}
          </span>
        </div>
        <div className="stack" style={{ gap: 14 }}>
          {rows.map((r) => (
            <div key={r.label}>
              <div className="row between small">
                <span className="strong">{r.label}</span>
                <span>
                  {r.used} / {r.max}
                </span>
              </div>
              <Bar value={Math.min(100, (r.used / Math.max(1, r.max)) * 100)} />
            </div>
          ))}
        </div>
      </div>
      <Alert kind="yellow">{t('settings.upgradeText')}</Alert>
    </div>
  );
}
