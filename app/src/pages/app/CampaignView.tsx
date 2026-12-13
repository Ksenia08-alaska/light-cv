import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Copy, Download, ExternalLink, FileSpreadsheet, Lock, Play, Search, Sparkles, Users } from 'lucide-react';
import { api, ApiError } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { BudgetCard } from './Credits';
import { useI18n } from '../../lib/i18n';
import { copy, fmtDate } from '../../lib/format';
import { Alert, Confirm, Empty, ErrorBox, Field, Fit, IntegrityBadge, Loading, Modal, PipelineBadge, Tabs, useToast } from '../../components/ui';
import { StatusBadge } from './Campaigns';
import { AddRole, RoleEditor, SettingsForm } from './CampaignParts';
import { QuestionCategories } from './QuestionBank';

function toLocalInput(iso: string) {
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

type Tab = 'overview' | 'candidates' | 'team' | 'setup';

export default function CampaignView() {
  const { id } = useParams();
  const cid = Number(id);
  const { t, lang } = useI18n();
  const { can, me } = useAuth();
  const [sp, setSp] = useSearchParams();
  const tab = (sp.get('tab') as Tab) || 'overview';
  const setTab = (v: Tab) => setSp({ tab: v }, { replace: true });
  const qc = useQueryClient();
  const toast = useToast();
  const nav = useNavigate();
  const [confirmClose, setConfirmClose] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);

  const q = useQuery({ queryKey: ['campaign', cid], queryFn: () => api<any>(`campaigns/${cid}`), refetchInterval: 30000 });
  const stats = useQuery({ queryKey: ['campaign-stats', cid], queryFn: () => api<any>(`campaigns/${cid}/stats`), enabled: !!q.data, refetchInterval: 30000 });
  const report = useQuery({ queryKey: ['campaign-report', cid], queryFn: () => api<any>(`campaigns/${cid}/report`), enabled: !!q.data, refetchInterval: 30000 });

  const action = useMutation({
    mutationFn: (a: string) => api<any>(`campaigns/${cid}/${a}`, { method: 'POST' }),
    onSuccess: (data, a) => {
      qc.invalidateQueries({ queryKey: ['campaign', cid] });
      qc.invalidateQueries({ queryKey: ['campaigns'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      if (a === 'duplicate') nav(`/app/campaigns/${data.id}?tab=setup`);
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  const del = useMutation({
    mutationFn: () => api(`campaigns/${cid}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['campaigns'] });
      nav('/app/campaigns');
    },
    onError: (e: any) => toast(e.message, 'error'),
  });

  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const c = q.data;
  const onTab = (v: Tab) => {
    qc.invalidateQueries({ queryKey: ['campaign', cid] });
    setTab(v);
  };
  const link = stats.data?.link || `${window.location.origin}/c/${c.public_token}`;
  const showTeam = c.kind === 'team' || c.roles.length > 1;

  const tabs: { key: Tab; label: string }[] = [
    { key: 'overview', label: t('camp.overview') },
    { key: 'candidates', label: `${t('camp.candidates')} · ${c.counts.submitted}` },
    ...(showTeam ? [{ key: 'team' as Tab, label: t('camp.teamTab') }] : []),
    ...(can('edit_campaigns') ? [{ key: 'setup' as Tab, label: t('camp.setup') }] : []),
  ];

  return (
    <>
      <div className="crumbs">
        <Link to="/app/campaigns">{t('nav.campaigns')}</Link> / <span>{c.title}</span>
      </div>
      <div className="page-head">
        <div style={{ minWidth: 0 }}>
          <div className="row" style={{ gap: 8, marginBottom: 8 }}>
            <StatusBadge status={c.status} />
            <span className="badge blue">{t(`camp.kind.${c.kind}`)}</span>
            <span className="badge">
              {t('camp.version')} {c.version}
            </span>
          </div>
          <h1>{c.title}</h1>
        </div>
        <div className="row">
          {can('export') && c.counts.submitted > 0 && (
            <button className="btn secondary" onClick={() => setExportOpen(true)}>
              <FileSpreadsheet size={16} />
              {t('camp.export')}
            </button>
          )}
          {can('edit_campaigns') && c.status !== 'active' && (
            <button
              className="btn"
              disabled={action.isPending}
              onClick={() => {
                if (launchReady(c, me)) action.mutate('publish');
                else {
                  setTab('setup');
                  setTimeout(() => document.getElementById('launch')?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 400);
                }
              }}
            >
              <Play size={16} />
              {t('camp.publish')}
            </button>
          )}
          {can('edit_campaigns') && c.status === 'active' && (
            <button className="btn secondary" onClick={() => setConfirmClose(true)}>
              <Lock size={16} />
              {t('camp.close')}
            </button>
          )}
        </div>
      </div>


      <Tabs tabs={tabs} value={tab} onChange={onTab} />

      {tab === 'overview' && (
        <div className="stack">
          {c.status === 'draft' && can('edit_campaigns') && (
            <Launch campaign={c} pending={action.isPending} onPublish={() => action.mutate('publish')} onGo={() => setTab('setup')} />
          )}
          <div id="budget">
            <BudgetCard campaignId={c.id} canEdit={can('edit_campaigns') && c.status !== 'closed'} />
          </div>
          <div className="card">
            <h3>{t('camp.link')}</h3>
            <p className="small muted">{t('camp.linkHint')}</p>
            <div className="linkbox">
              <span>{link}</span>
              <button className="btn sm secondary" onClick={() => copy(link).then(() => toast(t('common.copied')))}>
                <Copy size={14} />
                {t('common.copy')}
              </button>
              <a className="btn sm secondary" href={link} target="_blank" rel="noreferrer">
                <ExternalLink size={14} />
              </a>
            </div>
            {c.status === 'draft' && <p className="tiny muted mt">{t('camp.linkDraft')}</p>}
          </div>
          {stats.data && (
            <>
              <div className="grid-4">
                <div className="card stat">
                  <b>{stats.data.started}</b>
                  <span>{t('dash.started')}</span>
                </div>
                <div className="card stat">
                  <b>{stats.data.submitted}</b>
                  <span>{t('dash.submitted')}</span>
                </div>
                <div className="card stat">
                  <b>{stats.data.in_progress}</b>
                  <span>{t('camp.inProgress')}</span>
                </div>
                <div className="card stat">
                  <b>{stats.data.avg_minutes ?? '—'}</b>
                  <span>
                    {t('dash.avgTime')}, {t('common.minutes')}
                  </span>
                </div>
              </div>
              <div className="grid-2">
                <div className="card">
                  <h3 className="mb">{t('camp.rolesSummary')}</h3>
                  {stats.data.roles.length === 0 ? (
                    <p className="muted small">{t('camp.kind.pool.d')}</p>
                  ) : (
                    <div className="stack" style={{ gap: 12 }}>
                      {stats.data.roles.map((r: any) => (
                        <div key={r.id}>
                          <div className="row between small">
                            <b>{r.title}</b>
                            <Fit value={r.top_fit} />
                          </div>
                          <div className="tiny muted">
                            {r.eligible} {t('camp.eligible')} · {r.strong} {t('camp.strong')} · {r.seats} {t('dash.seatsOpen')}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                <div className="card">
                  <h3 className="mb">{t('camp.integrityDist')}</h3>
                  <div className="stack" style={{ gap: 10 }}>
                    {['low', 'review', 'high'].map((l) => (
                      <div key={l} className="row between">
                        <IntegrityBadge level={l} />
                        <b>{stats.data.integrity[l] || 0}</b>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
              {report.data && (
                <div className="card">
                  <h3 className="mb">Воронка по этапам</h3>
                  <div className="stack" style={{ gap: 8 }}>
                    {report.data.rows.length === 0 ? (
                      <p className="muted small">—</p>
                    ) : (
                      report.data.rows.map((r: any) => (
                        <div key={r.pipeline} className="row between small">
                          <span>{r.pipeline}</span>
                          <b>
                            {r.total} · {r.submitted}
                          </b>
                        </div>
                      ))
                    )}
                  </div>
                  <p className="tiny muted mt">Всего · завершили. Источник: {report.data.source === 'db_function' ? 'функция БД fn_campaign_report' : 'ORM'}</p>
                </div>
              )}
            </>
          )}
          <div className="card flat">
            <dl className="kv">
              <dt>{t('camp.deadline')}</dt>
              <dd>{c.deadline ? fmtDate(c.deadline, lang, true) : t('camp.noDeadline')}</dd>
              <dt>{t('wiz.strict')}</dt>
              <dd>{c.strict_mode ? t('common.yes') : t('common.no')}</dd>
              <dt>{t('wiz.aiPolicy')}</dt>
              <dd>{t(`wiz.ai.${c.ai_policy}`)}</dd>
              <dt>{t('wiz.weights')}</dt>
              <dd>
                {Object.entries(c.weights)
                  .map(([k, v]) => `${t(`comp.${k}`)} ${v}%`)
                  .join(' · ')}
              </dd>
            </dl>
          </div>
          {can('edit_campaigns') && (
            <div className="row">
              <button className="btn ghost" onClick={() => action.mutate('duplicate')}>
                <Copy size={16} />
                {t('camp.duplicate')}
              </button>
              {c.counts.started === 0 && (
                <button className="btn danger" onClick={() => setConfirmDelete(true)}>
                  {t('camp.deleteDraft')}
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'candidates' && <CandidatesTable campaign={c} />}
      {tab === 'team' && <TeamBuilder campaign={c} />}
      {tab === 'setup' && <Setup campaign={c} pending={action.isPending} onPublish={() => action.mutate('publish')} />}

      <Confirm open={confirmClose} text={t('camp.closeConfirm')} onClose={() => setConfirmClose(false)} onConfirm={() => action.mutate('close')} />
      <Confirm open={confirmDelete} danger text={`${t('camp.deleteDraft')}?`} onClose={() => setConfirmDelete(false)} onConfirm={() => del.mutate()} />
      {exportOpen && <ExportModal campaign={c} onClose={() => setExportOpen(false)} />}
    </>
  );
}

function ExportModal({ campaign, onClose }: { campaign: any; onClose: () => void }) {
  const { t, lang } = useI18n();
  const [emails, setEmails] = useState(campaign.notify_emails || '');
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const run = useMutation({
    mutationFn: () => api<any>(`campaigns/${campaign.id}/export`, { method: 'POST', body: { emails } }),
    onSuccess: setRes,
    onError: (e: any) => setErr(e),
  });
  return (
    <Modal open onClose={onClose} title={t('camp.exportTitle')}>
      <p className="small muted" style={{ margin: 0 }}>
        {t('camp.exportText')}
      </p>
      {err && <Alert kind="danger">{err.message}</Alert>}
      {res ? (
        <Alert kind="ok">
          <b>{t('camp.exportReady')}</b> · {fmtDate(res.expires_at, lang, true)}
          <div className="mt">
            <a className="btn" href={res.url}>
              <Download size={16} />
              {t('camp.download')}
            </a>
          </div>
        </Alert>
      ) : (
        <>
          <Field label={t('camp.exportEmails')} hint={t('common.optional')}>
            <input className="input" value={emails} onChange={(e) => setEmails(e.target.value)} placeholder="hr@company.com" />
          </Field>
          <button className="btn" disabled={run.isPending} onClick={() => run.mutate()}>
            <FileSpreadsheet size={16} />
            {t('camp.export')}
          </button>
        </>
      )}
    </Modal>
  );
}

function CandidatesTable({ campaign }: { campaign: any }) {
  const { t } = useI18n();
  const nav = useNavigate();
  const [role, setRole] = useState<string>(campaign.roles[0] ? String(campaign.roles[0].id) : '');
  const [pipeline, setPipeline] = useState('');
  const [integrity, setIntegrity] = useState('');
  const [search, setSearch] = useState('');
  const params = new URLSearchParams();
  if (role) params.set('role', role);
  if (pipeline) params.set('pipeline', pipeline);
  if (integrity) params.set('integrity', integrity);
  const q = useQuery({
    queryKey: ['applications', campaign.id, role, pipeline, integrity],
    queryFn: () => api<any>(`campaigns/${campaign.id}/applications?${params}`),
    refetchInterval: (query) => ((query.state.data as any)?.results?.some((r: any) => r.ai_status === 'pending') ? 8000 : false),
  });
  const rows = useMemo(() => (q.data?.results || []).filter((r: any) => r.candidate.toLowerCase().includes(search.toLowerCase())), [q.data, search]);
  let rank = 0;
  return (
    <div className="stack">
      <div className="row">
        {campaign.roles.length > 0 && (
          <Field>
            <select className="select" value={role} onChange={(e) => setRole(e.target.value)} style={{ minWidth: 220 }}>
              {campaign.roles.map((r: any) => (
                <option key={r.id} value={r.id}>
                  {t('cand.forRole')}: {r.title}
                </option>
              ))}
            </select>
          </Field>
        )}
        <select className="select" value={pipeline} onChange={(e) => setPipeline(e.target.value)} style={{ width: 'auto' }}>
          <option value="">
            {t('cand.status')}: {t('common.all')}
          </option>
          {['new', 'review', 'shortlist', 'interview', 'offer', 'hired', 'rejected'].map((p) => (
            <option key={p} value={p}>
              {t(`pipe.${p}`)}
            </option>
          ))}
        </select>
        <select className="select" value={integrity} onChange={(e) => setIntegrity(e.target.value)} style={{ width: 'auto' }}>
          <option value="">
            {t('cand.integrity')}: {t('common.all')}
          </option>
          {['low', 'review', 'high'].map((p) => (
            <option key={p} value={p}>
              {t(`int.${p}`)}
            </option>
          ))}
        </select>
        <div className="row" style={{ position: 'relative', flex: 1, minWidth: 180 }}>
          <Search size={16} style={{ position: 'absolute', left: 12, color: 'var(--muted)' }} />
          <input className="input" style={{ paddingLeft: 36 }} placeholder={t('common.search')} value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
      </div>
      <p className="tiny muted" style={{ margin: 0 }}>
        {t('cand.onlyInRole')}
      </p>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorBox error={q.error} />
      ) : rows.length === 0 ? (
        <div className="card">
          <Empty icon={<Users size={34} />}>{t('cand.empty')}</Empty>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>#</th>
                <th>{t('cand.name')}</th>
                <th>{t('cand.fit')}</th>
                <th>{t('cand.required')}</th>
                <th>{t('cand.cognitive')}</th>
                <th>{t('cand.integrity')}</th>
                <th>{t('cand.status')}</th>
                {campaign.roles.length > 1 && <th>{t('cand.recommended')}</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((r: any) => {
                const done = r.status === 'submitted';
                if (done && !r.insufficient) rank++;
                return (
                  <tr key={r.id} className="click" onClick={() => nav(`/app/applications/${r.id}`)}>
                    <td>{done && !r.insufficient ? <span className={`rank ${rank <= 3 ? 'top' : ''}`}>{rank}</span> : <span className="muted">—</span>}</td>
                    <td>
                      <b>{r.candidate}</b>
                      <div className="tiny muted">
                        {!done && t('cand.inProgress')}
                        {r.credit_state === 'queued' && <span className="badge amber" style={{ marginLeft: 4 }}>{t('cnt.queued')}</span>}
                        {r.ai_status === 'pending' && (
                          <span className="badge blue" style={{ marginLeft: 4 }}>
                            <Sparkles size={11} />
                            {t('cand.aiPending')}
                          </span>
                        )}
                        {r.cv_checks > 0 && <span className="badge amber">CV: {r.cv_checks}</span>}
                      </div>
                    </td>
                    <td>{done ? <Fit value={r.fit} low={r.low} high={r.high} insufficient={r.insufficient} /> : '—'}</td>
                    <td className="small">{r.required_met ?? '—'}</td>
                    <td className="small">{r.cognitive != null ? `${Math.round(r.cognitive)}%` : '—'}</td>
                    <td>{done ? <IntegrityBadge level={r.integrity} /> : '—'}</td>
                    <td>
                      <PipelineBadge value={r.pipeline} />
                    </td>
                    {campaign.roles.length > 1 && <td className="small">{r.recommended_role || '—'}</td>}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function TeamBuilder({ campaign }: { campaign: any }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const toast = useToast();
  const q = useQuery({ queryKey: ['team', campaign.id], queryFn: () => api<any>(`campaigns/${campaign.id}/team`) });
  const save = useMutation({
    mutationFn: () => api(`campaigns/${campaign.id}/team`, { method: 'POST' }),
    onSuccess: () => toast(t('common.saved')),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const variants = q.data.variants;
  if (!variants.length)
    return (
      <div className="card">
        <Empty icon={<Users size={34} />}>{t('team.empty')}</Empty>
      </div>
    );
  const best = variants.reduce((a: any, b: any) => ((b.avg_fit ?? 0) > (a.avg_fit ?? 0) ? b : a), variants[0]);
  return (
    <div className="stack">
      <div className="row between">
        <Alert>{t('team.hint')}</Alert>
        {can('decide') && (
          <button className="btn secondary" onClick={() => save.mutate()}>
            {t('team.save')}
          </button>
        )}
      </div>
      <div className="grid-3">
        {variants.map((v: any) => (
          <div key={v.key} className={`card variant-card ${v === best ? 'best' : ''}`}>
            <h3>{t(`team.v.${v.key}`)}</h3>
            <div className="grid-3 mt mb" style={{ gap: 8 }}>
              <div className="stat">
                <b style={{ fontSize: 20 }}>{v.avg_fit ?? '—'}</b>
                <span className="tiny">{t('team.avg')}</span>
              </div>
              <div className="stat">
                <b style={{ fontSize: 20 }}>{v.min_fit ?? '—'}</b>
                <span className="tiny">{t('team.min')}</span>
              </div>
              <div className="stat">
                <b style={{ fontSize: 20 }}>{v.coverage != null ? `${v.coverage}%` : '—'}</b>
                <span className="tiny">{t('team.coverage')}</span>
              </div>
            </div>
            <div className="team-col">
              {v.members.map((m: any) => (
                <Link key={`${m.role_id}-${m.application_id}`} to={`/app/applications/${m.application_id}`} className="member" style={{ color: 'inherit', textDecoration: 'none' }}>
                  <span className="avatar">{m.candidate.split(' ').map((s: string) => s[0]).slice(0, 2).join('')}</span>
                  <span className="who">
                    <b>{m.candidate}</b>
                    <span>{m.role}</span>
                  </span>
                  <Fit value={m.fit} />
                </Link>
              ))}
              {v.open_seats.map((o: any) => (
                <div key={o.role_id} className="member" style={{ background: 'var(--red-bg)' }}>
                  <span className="who">
                    <b>{o.role}</b>
                    <span>
                      {t('team.open')}: {o.open}
                    </span>
                  </span>
                </div>
              ))}
            </div>
            {v.uncovered_skills.length > 0 && (
              <div className="mt">
                <div className="sec-title">{t('team.uncovered')}</div>
                <div className="row" style={{ gap: 6 }}>
                  {v.uncovered_skills.slice(0, 10).map((u: any, i: number) => (
                    <span key={i} className="badge amber" title={u.role}>
                      {u.skill}
                    </span>
                  ))}
                </div>
              </div>
            )}
            <details className="mt">
              <summary className="small strong" style={{ cursor: 'pointer' }}>
                {t('team.reserves')}
              </summary>
              <div className="stack mt" style={{ gap: 8 }}>
                {v.reserves.map((r: any) => (
                  <div key={r.role_id} className="small">
                    <b>{r.role}:</b>{' '}
                    {r.candidates.length
                      ? r.candidates.map((c: any, i: number) => (
                          <span key={c.application_id}>
                            {i > 0 && ', '}
                            <Link to={`/app/applications/${c.application_id}`}>{c.candidate}</Link> ({Math.round(c.fit)})
                          </span>
                        ))
                      : '—'}
                  </div>
                ))}
              </div>
            </details>
          </div>
        ))}
      </div>
    </div>
  );
}

function Setup({ campaign, onPublish, pending }: { campaign: any; onPublish: () => void; pending: boolean }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const pick = (c: any) => ({
    title: c.title,
    description: c.description,
    deadline: c.deadline ? toLocalInput(c.deadline) : '',
    strict_mode: c.strict_mode,
    ai_policy: c.ai_policy,
    collect_telegram: c.collect_telegram,
    collect_instagram: c.collect_instagram,
    require_cv: c.require_cv,
    include_cognitive: c.include_cognitive,
    include_profile: c.include_profile,
    include_open: c.include_open,
    notify_emails: c.notify_emails,
    response_time: c.response_time || '',
    weights: c.weights,
  });
  const [v, setV] = useState(pick(campaign));
  useEffect(() => setV(pick(campaign)), [campaign]);
  const dirty = JSON.stringify(v) !== JSON.stringify(pick(campaign));
  const wsum = Object.values(v.weights || {}).reduce((a: number, b: any) => a + Number(b), 0);
  const save = useMutation({
    mutationFn: () => api(`campaigns/${campaign.id}`, { method: 'PATCH', body: { ...v, deadline: v.deadline ? new Date(v.deadline).toISOString() : null } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['campaign', campaign.id] });
      toast(t('common.saved'));
    },
    onError: (e: any) => toast(e.fieldError?.('weights') || e.message, 'error'),
  });
  const flag = useMutation({
    mutationFn: (body: any) => api(`campaigns/${campaign.id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['campaign', campaign.id] });
      qc.invalidateQueries({ queryKey: ['catalog', campaign.id] });
      toast(t('common.saved'));
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  return (
    <div className="stack" style={{ maxWidth: 940 }}>
      {campaign.kind !== 'pool' && (
        <div className="stack" id="roles">
          <h3>{t('wiz.step.roles')}</h3>
          {campaign.roles.map((r: any, i: number) => (
            <RoleEditor key={r.id} role={r} campaignId={campaign.id} kind={campaign.kind} lang={campaign.language} canDelete={campaign.roles.length > 1} defaultOpen={!r.criteria_confirmed || (i === 0 && campaign.roles.length === 1 && campaign.status === 'draft')} />
          ))}
          {campaign.kind === 'team' && <AddRole campaignId={campaign.id} />}
        </div>
      )}
      <div id="questions" />
      <QuestionCategories
        campaign={campaign}
        flags={v}
        onFlag={(k, val) => {
          setV({ ...v, [k]: val });
          flag.mutate({ [k]: val });
        }}
      />
      <div className="card stack" id="basics">
        <h3>{t('wiz.step.basics')}</h3>
        <Field label={t('wiz.titleLabel')}>
          <input className="input" value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} />
        </Field>
        <Field label={t('wiz.description')}>
          <textarea className="textarea" value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} />
        </Field>
        <div className="form-grid">
          <Field label={t('camp.deadline')}>
            <input className="input" type="datetime-local" value={v.deadline} onChange={(e) => setV({ ...v, deadline: e.target.value })} />
          </Field>
          {campaign.kind !== 'pool' && (
            <Field label={t('wiz.responseTime')} hint={t('wiz.responseTimeHint')}>
              <input className="input" value={v.response_time} placeholder={t('wiz.responseTimePh')} onChange={(e) => setV({ ...v, response_time: e.target.value })} />
            </Field>
          )}
        </div>
      </div>
      <SettingsForm value={v} onChange={setV} />
      {campaign.status === 'draft' && <Launch campaign={campaign} pending={pending} onPublish={onPublish} dirty={dirty} />}
      {dirty && (
        <div className="savebar">
          <b className="small">{t('save.dirty')}</b>
          <span className="spacer" />
          <button className="btn secondary sm" onClick={() => setV(pick(campaign))}>
            {t('save.discard')}
          </button>
          <button className="btn sm" disabled={save.isPending || wsum !== 100} onClick={() => save.mutate()}>
            {t('common.save')}
          </button>
        </div>
      )}
    </div>
  );
}

export function launchReady(c: any, me: any) {
  const rolesOk = c.kind === 'pool' || (c.roles.length > 0 && c.roles.every((r: any) => r.criteria_confirmed));
  return rolesOk && !me?.user?.verification_required && !!me?.organization?.can_operate;
}

function Launch({ campaign: c, onPublish, pending, onGo, dirty }: { campaign: any; onPublish: () => void; pending: boolean; onGo?: () => void; dirty?: boolean }) {
  const { t } = useI18n();
  const { me } = useAuth();
  const unconfirmed = c.roles.filter((r: any) => !r.criteria_confirmed);
  const tasks = (c.questions || []).filter((q: any) => q.component === 'work_sample' && !q.hidden).length;
  const ready = launchReady(c, me);
  const go = (id: string) => {
    onGo?.();
    setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), onGo ? 400 : 0);
  };
  type Item = { key: string; state: 'ok' | 'todo' | 'rec'; text: string; target?: string };
  const items: Item[] = [
    { key: 'description', state: (c.description || '').trim().length >= 20 ? 'ok' : 'rec', text: t('check.description'), target: 'basics' },
    ...(c.kind !== 'pool'
      ? [
          {
            key: 'roles',
            state: (unconfirmed.length === 0 && c.roles.length > 0 ? 'ok' : 'todo') as Item['state'],
            text: unconfirmed.length ? t('check.rolesTodo', { roles: unconfirmed.map((r: any) => r.title).join(', ') }) : t('check.roles'),
            target: 'roles',
          },
          { key: 'tasks', state: (tasks > 0 ? 'ok' : 'rec') as Item['state'], text: t('check.tasks'), target: 'questions' },
        ]
      : []),
    { key: 'email', state: me?.user?.verification_required ? 'todo' : 'ok', text: t(me?.user?.verification_required ? 'check.emailTodo' : 'check.email', { email: me?.user?.email || '' }) },
    { key: 'plan', state: me?.organization?.can_operate ? 'ok' : 'todo', text: t('check.plan'), target: undefined },
    {
      key: 'credits',
      state: (c.budget?.limit ?? 0) > 0 ? 'ok' : 'rec',
      text: (c.budget?.limit ?? 0) > 0 ? t('check.credits', { n: c.budget.limit }) : t('check.creditsOut'),
      target: 'budget',
    },
  ];
  return (
    <div className="card" id="launch">
      <h3>{t('check.title')}</h3>
      <ul className="checklist">
        {items.map((i) => (
          <li key={i.key} className={i.state}>
            <span className="ic">{i.state === 'ok' ? '✓' : i.state === 'todo' ? '!' : '•'}</span>
            <span>
              {i.text}
              {i.state === 'rec' && <span className="tiny muted"> ({t('check.recommended')})</span>}
              {i.state !== 'ok' && i.target && (
                <a href="#" onClick={(e) => (e.preventDefault(), go(i.target!))}>
                  {t('check.go')} →
                </a>
              )}
            </span>
          </li>
        ))}
      </ul>
      <p className="small muted" style={{ margin: '0 0 12px' }}>
        {ready ? t('check.ready') : t('check.notReady')} {t('check.after')}
      </p>
      <button className="btn" disabled={!ready || pending || dirty} onClick={onPublish}>
        <Play size={16} />
        {t('camp.publish')}
      </button>
      {dirty && <span className="small muted" style={{ marginLeft: 10 }}>{t('save.dirty')}</span>}
    </div>
  );
}
