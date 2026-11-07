import { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, CheckCircle2, ChevronDown, ChevronRight, HelpCircle, Plus, Sparkles, Trash2, Wand2 } from 'lucide-react';
import { api } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { Alert, ChipsInput, Confirm, Field, Seg, Switch, useToast } from '../../components/ui';

export const COMP_KEYS = ['work_sample', 'interview', 'cognitive', 'experience', 'profile', 'motivation'] as const;
export const TRAITS = ['organization', 'cooperation', 'social', 'stability', 'openness'] as const;
export const TRAIT_LABELS: Record<string, [string, string, string]> = {
  social: ['Социальная уверенность', 'Social confidence', 'Kepercayaan diri sosial'],
  cooperation: ['Кооперативность', 'Cooperativeness', 'Kooperatif'],
  organization: ['Организованность', 'Organisation', 'Keteraturan'],
  stability: ['Эмоциональная стабильность', 'Emotional stability', 'Stabilitas emosi'],
  openness: ['Открытость идеям', 'Openness to ideas', 'Keterbukaan pada ide'],
};
export const traitIdx = (lang: string) => (lang === 'en' ? 1 : lang === 'id' ? 2 : 0);

// ---------------- веса и настройки ----------------
export const WEIGHT_PRESETS: Record<string, Record<string, number>> = {
  balanced: { work_sample: 35, interview: 25, cognitive: 15, experience: 10, profile: 10, motivation: 5 },
  skills: { work_sample: 50, interview: 20, cognitive: 10, experience: 10, profile: 5, motivation: 5 },
  potential: { work_sample: 20, interview: 25, cognitive: 30, experience: 5, profile: 15, motivation: 5 },
  experience: { work_sample: 30, interview: 20, cognitive: 10, experience: 30, profile: 5, motivation: 5 },
};
const COMP_COLORS: Record<string, string> = {
  work_sample: '#0ea5f0',
  interview: '#1e3a8a',
  cognitive: '#f7c948',
  experience: '#16a34a',
  profile: '#8b5cf6',
  motivation: '#94a3b8',
};

function presetOf(w: any): string {
  for (const [k, p] of Object.entries(WEIGHT_PRESETS)) if (COMP_KEYS.every((c) => Number(w[c]) === p[c])) return k;
  return 'custom';
}

export function WeightsCard({ weights, onChange }: { weights: any; onChange: (w: any) => void }) {
  const { t } = useI18n();
  const [help, setHelp] = useState(false);
  const preset = presetOf(weights);
  const [manual, setManual] = useState(preset === 'custom');
  const sum = COMP_KEYS.reduce((s, k) => s + (Number(weights[k]) || 0), 0);
  return (
    <div className="card flat">
      <div className="row" style={{ gap: 8 }}>
        <h3 style={{ margin: 0 }}>{t('wiz.weights')}</h3>
        <button type="button" className={`help-dot ${help ? 'on' : ''}`} onClick={() => setHelp(!help)} aria-expanded={help}>
          <HelpCircle size={15} />
          {t('w.what')}
        </button>
      </div>
      <p className="small muted" style={{ margin: '6px 0 0' }}>
        {t('w.lead')}
      </p>
      {help && (
        <div className="help-box">
          <p>{t('w.explain1')}</p>
          <p>{t('w.explain2')}</p>
          <p>
            <b>{t('w.explain3')}</b>
          </p>
        </div>
      )}
      <div className="presets">
        {Object.keys(WEIGHT_PRESETS).map((k) => (
          <button type="button" key={k} className={`preset ${preset === k ? 'on' : ''}`} onClick={() => onChange({ ...WEIGHT_PRESETS[k] })}>
            <b>
              {t(`w.p.${k}`)}
              {preset === k && <Check size={15} />}
            </b>
            <span className="tiny muted">{t(`w.p.${k}.d`)}</span>
          </button>
        ))}
      </div>
      <div className="wbar" aria-hidden="true">
        {COMP_KEYS.map((k) => (Number(weights[k]) > 0 ? <span key={k} style={{ flex: Number(weights[k]), background: COMP_COLORS[k] }} /> : null))}
      </div>
      <ul className="wlegend">
        {COMP_KEYS.map((k) => (
          <li key={k}>
            <i style={{ background: COMP_COLORS[k] }} />
            <b>{t(`comp.${k}`)}</b>
            <span className="strong">{weights[k]}%</span>
            <span className="tiny muted">— {t(`w.d.${k}`)}</span>
          </li>
        ))}
      </ul>
      <button type="button" className="btn ghost sm" onClick={() => setManual(!manual)}>
        {manual ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
        {manual ? t('w.manualHide') : t('w.manual')}
      </button>
      {manual && (
        <div className="stack" style={{ gap: 10, marginTop: 10 }}>
          {COMP_KEYS.map((k) => (
            <div className="wrow" key={k}>
              <span className="small strong">{t(`comp.${k}`)}</span>
              <input type="range" min={0} max={70} step={5} value={weights[k]} onChange={(e) => onChange({ ...weights, [k]: Number(e.target.value) })} />
              <input className="input" type="number" min={0} max={100} value={weights[k]} onChange={(e) => onChange({ ...weights, [k]: Number(e.target.value) })} />
            </div>
          ))}
          <p className="small" style={{ margin: 0, fontWeight: 700, color: sum === 100 ? 'var(--green)' : 'var(--red)' }}>
            {sum === 100 ? t('w.sumOk') : t('w.sumBad', { n: sum })}
          </p>
        </div>
      )}
    </div>
  );
}

export function SettingsForm({ value, onChange }: { value: any; onChange: (v: any) => void }) {
  const { t } = useI18n();
  const set = (k: string, v: any) => onChange({ ...value, [k]: v });
  return (
    <div className="stack">
      <div className="card flat">
        <h3 className="mb">{t('cat.forms')}</h3>
        <div className="stack" style={{ gap: 12 }}>
          <Switch checked={value.require_cv} onChange={(v) => set('require_cv', v)} label={t('wiz.requireCv')} />
        </div>
      </div>
      <WeightsCard weights={value.weights} onChange={(w) => set('weights', w)} />
      <details className="card flat stack more">
        <summary>
          <h3 style={{ margin: 0 }}>{t('wiz.more')}</h3>
          <span className="small muted">{t('wiz.moreHint')}</span>
        </summary>
        <Switch checked={value.collect_telegram} onChange={(v) => set('collect_telegram', v)} label={t('wiz.collectTg')} />
        <Switch checked={value.collect_instagram} onChange={(v) => set('collect_instagram', v)} label={t('wiz.collectIg')} />
        <Switch checked={value.strict_mode} onChange={(v) => set('strict_mode', v)} label={<b>{t('wiz.strict')}</b>} />
        <p className="small muted" style={{ margin: 0 }}>
          {t('wiz.strict.d')}
        </p>
        <Field label={t('wiz.aiPolicy')}>
          <Seg
            value={value.ai_policy}
            onChange={(v) => set('ai_policy', v)}
            options={[
              { value: 'forbidden', label: t('wiz.ai.forbidden') },
              { value: 'disclosed', label: t('wiz.ai.disclosed') },
              { value: 'allowed', label: t('wiz.ai.allowed') },
            ]}
          />
        </Field>
        <Field label={t('wiz.notify')} hint={t('wiz.notifyHint')}>
          <input className="input" value={value.notify_emails || ''} placeholder={t('wiz.notifyPh')} onChange={(e) => set('notify_emails', e.target.value)} />
        </Field>
      </details>
    </div>
  );
}

// ---------------- роль ----------------
export function RoleEditor({ role, campaignId, kind, lang: campaignLang, canDelete, defaultOpen }: { role: any; campaignId: number; kind: string; lang: string; canDelete: boolean; defaultOpen?: boolean }) {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(!!defaultOpen);
  const [r, setR] = useState(role);
  const [flagged, setFlagged] = useState<any[]>([]);
  const [aiNote, setAiNote] = useState<string | null>(null);
  const [confirmDel, setConfirmDel] = useState(false);
  useEffect(() => setR(role), [role]);
  const dirty = JSON.stringify(r) !== JSON.stringify(role);

  const save = useMutation({
    mutationFn: (body: any) => api(`roles/${role.id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['campaign', campaignId] });
      toast(t('common.saved'));
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  const del = useMutation({
    mutationFn: () => api(`roles/${role.id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['campaign', campaignId] }),
    onError: (e: any) => toast(e.message, 'error'),
  });
  const suggest = useMutation({
    mutationFn: () => api('ai/suggest-criteria', { method: 'POST', body: { title: r.title, description: r.description, note: r.employer_note, language: campaignLang } }),
    onSuccess: (d: any) => {
      setFlagged(d.flagged || []);
      if (!d.available) {
        setAiNote(t('role.noAi'));
        return;
      }
      setAiNote(null);
      setR({
        ...r,
        required_skills: d.required_skills?.length ? d.required_skills : r.required_skills,
        nice_skills: d.nice_skills?.length ? d.nice_skills : r.nice_skills,
        criteria: d.criteria || r.criteria,
        profile_targets: d.profile_targets || r.profile_targets,
        success_criteria: d.success_criteria || r.success_criteria,
      });
    },
    onError: (e: any) => toast(e.message, 'error'),
  });

  const fields = (x: any) => ({
    title: x.title,
    description: x.description,
    seats: x.seats,
    level: x.level,
    employer_note: x.employer_note,
    required_skills: x.required_skills,
    nice_skills: x.nice_skills,
    criteria: x.criteria,
    profile_targets: x.profile_targets,
    success_criteria: x.success_criteria,
  });

  return (
    <div className="role-card">
      <div className="role-card__head" onClick={() => setOpen(!open)}>
        {open ? <ChevronDown size={18} /> : <ChevronRight size={18} />}
        <b style={{ flex: 1, minWidth: 0 }}>{r.title || '—'}</b>
        {kind === 'team' && <span className="badge">{r.seats} {t('dash.seatsOpen')}</span>}
        {role.criteria_confirmed ? (
          <span className="badge green">
            <CheckCircle2 size={13} />
            {t('role.confirmed')}
          </span>
        ) : (
          <span className="badge amber">{t('role.notConfirmed')}</span>
        )}
      </div>
      {open && (
        <div className="role-card__body">
          {!role.criteria_confirmed && <Alert kind="warn">{t('role.reviewHint')}</Alert>}
          <div className="form-grid">
            <Field label={t('role.title')}>
              <input className="input" value={r.title} onChange={(e) => setR({ ...r, title: e.target.value })} />
            </Field>
            <div className="form-grid" style={{ gap: 10 }}>
              {kind === 'team' && (
                <Field label={t('role.seats')}>
                  <input className="input" type="number" min={1} max={100} value={r.seats} onChange={(e) => setR({ ...r, seats: Number(e.target.value) })} />
                </Field>
              )}
              <Field label={t('role.level')}>
                <input className="input" value={r.level} placeholder="Junior / Middle / Senior" onChange={(e) => setR({ ...r, level: e.target.value })} />
              </Field>
            </div>
            <Field label={t('role.description')} className="full">
              <textarea className="textarea" value={r.description} onChange={(e) => setR({ ...r, description: e.target.value })} />
            </Field>
            <Field label={t('role.note')} className="full">
              <textarea className="textarea" value={r.employer_note} placeholder={t('role.notePh')} onChange={(e) => {
                  setR({ ...r, employer_note: e.target.value });
                  setFlagged([]);
                }} />
            </Field>
          </div>
          <div className="row">
            <button className="btn secondary" type="button" disabled={suggest.isPending} onClick={() => suggest.mutate()}>
              {suggest.isPending ? <Wand2 size={16} /> : <Sparkles size={16} />}
              {suggest.isPending ? t('role.suggesting') : t('role.suggest')}
            </button>
            {aiNote && <span className="small muted">{aiNote}</span>}
          </div>
          {flagged.length > 0 && (
            <Alert kind="danger">
              <b>{t('role.flagged')}</b>
              <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>
                {flagged.map((f, i) => (
                  <li key={i}>
                    «{f.phrase}» — {f.reason}
                  </li>
                ))}
              </ul>
            </Alert>
          )}
          <div className="form-grid">
            <Field label={t('role.required')}>
              <ChipsInput value={r.required_skills} onChange={(v) => setR({ ...r, required_skills: v })} placeholder={t('role.skillsPh')} />
            </Field>
            <Field label={t('role.nice')}>
              <ChipsInput value={r.nice_skills} onChange={(v) => setR({ ...r, nice_skills: v })} placeholder={t('role.skillsPh')} />
            </Field>
          </div>
          <div>
            <div className="label">{t('role.profile')}</div>
            <p className="tiny muted" style={{ margin: '2px 0 10px' }}>
              {t('role.profileHint')}
            </p>
            <div className="stack" style={{ gap: 8 }}>
              {TRAITS.map((k) => (
                <div className="trait-row" key={k}>
                  <span className="small strong">{TRAIT_LABELS[k][traitIdx(lang)]}</span>
                  <Seg
                    value={r.profile_targets?.[k] || 'any'}
                    onChange={(v) => {
                      const next = { ...(r.profile_targets || {}) };
                      if (v === 'any') delete next[k];
                      else next[k] = v;
                      setR({ ...r, profile_targets: next });
                    }}
                    options={[
                      { value: 'any', label: t('role.any') },
                      { value: 'low', label: t('role.low') },
                      { value: 'mid', label: t('role.mid') },
                      { value: 'high', label: t('role.high') },
                    ]}
                  />
                </div>
              ))}
            </div>
          </div>
          {r.criteria?.length > 0 && (
            <div>
              <div className="label mb">Criteria</div>
              <div className="stack" style={{ gap: 6 }}>
                {r.criteria.map((c: any, i: number) => (
                  <div key={i} className="row small" style={{ gap: 8 }}>
                    <span className="badge blue">{c.weight}%</span>
                    <b>{c.name}</b>
                    <span className="muted">{c.description}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <Field label={t('role.success')}>
            <textarea className="textarea" style={{ minHeight: 64 }} value={r.success_criteria} onChange={(e) => setR({ ...r, success_criteria: e.target.value })} />
          </Field>
          <div className="row">
            <button className="btn" type="button" disabled={save.isPending} onClick={() => save.mutate({ ...fields(r), criteria_confirmed: true })}>
              <CheckCircle2 size={16} />
              {t('role.confirm')}
            </button>
            {dirty && (
              <button className="btn secondary" type="button" disabled={save.isPending} onClick={() => save.mutate(fields(r))}>
                {t('common.save')}
              </button>
            )}
            <span className="spacer" />
            {canDelete && (
              <button className="btn danger sm" type="button" onClick={() => setConfirmDel(true)}>
                <Trash2 size={15} />
              </button>
            )}
          </div>
        </div>
      )}
      <Confirm open={confirmDel} danger text={`${t('common.delete')}: «${role.title}»?`} onClose={() => setConfirmDel(false)} onConfirm={() => del.mutate()} />
    </div>
  );
}

export function AddRole({ campaignId }: { campaignId: number }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const [title, setTitle] = useState('');
  const add = useMutation({
    mutationFn: () => api(`campaigns/${campaignId}/roles`, { method: 'POST', body: { title } }),
    onSuccess: () => {
      setTitle('');
      qc.invalidateQueries({ queryKey: ['campaign', campaignId] });
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  return (
    <form
      className="row"
      onSubmit={(e) => {
        e.preventDefault();
        if (title.trim()) add.mutate();
      }}
    >
      <input className="input" style={{ flex: 1, minWidth: 200 }} placeholder={t('role.title')} value={title} onChange={(e) => setTitle(e.target.value)} />
      <button className="btn secondary" disabled={!title.trim() || add.isPending}>
        <Plus size={16} />
        {t('role.add')}
      </button>
    </form>
  );
}
