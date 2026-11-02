import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Archive, User, Users } from 'lucide-react';
import { api, ApiError } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { useAuth } from '../../lib/auth';
import { Alert, Field, Seg } from '../../components/ui';
import { SettingsForm } from './CampaignParts';
import { emptyChanges, QuestionCategories, type LocalChanges } from './QuestionBank';

const DEFAULTS = {
  kind: 'single',
  title: '',
  description: '',
  deadline: '',
  language: 'ru',
  strict_mode: false,
  ai_policy: 'forbidden',
  collect_telegram: true,
  collect_instagram: false,
  require_cv: true,
  include_cognitive: true,
  include_profile: true,
  include_open: true,
  notify_emails: '',
  response_time: '',
  weights: { work_sample: 35, interview: 25, cognitive: 15, experience: 10, profile: 10, motivation: 5 },
};

export default function CampaignNew() {
  const { t, lang } = useI18n();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [step, setStep] = useState(0);
  const [v, setV] = useState({ ...DEFAULTS, language: lang });
  const [roles, setRoles] = useState<string[]>(['']);
  const [err, setErr] = useState<ApiError | null>(null);
  const [changes, setChanges] = useState<LocalChanges>(emptyChanges());
  const { me } = useAuth();
  const bl = me?.organization?.billing;
  const freeCredits = bl?.balance.free ?? 0;
  const [budget, setBudget] = useState<string>(String(bl?.is_free ? freeCredits : Math.min(freeCredits, 100)));

  const create = useMutation({
    mutationFn: () => {
      const roleList = v.kind === 'pool' ? [] : (v.kind === 'team' ? roles : [roles[0] || v.title]).map((r) => r.trim()).filter(Boolean).map((title) => ({ title }));
      return api<any>('campaigns', {
        method: 'POST',
        body: { ...v, deadline: v.deadline ? new Date(v.deadline).toISOString() : null, roles: roleList, catalog_changes: changes, budget_limit: Math.max(0, Math.min(Number(budget) || 0, freeCredits)) },
      });
    },
    onSuccess: (c) => {
      qc.invalidateQueries({ queryKey: ['campaigns'] });
      nav(`/app/campaigns/${c.id}?tab=setup`, { replace: true });
    },
    onError: (e: any) => setErr(e),
  });

  const steps = [t('wiz.step.type'), t('wiz.step.basics'), t('wiz.step.assessment')];
  const kinds = [
    { k: 'single', icon: User },
    { k: 'team', icon: Users },
    { k: 'pool', icon: Archive },
  ];
  const sum = Object.values(v.weights).reduce((a: number, b: any) => a + Number(b), 0);
  const canNext = step === 0 || (step === 1 && v.title.trim().length > 1) || step === 2;

  return (
    <>
      <div className="page-head">
        <h1>{t('camp.new')}</h1>
      </div>
      <div className="steps-nav">
        {steps.map((s, i) => (
          <span key={s} className={`s ${i === step ? 'on' : i < step ? 'done' : ''}`}>
            <i>{i < step ? '✓' : i + 1}</i>
            {s}
          </span>
        ))}
      </div>
      <div className="card" style={{ maxWidth: 860 }}>
        {err && (
          <div className="mb">
            <Alert kind="danger">{err.fieldError('weights') || err.fieldError('notify_emails') || err.message}</Alert>
          </div>
        )}
        {step === 0 && (
          <div className="grid-3">
            {kinds.map(({ k, icon: Icon }) => (
              <button key={k} type="button" className={`kind-card ${v.kind === k ? 'on' : ''}`} onClick={() => setV({ ...v, kind: k })}>
                <span className="ic">
                  <Icon size={22} />
                </span>
                <b>{t(`camp.kind.${k}`)}</b>
                <span className="small muted">{t(`camp.kind.${k}.d`)}</span>
              </button>
            ))}
          </div>
        )}
        {step === 1 && (
          <div className="form-grid">
            <Field label={t('wiz.titleLabel')} className="full">
              <input className="input" autoFocus value={v.title} placeholder={t('wiz.titlePh')} onChange={(e) => setV({ ...v, title: e.target.value })} />
            </Field>
            <Field label={t('wiz.description')} className="full">
              <textarea className="textarea" value={v.description} placeholder={t('wiz.descriptionPh')} onChange={(e) => setV({ ...v, description: e.target.value })} />
            </Field>
            {v.kind === 'single' && (
              <Field label={t('wiz.position')} hint={t('wiz.positionHint')} className="full">
                <input className="input" value={roles[0]} placeholder={t('wiz.positionPh')} onChange={(e) => setRoles([e.target.value])} />
              </Field>
            )}
            {v.kind === 'team' && (
              <Field label={t('camp.rolesSummary')} className="full">
                <div className="stack" style={{ gap: 8 }}>
                  {roles.map((r, i) => (
                    <div className="row" key={i} style={{ flexWrap: 'nowrap' }}>
                      <input className="input" value={r} placeholder={`${t('role.title')} ${i + 1}`} onChange={(e) => setRoles(roles.map((x, k) => (k === i ? e.target.value : x)))} />
                      {roles.length > 1 && (
                        <button className="icon-btn" type="button" onClick={() => setRoles(roles.filter((_, k) => k !== i))}>
                          ✕
                        </button>
                      )}
                    </div>
                  ))}
                  <button className="btn ghost sm" type="button" style={{ justifySelf: 'start' }} onClick={() => setRoles([...roles, ''])}>
                    + {t('role.add')}
                  </button>
                </div>
              </Field>
            )}
            {v.kind !== 'pool' && (
              <Field label={t('camp.deadline')} hint={t('common.optional')}>
                <input className="input" type="datetime-local" value={v.deadline} onChange={(e) => setV({ ...v, deadline: e.target.value })} />
              </Field>
            )}
            <Field label={t('bg.title')} hint={t('bg.createHint', { n: freeCredits })}>
              <input className="input" type="number" min={0} max={freeCredits} value={budget} onChange={(e) => setBudget(e.target.value)} />
            </Field>
            {v.kind !== 'pool' && (
              <Field label={t('wiz.responseTime')} hint={t('wiz.responseTimeHint')}>
                <input className="input" value={v.response_time} placeholder={t('wiz.responseTimePh')} onChange={(e) => setV({ ...v, response_time: e.target.value })} />
              </Field>
            )}
            <Field label={t('wiz.language')}>
              <Seg value={v.language} onChange={(l) => setV({ ...v, language: l })} options={[{ value: 'ru', label: 'Русский' }, { value: 'en', label: 'English' }]} />
            </Field>
          </div>
        )}
        {step === 2 && (
          <div className="stack">
            <QuestionCategories flags={v} onFlag={(k, val) => setV({ ...v, [k]: val })} lang={v.language} changes={changes} onChanges={setChanges} />
            <SettingsForm value={v} onChange={setV} />
          </div>
        )}
        <div className="row mt">
          {step > 0 && (
            <button className="btn secondary" onClick={() => setStep(step - 1)}>
              {t('common.back')}
            </button>
          )}
          <span className="spacer" />
          {step < 2 ? (
            <button className="btn" disabled={!canNext} onClick={() => setStep(step + 1)}>
              {t('common.next')}
            </button>
          ) : (
            <button className="btn" disabled={create.isPending || sum !== 100} onClick={() => create.mutate()}>
              {t('wiz.create')}
            </button>
          )}
        </div>
      </div>
    </>
  );
}
