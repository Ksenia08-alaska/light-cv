import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, FileDown, FileSpreadsheet, HeartPulse, MessageCircle, LifeBuoy, Link2, Lock, Mail, Plus, Send, Trash2, Upload, Users } from 'lucide-react';
import { api, downloadAuthed } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { copy, fmtDate } from '../../lib/format';
import { Alert, Empty, ErrorBox, Field, Loading, Modal, Switch, Tabs, useToast } from '../../components/ui';
import { Spark, tone } from '../../components/charts';

type Tab = 'overview' | 'adaptation' | 'people' | 'help' | 'settings';

function Score({ v, big }: { v?: number | null; big?: boolean }) {
  if (v == null) return <span className="muted">—</span>;
  return <b className={`hscore ${tone(v)} ${big ? 'big' : ''}`}>{Math.round(v)}</b>;
}

function Delta({ v }: { v?: number | null }) {
  if (v == null || Math.abs(v) < 1) return null;
  return <span className={`hdelta ${v > 0 ? 'up' : 'down'}`}>{v > 0 ? '▲' : '▼'} {Math.abs(Math.round(v))}</span>;
}

export default function Health() {
  const { t } = useI18n();
  const { can } = useAuth();
  const [sp, setSp] = useSearchParams();
  const manage = can('manage_org');
  const q = useQuery({ queryKey: ['health'], queryFn: () => api<any>('health/overview') });
  const tab = (sp.get('tab') as Tab) || 'overview';
  const setTab = (v: Tab) => setSp(v === 'overview' ? {} : { tab: v }, { replace: true });

  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data;

  if (!d.settings.enabled) return <Intro manage={manage} />;

  const tabs: { key: Tab; label: string }[] = [
    { key: 'overview', label: t('h.tab.overview') },
    ...(d.settings.adaptation_enabled ? [{ key: 'adaptation' as Tab, label: t('h.tab.adaptation') }] : []),
    { key: 'people', label: t('h.tab.people') },
    { key: 'help', label: d.help_open ? `${t('h.tab.help')} · ${d.help_open}` : t('h.tab.help') },
    ...(manage ? [{ key: 'settings' as Tab, label: t('h.tab.settings') }] : []),
  ];
  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('nav.health')}</h1>
          <p style={{ maxWidth: 720 }}>{t('h.lead')}</p>
        </div>
        <ReportButtons />
      </div>
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === 'overview' && <Overview d={d} manage={manage} />}
      {tab === 'people' && <People manage={manage} />}
      {tab === 'help' && <Help />}
      {tab === 'adaptation' && <Adaptation />}
      {tab === 'settings' && manage && (
        <div className="stack">
          <SettingsTab s={d.settings} />
          <OwnQuestions />
        </div>
      )}
      <p className="tiny muted mt">{t('h.disclaimer', { n: d.settings.min_group })}</p>
    </>
  );
}

function Intro({ manage }: { manage: boolean }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const { refresh } = useAuth();
  const on = useMutation({
    mutationFn: () => api('health/settings', { method: 'PATCH', body: { enabled: true } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['health'] });
      refresh();
    },
  });
  const points = ['h.intro.p1', 'h.intro.p2', 'h.intro.p3', 'h.intro.p4'];
  return (
    <>
      <div className="page-head">
        <h1>{t('nav.health')}</h1>
      </div>
      <div className="card hintro">
        <div className="hintro__icon">
          <HeartPulse size={30} />
        </div>
        <h2>{t('h.intro.title')}</h2>
        <p className="muted" style={{ maxWidth: 640 }}>
          {t('h.intro.lead')}
        </p>
        <ul className="hintro__list">
          {points.map((k) => (
            <li key={k}>{t(k)}</li>
          ))}
        </ul>
        {manage ? (
          <button className="btn" onClick={() => on.mutate()} disabled={on.isPending}>
            {t('h.intro.enable')}
          </button>
        ) : (
          <Alert>{t('h.intro.askOwner')}</Alert>
        )}
      </div>
    </>
  );
}

// ---------------- обзор ----------------

function Overview({ d, manage }: { d: any; manage: boolean }) {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const [team, setTeam] = useState<any>(null);
  const [sig, setSig] = useState<any>(null);
  const labels = useMemo(() => Object.fromEntries(d.dicts.indices.map((x: any) => [x.key, x.label])), [d]);
  const start = useMutation({
    mutationFn: () => api('health/start', { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['health'] });
      toast(t('h.started'));
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  const c = d.cycle;
  const orgTrend = d.org?.trend || [];
  const orgLast = [...orgTrend].reverse().find((h: any) => h.status === 'closed') || orgTrend[orgTrend.length - 1];

  return (
    <div className="stack">
      <div className="grid-3 hstats">
        <div className="card">
          <div className="tiny muted strong">{t('h.cycle')}</div>
          {c ? (
            <>
              <div className="row" style={{ gap: 8, marginTop: 6 }}>
                <b className="display" style={{ fontSize: 22 }}>№{c.number}</b>
                <span className={`badge ${c.status === 'open' ? 'blue' : ''}`}>{t(`h.cstatus.${c.status}`)}</span>
              </div>
              {c.status === 'open' ? (
                <>
                  <div className="hbar mt">
                    <i style={{ width: `${c.rate || 0}%` }} />
                  </div>
                  <div className="small muted mt-0">
                    {t('h.answered', { a: c.completed, b: c.assigned })} · {t('h.until', { d: fmtDate(c.closes_at, lang) })}
                  </div>
                </>
              ) : (
                <div className="small muted">{d.next_start ? t('h.nextAt', { d: fmtDate(d.next_start, lang) }) : ''}</div>
              )}
            </>
          ) : (
            <>
              <p className="small muted">{t('h.noCycle')}</p>
              {manage && (
                <button className="btn sm" onClick={() => start.mutate()} disabled={start.isPending || !d.employees}>
                  <Send size={15} />
                  {t('h.startFirst')}
                </button>
              )}
            </>
          )}
        </div>
        <div className="card">
          <div className="tiny muted strong">{d.all_teams ? t('h.orgIndex') : t('h.myTeams')}</div>
          {d.all_teams ? (
            <div className="row between" style={{ marginTop: 6 }}>
              {orgLast?.suppressed ? <span className="small muted">{t('h.suppressedShort')}</span> : <Score v={orgLast?.total} big />}
              <Spark points={orgTrend.map((h: any) => (h.suppressed ? null : h.total))} />
            </div>
          ) : (
            <b className="display" style={{ fontSize: 26 }}>{d.teams.length}</b>
          )}
          <div className="small muted">{t('h.employees', { n: d.employees })}</div>
        </div>
        <div className="card">
          <div className="tiny muted strong">{t('h.attention')}</div>
          <div className="row" style={{ gap: 16, marginTop: 6 }}>
            <div className="stat">
              <b>{d.signals.length}</b>
              <span>{t('h.signalsN')}</span>
            </div>
            <div className="stat">
              <b>{d.help_open}</b>
              <span>{t('h.helpN')}</span>
            </div>
          </div>
        </div>
      </div>

      {!d.teams.length ? (
        <div className="card">
          <Empty icon={<Users size={34} />}>{manage ? t('h.noTeamsManage') : t('h.noTeams')}</Empty>
        </div>
      ) : (
        <>
          <h2 className="sec-title">{t('h.teams')}</h2>
          <div className="hteams">
            {[...d.teams]
              .sort((a: any, b: any) => {
                const ka = a.latest?.suppressed || a.latest?.total == null ? 999 : a.latest.total - a.signals_open * 10;
                const kb = b.latest?.suppressed || b.latest?.total == null ? 999 : b.latest.total - b.signals_open * 10;
                return ka - kb;
              })
              .map((tm: any) => {
              const L = tm.latest;
              const trend = tm.trend.filter((x: any) => !x.suppressed && x.total != null);
              const prev = trend.length > 1 ? trend[trend.length - 2].total : null;
              const low = L && !L.suppressed ? Object.entries(L.indices as Record<string, number>).filter(([, v]) => v < 70).sort((a, b) => a[1] - b[1]).slice(0, 2) : [];
              return (
                <button key={tm.id} className="card hteam" onClick={() => setTeam(tm)}>
                  <div className="row between" style={{ alignItems: 'flex-start' }}>
                    <div style={{ minWidth: 0 }}>
                      <b className="hteam__name">{tm.name}</b>
                      <div className="tiny muted">
                        {tm.manager ? tm.manager.name : t('h.noManager')} · {t('h.people', { n: tm.employees })}
                      </div>
                    </div>
                    {tm.signals_open > 0 && (
                      <span className="badge red">
                        <AlertTriangle size={12} />
                        {tm.signals_open}
                      </span>
                    )}
                  </div>
                  {!L ? (
                    <p className="small muted">{t('h.noData')}</p>
                  ) : L.suppressed ? (
                    <div className="hteam__lock">
                      <Lock size={16} />
                      <span className="small">{t('h.suppressed', { n: L.n, min: d.settings.min_group })}</span>
                    </div>
                  ) : (
                    <>
                      <div className="row between" style={{ alignItems: 'flex-end' }}>
                        <div className="row" style={{ gap: 8, alignItems: 'baseline' }}>
                          <Score v={L.total} big />
                          <Delta v={prev != null && L.total != null ? L.total - prev : null} />
                        </div>
                        <Spark points={tm.trend.map((x: any) => (x.suppressed ? null : x.total))} />
                      </div>
                      {low.length > 0 && (
                        <div className="hteam__low">
                          {low.map(([k, v]) => (
                            <span key={k} className={`hchip ${tone(v)}`}>
                              {labels[k]} · {Math.round(v)}
                            </span>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                  {L && <div className={`tiny rate rate--${L.rate_status}`}>{t('h.rate', { r: L.rate ?? 0 })} · {t(`h.rs.${L.rate_status}`)}</div>}
                </button>
              );
            })}
          </div>
          {d.no_team > 0 && <Alert kind="warn">{t('h.noTeamPeople', { n: d.no_team })}</Alert>}
        </>
      )}

      {d.signals.length > 0 && (
        <>
          <h2 className="sec-title">{t('h.signals')}</h2>
          <div className="stack" style={{ gap: 10 }}>
            {d.signals.map((s: any) => (
              <div key={s.id} className={`card tight hsignal hsignal--${s.kind}`}>
                <div className="row between">
                  <div className="row" style={{ gap: 10, minWidth: 0 }}>
                    <span className={`badge ${s.kind === 'drop_red' || s.kind === 'safety' ? 'red' : 'amber'}`}>{t(`h.sk.${s.kind}`)}</span>
                    <b>{s.team_name}</b>
                    <span className="small muted">
                      {s.index ? labels[s.index] : t('h.participation')}
                      {s.value != null && ` · ${Math.round(s.value)}${s.kind === 'participation' ? '%' : ''}`}
                      {s.delta != null && ` (${Math.round(s.delta)})`} · {t('h.cycleN', { n: s.cycle })}
                    </span>
                  </div>
                  <span className="badge">{t(`h.ss.${s.status}`)}</span>
                </div>
                <p className="small" style={{ margin: '8px 0 0' }}>
                  {t(`h.sh.${s.kind}`)}
                </p>
                {s.after && (
                  <p className="small strong" style={{ margin: '6px 0 0' }}>
                    {t('h.afterPlan', { a: Math.round(s.value), b: Math.round(s.after.value), n: s.after.cycle })}{' '}
                    <span className={`hdelta ${s.after.value >= s.value ? 'up' : 'down'}`}>
                      {s.after.value >= s.value ? '▲' : '▼'} {Math.abs(Math.round(s.after.value - s.value))}
                    </span>
                  </p>
                )}
                {s.action_text && (
                  <p className="small" style={{ margin: '6px 0 0' }}>
                    <b>{t('h.plan')}:</b> {s.action_text}
                    {s.action_owner && ` — ${s.action_owner}`}
                    {s.action_due && `, ${t('h.due')} ${fmtDate(s.action_due, lang)}`}
                  </p>
                )}
                <div className="row mt-0" style={{ marginTop: 10 }}>
                  <button className="btn sm secondary" onClick={() => setSig(s)}>
                    {s.action_text ? t('h.editPlan') : t('h.makePlan')}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
      {team && <TeamModal team={team} labels={labels} onClose={() => setTeam(null)} />}
      {sig && <SignalModal s={sig} onClose={() => setSig(null)} />}
    </div>
  );
}

function TeamModal({ team, labels, onClose }: { team: any; labels: Record<string, string>; onClose: () => void }) {
  const { t, lang } = useI18n();
  const q = useQuery({ queryKey: ['health-team', team.id], queryFn: () => api<any>(`health/teams/${team.id}/stats`) });
  const hist = (q.data?.history || []).slice(-6);
  const keys = q.data?.dicts.indices.map((x: any) => x.key) || [];
  return (
    <Modal open onClose={onClose} title={team.name} width={760}>
      {q.isLoading ? (
        <Loading />
      ) : (
        <>
          <p className="small muted" style={{ marginTop: 0 }}>
            {t('h.teamHelp', { n: q.data.min_group })}
          </p>
          {hist.every((h: any) => h.suppressed) ? (
            <div className="hteam__lock">
              <Lock size={16} />
              <span className="small">{t('h.teamSmall', { n: q.data.min_group })}</span>
            </div>
          ) : (
          <div className="table-wrap">
            <table className="table htable">
              <thead>
                <tr>
                  <th>{t('h.index')}</th>
                  {hist.map((h: any) => (
                    <th key={h.cycle} className="nowrap">
                      №{h.cycle}
                      <div className="tiny muted">{fmtDate(h.date, lang)}</div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>
                    <b>{t('h.total')}</b>
                  </td>
                  {hist.map((h: any) => (
                    <td key={h.cycle}>{h.suppressed ? <Lock size={14} className="muted" /> : <Score v={h.total} />}</td>
                  ))}
                </tr>
                {keys.map((k: string) => (
                  <tr key={k}>
                    <td>{labels[k]}</td>
                    {hist.map((h: any) => (
                      <td key={h.cycle}>{h.suppressed ? '' : h.indices[k] != null ? <span className={`hcell ${tone(h.indices[k])}`}>{Math.round(h.indices[k])}</span> : <span className="muted">·</span>}</td>
                    ))}
                  </tr>
                ))}
                {Object.entries((q.data.custom || {}) as Record<string, string>)
                  .filter(([code]) => hist.some((h: any) => h.custom && h.custom[code] != null))
                  .map(([code, text]) => (
                    <tr key={code}>
                      <td>
                        <span className="badge blue" style={{ marginRight: 6 }}>
                          {t('h.ownQ')}
                        </span>
                        {text}
                      </td>
                      {hist.map((h: any) => (
                        <td key={h.cycle}>{!h.suppressed && h.custom && h.custom[code] != null ? <span className={`hcell ${tone(h.custom[code])}`}>{Math.round(h.custom[code])}</span> : <span className="muted">·</span>}</td>
                      ))}
                    </tr>
                  ))}
                <tr>
                  <td className="muted">{t('h.rateRow')}</td>
                  {hist.map((h: any) => (
                    <td key={h.cycle} className="small muted">
                      {h.completed}/{h.assigned}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
          )}
          <p className="tiny muted">{t('h.dotHelp')}</p>
          <TeamPlan teamId={team.id} />
        </>
      )}
    </Modal>
  );
}

function TeamPlan({ teamId }: { teamId: number }) {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ['health-plan', teamId, lang], queryFn: () => api<any>(`health/teams/${teamId}/plan`) });
  const [taken, setTaken] = useState<Record<string, boolean>>({});
  const [form, setForm] = useState<Record<string, { owner: string; due: string }>>({});
  const apply = useMutation({
    mutationFn: (code: string) => api(`health/teams/${teamId}/plan/apply`, { method: 'POST', body: { code, ...(form[code] || {}) } }),
    onSuccess: (_d, code) => {
      setTaken({ ...taken, [code]: true });
      qc.invalidateQueries({ queryKey: ['health'] });
      toast(t('h.plan.added'));
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return null;
  const d = q.data;
  return (
    <div className="hplan">
      <h3 style={{ margin: '0 0 4px' }}>{t('h.plan.title')}</h3>
      <p className="small muted" style={{ marginTop: 0 }}>{t('h.plan.lead')}</p>
      {d.state === 'no_data' && <Alert kind="info">{t('h.plan.noData')}</Alert>}
      {d.state === 'ok' && <Alert kind="ok">{t('h.plan.ok')}</Alert>}
      {(d.problems.length > 0 || d.strengths.length > 0) && (
        <div className="hplan__facts">
          {d.problems.length > 0 && (
            <div>
              <div className="tiny muted strong">{t('h.plan.problems')}</div>
              {d.problems.map((p: any) => (
                <div key={p.index} className="hplan__fact">
                  <span>{p.label}</span>
                  <b className={`hscore ${tone(p.value)}`}>
                    {p.value}
                    {p.delta != null && <small> {p.delta > 0 ? '+' : '−'}{Math.abs(Math.round(p.delta))}</small>}
                  </b>
                </div>
              ))}
            </div>
          )}
          {d.strengths.length > 0 && (
            <div>
              <div className="tiny muted strong">{t('h.plan.strengths')}</div>
              {d.strengths.map((p: any) => (
                <div key={p.index} className="hplan__fact">
                  <span>{p.label}</span>
                  <b className={`hscore ${tone(p.value)}`}>{p.value}</b>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      {d.measures.length > 0 && (
        <>
          <div className="tiny muted strong" style={{ marginTop: 12 }}>{t('h.plan.measures')}</div>
          <div className="stack" style={{ gap: 10, marginTop: 6 }}>
            {d.measures.map((m: any, i: number) => (
              <div key={m.code} className="hplan__m">
                <div className="row between" style={{ alignItems: 'flex-start', gap: 10 }}>
                  <b>
                    {i + 1}. {m.title}
                  </b>
                </div>
                {m.why && <div className="small muted">{m.why}</div>}
                <ol className="hplan__steps">
                  {m.steps.map((s: string) => (
                    <li key={s}>{s}</li>
                  ))}
                </ol>
                <div className="tiny">
                  <b>{t('h.plan.check')}:</b> {m.check}
                </div>
                <div className="tiny muted">
                  {t('h.plan.source')}:{' '}
                  <a href={m.source.url} target="_blank" rel="noreferrer">
                    {m.source.name} ↗
                  </a>
                </div>
                <div className="hplan__take">
                  <input className="input" placeholder={t('h.plan.owner')} value={form[m.code]?.owner || ''} onChange={(e) => setForm({ ...form, [m.code]: { owner: e.target.value, due: form[m.code]?.due || '' } })} />
                  <input className="input" type="date" aria-label={t('h.plan.due')} value={form[m.code]?.due || ''} onChange={(e) => setForm({ ...form, [m.code]: { owner: form[m.code]?.owner || '', due: e.target.value } })} />
                  <button className="btn sm" disabled={taken[m.code] || apply.isPending} onClick={() => apply.mutate(m.code)}>
                    {taken[m.code] ? `✓ ${t('h.plan.taken')}` : t('h.plan.take')}
                  </button>
                </div>
              </div>
            ))}
          </div>
          <p className="tiny muted" style={{ marginBottom: 0 }}>{d.source === 'ai' ? t('h.plan.ai') : t('h.plan.rules')}</p>
        </>
      )}
    </div>
  );
}

function SignalModal({ s, onClose }: { s: any; onClose: () => void }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const [v, setV] = useState({ note: s.note || '', action_text: s.action_text || '', action_owner: s.action_owner || '', action_due: s.action_due || '' });
  const save = useMutation({
    mutationFn: (status?: string) => api(`health/signals/${s.id}`, { method: 'PATCH', body: { ...v, ...(status ? { status } : {}) } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['health'] });
      toast(t('common.saved'));
      onClose();
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  return (
    <Modal
      open
      onClose={onClose}
      title={`${s.team_name}: ${t(`h.sk.${s.kind}`)}`}
      footer={
        <>
          <button className="btn secondary" onClick={() => save.mutate('closed')}>
            {t('h.closeSignal')}
          </button>
          <span className="spacer" />
          <button className="btn secondary" onClick={() => save.mutate('reviewed')}>
            {t('h.reviewed')}
          </button>
          <button className="btn" onClick={() => save.mutate(undefined)} disabled={save.isPending}>
            {t('common.save')}
          </button>
        </>
      }
    >
      <p className="small muted" style={{ marginTop: 0 }}>
        {t(`h.sh.${s.kind}`)} {t('h.noHunt')}
      </p>
      <div className="stack" style={{ gap: 12 }}>
        <Field label={t('h.note')}>
          <textarea className="textarea" value={v.note} onChange={(e) => setV({ ...v, note: e.target.value })} placeholder={t('h.notePh')} />
        </Field>
        <Field label={t('h.plan')}>
          <textarea className="textarea" value={v.action_text} onChange={(e) => setV({ ...v, action_text: e.target.value })} placeholder={t('h.planPh')} />
        </Field>
        <div className="grid-2">
          <Field label={t('h.owner')}>
            <input className="input" value={v.action_owner} onChange={(e) => setV({ ...v, action_owner: e.target.value })} />
          </Field>
          <Field label={t('h.due')}>
            <input className="input" type="date" value={v.action_due || ''} onChange={(e) => setV({ ...v, action_due: e.target.value })} />
          </Field>
        </div>
      </div>
    </Modal>
  );
}

// ---------------- сотрудники и команды ----------------

function People({ manage }: { manage: boolean }) {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const teams = useQuery({ queryKey: ['health-teams'], queryFn: () => api<any>('health/teams') });
  const emps = useQuery({ queryKey: ['health-emps'], queryFn: () => api<any[]>('health/employees') });
  const [add, setAdd] = useState(false);
  const [bulk, setBulk] = useState(false);
  const [newTeam, setNewTeam] = useState('');
  const [filter, setFilter] = useState<string>('all');
  const inv = () => {
    qc.invalidateQueries({ queryKey: ['health-teams'] });
    qc.invalidateQueries({ queryKey: ['health-emps'] });
    qc.invalidateQueries({ queryKey: ['health'] });
  };
  const mk = useMutation({
    mutationFn: () => api('health/teams', { method: 'POST', body: { name: newTeam } }),
    onSuccess: () => {
      setNewTeam('');
      inv();
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  const patchTeam = useMutation({
    mutationFn: ({ id, body }: { id: number; body: any }) => api(`health/teams/${id}`, { method: 'PATCH', body }),
    onSuccess: inv,
    onError: (e: any) => toast(e.message, 'error'),
  });
  const delTeam = useMutation({ mutationFn: (id: number) => api(`health/teams/${id}`, { method: 'DELETE' }), onSuccess: inv });
  const patchEmp = useMutation({
    mutationFn: ({ id, body }: { id: number; body: any }) => api(`health/employees/${id}`, { method: 'PATCH', body }),
    onSuccess: inv,
    onError: (e: any) => toast(e.message, 'error'),
  });
  const resend = useMutation({ mutationFn: (id: number) => api(`health/employees/${id}/resend`, { method: 'POST' }), onSuccess: () => toast(t('h.linkSent')) });

  if (teams.isLoading || emps.isLoading) return <Loading />;
  if (teams.error || emps.error) return <ErrorBox error={teams.error || emps.error} />;
  const list = (emps.data || []).filter((e: any) => filter === 'all' || String(e.team || '') === filter);
  return (
    <div className="stack">
      <div className="card">
        <div className="card__head">
          <h3>{t('h.teams')}</h3>
        </div>
        <div className="stack" style={{ gap: 8 }}>
          {teams.data.teams.map((tm: any) => (
            <div key={tm.id} className="hrow">
              <b style={{ flex: 1, minWidth: 0 }}>{tm.name}</b>
              <span className="small muted nowrap">{t('h.people', { n: tm.employees })}</span>
              {manage ? (
                <select className="select" style={{ width: 'auto', minWidth: 180 }} value={tm.manager || ''} onChange={(e) => patchTeam.mutate({ id: tm.id, body: { manager: e.target.value ? Number(e.target.value) : null } })}>
                  <option value="">{t('h.noManager')}</option>
                  {teams.data.managers.map((m: any) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="small">{tm.manager_name || t('h.noManager')}</span>
              )}
              {manage && !tm.employees && (
                <button className="btn sm ghost" onClick={() => delTeam.mutate(tm.id)}>
                  {t('common.delete')}
                </button>
              )}
            </div>
          ))}
          {!teams.data.teams.length && <p className="small muted">{t('h.noTeamsYet')}</p>}
          {manage && (
            <form
              className="row hnewteam"
              onSubmit={(e) => {
                e.preventDefault();
                if (newTeam.trim()) mk.mutate();
              }}
            >
              <input className="input" style={{ flex: 1, minWidth: 0 }} placeholder={t('h.teamPh')} value={newTeam} onChange={(e) => setNewTeam(e.target.value)} />
              <button className="btn secondary" disabled={!newTeam.trim()}>
                <Plus size={16} />
                {t('h.addTeam')}
              </button>
            </form>
          )}
          <p className="tiny muted">{t('h.managerHelp')}</p>
        </div>
      </div>

      <div className="card">
        <div className="card__head" style={{ flexWrap: 'wrap', gap: 10 }}>
          <h3>{t('h.staff')}</h3>
          <span className="spacer" />
          <select className="select" style={{ width: 'auto' }} value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">{t('common.all')}</option>
            {teams.data.teams.map((tm: any) => (
              <option key={tm.id} value={String(tm.id)}>
                {tm.name}
              </option>
            ))}
            <option value="">{t('h.withoutTeam')}</option>
          </select>
          {manage && (
            <>
              <button className="btn secondary sm" onClick={() => setBulk(true)}>
                <Upload size={15} />
                {t('h.import')}
              </button>
              <button className="btn sm" onClick={() => setAdd(true)}>
                <Plus size={15} />
                {t('h.addEmp')}
              </button>
            </>
          )}
        </div>
        {!list.length ? (
          <Empty icon={<Users size={30} />}>{t('h.noStaff')}</Empty>
        ) : (
          <div className="hemps">
            {list.map((e: any) => (
              <div key={e.id} className="hemp" style={{ opacity: e.is_active ? 1 : 0.5 }}>
                <div className="hemp__who">
                  <b>{e.full_name}</b>
                  <div className="tiny muted">
                    {e.email || t('h.noEmail')}
                    {e.position && ` · ${e.position}`}
                  </div>
                </div>
                <div className="hemp__meta small muted">
                  {fmtDate(e.hired_at, lang)}
                  {e.days != null && e.days <= 180 && <span className="badge blue" style={{ marginLeft: 6 }}>{t('h.newbie', { d: e.days })}</span>}
                </div>
                {manage ? (
                  <select className="select hemp__team" value={e.team || ''} onChange={(ev) => patchEmp.mutate({ id: e.id, body: { team: ev.target.value ? Number(ev.target.value) : null } })}>
                    <option value="">{t('h.withoutTeam')}</option>
                    {teams.data.teams.map((tm: any) => (
                      <option key={tm.id} value={tm.id}>
                        {tm.name}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="small hemp__team">{e.team_name || '—'}</span>
                )}
                {manage && (
                  <div className="hemp__act">
                    <button
                      className="icon-btn"
                      title={t('h.copyLink')}
                      aria-label={t('h.copyLink')}
                      onClick={() => copy(e.link).then(() => toast(t('h.linkCopied'))).catch(() => toast(e.link))}
                    >
                      <Link2 size={16} />
                    </button>
                    {e.email && (
                      <button className="icon-btn" title={t('h.resend')} aria-label={t('h.resend')} onClick={() => resend.mutate(e.id)}>
                        <Mail size={16} />
                      </button>
                    )}
                    <button className="btn sm ghost" onClick={() => patchEmp.mutate({ id: e.id, body: { is_active: !e.is_active } })}>
                      {e.is_active ? t('h.deactivate') : t('h.activate')}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
      {add && <AddEmployee teams={teams.data.teams} onClose={() => setAdd(false)} onDone={inv} />}
      {bulk && <ImportModal teams={teams.data.teams} onClose={() => setBulk(false)} onDone={inv} />}
    </div>
  );
}

export function AddEmployee({ teams, onClose, onDone, initial, hireId }: { teams: any[]; onClose: () => void; onDone: () => void; initial?: any; hireId?: number }) {
  const { t } = useI18n();
  const toast = useToast();
  const [v, setV] = useState({ full_name: '', email: '', position: '', team: '', hired_at: new Date().toISOString().slice(0, 10), ...(initial || {}) });
  const [err, setErr] = useState<any>({});
  const save = useMutation({
    mutationFn: () =>
      api(hireId ? `health/hire/${hireId}` : 'health/employees', { method: 'POST', body: { ...v, team: v.team ? Number(v.team) : null } }),
    onSuccess: () => {
      toast(t('h.empAdded'));
      onDone();
      onClose();
    },
    onError: (e: any) => setErr(e.fields || { detail: e.message }),
  });
  const f = (k: string) => (Array.isArray(err[k]) ? err[k][0] : err[k]);
  return (
    <Modal
      open
      onClose={onClose}
      title={hireId ? t('h.hireTitle') : t('h.addEmp')}
      footer={
        <>
          <button className="btn secondary" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button className="btn" onClick={() => save.mutate()} disabled={save.isPending}>
            {hireId ? t('h.hireBtn') : t('common.add')}
          </button>
        </>
      }
    >
      <div className="stack" style={{ gap: 12 }}>
        {hireId && <p className="small muted" style={{ margin: 0 }}>{t('h.hireHelp')}</p>}
        {err.detail && <Alert kind="danger">{err.detail}</Alert>}
        <Field label={t('auth.fullName')} error={f('full_name')}>
          <input className="input" value={v.full_name} onChange={(e) => setV({ ...v, full_name: e.target.value })} />
        </Field>
        <Field label={t('h.workEmail')} hint={t('h.emailHint')} error={f('email')}>
          <input className="input" type="email" value={v.email} onChange={(e) => setV({ ...v, email: e.target.value })} />
        </Field>
        <div className="grid-2">
          <Field label={t('h.team')} error={f('team')}>
            <select className="select" value={v.team} onChange={(e) => setV({ ...v, team: e.target.value })}>
              <option value="">—</option>
              {teams.map((tm: any) => (
                <option key={tm.id} value={tm.id}>
                  {tm.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t('h.hired')} error={f('hired_at')}>
            <input className="input" type="date" value={v.hired_at} onChange={(e) => setV({ ...v, hired_at: e.target.value })} />
          </Field>
        </div>
        <Field label={t('h.position')}>
          <input className="input" value={v.position} onChange={(e) => setV({ ...v, position: e.target.value })} />
        </Field>
      </div>
    </Modal>
  );
}

type Row = { full_name: string; email: string; position: string; team: string; hired_at: string; issues?: string[] };
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function rowIssues(r: Row, idx: number, all: Row[], existing: Set<string>): string[] {
  const out: string[] = [];
  const e = r.email.trim().toLowerCase();
  if (!r.full_name.trim()) out.push('no_name');
  if (e && !EMAIL_RE.test(e)) out.push('bad_email');
  // повтором считается только вторая и следующие строки с той же почтой — первая добавится
  else if (e && all.findIndex((x) => x.email.trim().toLowerCase() === e) < idx) out.push('dup_file');
  else if (e && existing.has(e)) out.push('exists');
  if (!e) out.push('no_email');
  return out;
}

function ImportModal({ teams, onClose, onDone }: { teams: any[]; onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [text, setText] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [meta, setMeta] = useState<any>(null);
  const [existing, setExisting] = useState<Set<string>>(new Set());
  const [err, setErr] = useState('');
  const parse = useMutation({
    mutationFn: () => {
      if (file) {
        const fd = new FormData();
        fd.append('file', file);
        return api<any>('health/import', { method: 'POST', form: fd });
      }
      return api<any>('health/import', { method: 'POST', body: { text } });
    },
    onSuccess: (d) => {
      setErr('');
      setMeta(d);
      setExisting(new Set(d.rows.filter((r: Row) => r.issues?.includes('exists')).map((r: Row) => r.email)));
      setRows(d.rows.map((r: Row) => ({ ...r, team: r.team || '' })));
    },
    onError: (e: any) => setErr(e.message),
  });
  const list = rows || [];
  const checked = list.map((r, i) => ({ ...r, issues: rowIssues(r, i, list, existing) }));
  const blocking = (r: Row) => (r.issues || []).some((x) => ['no_name', 'bad_email', 'dup_file', 'exists'].includes(x));
  const ok = checked.filter((r) => !blocking(r));
  const known = new Set(teams.map((x: any) => x.name.toLowerCase()));
  const newTeams = [...new Set(ok.map((r) => r.team.trim()).filter((n) => n && !known.has(n.toLowerCase())))];
  const save = useMutation({
    mutationFn: () => api<any>('health/employees', { method: 'POST', body: { items: ok.map((r) => ({ full_name: r.full_name, email: r.email, position: r.position, hired_at: r.hired_at, team_name: r.team })) } }),
    onSuccess: (r) => {
      onDone();
      toast(t('h.bulkDone', { n: r.created.length }));
      if (!r.errors.length) onClose();
      else setErr(`${t('h.bulkErr')}: ${r.errors.map((x: any) => x.email || x.row).join(', ')}`);
    },
    onError: (e: any) => setErr(e.message),
  });
  const set = (i: number, k: keyof Row, v: string) => setRows(list.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const del = (i: number) => setRows(list.filter((_, j) => j !== i));
  const fieldLabel: Record<string, string> = { full_name: t('auth.fullName'), last_name: t('h.f.last'), first_name: t('h.f.first'), middle_name: t('h.f.middle'), email: 'Email', position: t('h.position'), team: t('h.team'), hired_at: t('h.hired') };

  return (
    <Modal
      open
      onClose={onClose}
      width={rows ? 1100 : 640}
      title={t('h.import')}
      footer={
        rows ? (
          <>
            <button className="btn secondary" onClick={() => setRows(null)}>
              {t('common.back')}
            </button>
            <span className="spacer" />
            <button className="btn" onClick={() => save.mutate()} disabled={!ok.length || save.isPending}>
              {t('h.bulkAdd', { n: ok.length })}
            </button>
          </>
        ) : (
          <>
            <button className="btn secondary" onClick={onClose}>
              {t('common.cancel')}
            </button>
            <button className="btn" onClick={() => parse.mutate()} disabled={(!file && !text.trim()) || parse.isPending}>
              {parse.isPending ? t('h.parsing') : t('h.parse')}
            </button>
          </>
        )
      }
    >
      {err && <Alert kind="danger">{err}</Alert>}
      {!rows ? (
        <div className="stack" style={{ gap: 14 }}>
          <p className="small muted" style={{ margin: 0 }}>
            {t('h.importHelp')}
          </p>
          <label className="dropzone" style={{ cursor: 'pointer' }}>
            <Upload size={26} />
            <b>{file ? file.name : t('h.pickFile')}</b>
            <span className="tiny muted">Excel (.xlsx) · CSV</span>
            <input type="file" accept=".xlsx,.xlsm,.csv,.txt,.xls" hidden onChange={(e) => setFile(e.target.files?.[0] || null)} />
          </label>
          <div className="tiny muted" style={{ textAlign: 'center' }}>
            {t('h.orPaste')}
          </div>
          <textarea className="textarea" style={{ minHeight: 110 }} placeholder={'Анна Ковалёва; anna@company.by; Менеджер; Продажи'} value={text} onChange={(e) => { setText(e.target.value); setFile(null); }} />
          <p className="tiny muted" style={{ margin: 0 }}>
            {t('h.importPrivacy')}
          </p>
        </div>
      ) : (
        <div className="stack" style={{ gap: 12 }}>
          <div className="small">
            {t('h.recognized')}:{' '}
            {Object.entries(meta.mapping as Record<string, string>).map(([k, h]) => (
              <span key={k} className="hchip" style={{ marginRight: 6 }}>
                {fieldLabel[k] || k} ← «{h}»
              </span>
            ))}
            {meta.ai_used && <span className="badge blue">{t('h.aiHelped')}</span>}
          </div>
          {newTeams.length > 0 && <Alert kind="info">{t('h.newTeams', { list: newTeams.join(', ') })}</Alert>}
          <div className="table-wrap himport">
            <table className="table">
              <thead>
                <tr>
                  <th>{t('auth.fullName')}</th>
                  <th>Email</th>
                  <th>{t('h.position')}</th>
                  <th>{t('h.team')}</th>
                  <th>{t('h.hired')}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {checked.map((r, i) => (
                  <tr key={i} className={blocking(r) ? 'bad' : ''}>
                    <td>
                      <input className="input" placeholder={t('auth.fullName')} value={r.full_name} onChange={(e) => set(i, 'full_name', e.target.value)} />
                    </td>
                    <td>
                      <input className="input" placeholder={'Email'} value={r.email} onChange={(e) => set(i, 'email', e.target.value)} />
                      {(r.issues || []).filter((x) => x !== 'no_name').map((x) => (
                        <div key={x} className={`tiny ${x === 'no_email' ? 'muted' : 'err'}`}>
                          {t(`h.iss.${x}`)}
                        </div>
                      ))}
                    </td>
                    <td>
                      <input className="input" placeholder={t('h.position')} value={r.position} onChange={(e) => set(i, 'position', e.target.value)} />
                    </td>
                    <td>
                      <input className="input" list="himport-teams" placeholder={t('h.team')} value={r.team} onChange={(e) => set(i, 'team', e.target.value)} />
                    </td>
                    <td>
                      <input className="input" type="date" value={r.hired_at} onChange={(e) => set(i, 'hired_at', e.target.value)} />
                    </td>
                    <td>
                      <button className="icon-btn" aria-label={t('common.delete')} title={t('common.delete')} onClick={() => del(i)}>
                        <Trash2 size={16} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <datalist id="himport-teams">
              {teams.map((x: any) => (
                <option key={x.id} value={x.name} />
              ))}
            </datalist>
          </div>
          <div className="row">
            <button className="btn sm secondary" onClick={() => setRows([...list, { full_name: '', email: '', position: '', team: '', hired_at: '' }])}>
              <Plus size={15} />
              {t('h.addRow')}
            </button>
            <span className="spacer" />
            <span className="small muted">{t('h.importSummary', { ok: ok.length, bad: checked.length - ok.length })}</span>
          </div>
        </div>
      )}
    </Modal>
  );
}

// ---------------- запросы помощи ----------------

function Help() {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ['health-help'], queryFn: () => api<any[]>('health/help') });
  const [reply, setReply] = useState<Record<number, string>>({});
  const upd = useMutation({
    mutationFn: ({ id, body }: { id: number; body: any }) => api(`health/help/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['health-help'] });
      qc.invalidateQueries({ queryKey: ['health'] });
      toast(t('common.saved'));
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="stack">
      <Alert>{t('h.helpInfo')}</Alert>
      {!q.data!.length ? (
        <div className="card">
          <Empty icon={<LifeBuoy size={34} />}>{t('h.helpEmpty')}</Empty>
        </div>
      ) : (
        q.data!.map((h) => (
          <div key={h.id} className={`card ${h.critical ? 'hcrit' : ''}`}>
            <div className="row between">
              <div className="row" style={{ gap: 8 }}>
                {h.critical && <span className="badge red">{t('h.critical')}</span>}
                <span className="badge blue">{h.topic_label}</span>
                <b>{h.employee ? h.employee.name : t('h.anonymous')}</b>
                <span className="small muted">
                  {h.team && `${h.team} · `}
                  {fmtDate(h.created_at, lang, true)}
                </span>
              </div>
              <span className={`badge ${h.status === 'new' ? 'amber' : h.status === 'closed' ? 'green' : 'blue'}`}>{t(`h.hs.${h.status}`)}</span>
            </div>
            {h.employee && (
              <p className="small" style={{ margin: '8px 0 0' }}>
                {t('h.contactMe')}: <a href={`mailto:${h.employee.email}`}>{h.employee.email}</a>
                {h.due_at && (
                  <span className={h.overdue ? 'strong' : 'muted'} style={h.overdue ? { color: 'var(--red)' } : undefined}>
                    {' '}
                    · {h.overdue ? t('h.overdue') : t('h.answerUntil')} {fmtDate(h.due_at, lang, true)}
                  </span>
                )}
              </p>
            )}
            {h.comment && <p style={{ margin: '10px 0 0', whiteSpace: 'pre-wrap' }}>{h.comment}</p>}
            {h.status !== 'closed' ? (
              <div className="stack mt" style={{ gap: 8 }}>
                <textarea className="textarea" style={{ minHeight: 70 }} placeholder={t('h.replyPh')} value={reply[h.id] ?? h.reply ?? ''} onChange={(e) => setReply({ ...reply, [h.id]: e.target.value })} />
                <div className="row">
                  {h.status === 'new' && (
                    <button className="btn sm secondary" onClick={() => upd.mutate({ id: h.id, body: { status: 'in_progress', reply: reply[h.id] ?? h.reply } })}>
                      {t('h.take')}
                    </button>
                  )}
                  <button className="btn sm" onClick={() => upd.mutate({ id: h.id, body: { status: 'closed', reply: reply[h.id] ?? h.reply } })}>
                    {t('h.done')}
                  </button>
                </div>
              </div>
            ) : (
              h.reply && <p className="small muted">{h.reply}</p>
            )}
          </div>
        ))
      )}
    </div>
  );
}

// ---------------- настройки ----------------

function SettingsTab({ s }: { s: any }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const { refresh } = useAuth();
  const [v, setV] = useState(s);
  const save = useMutation({
    mutationFn: (body: any) => api('health/settings', { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['health'] });
      refresh();
      toast(t('common.saved'));
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  return (
    <div className="card stack" style={{ maxWidth: 760 }}>
      <Switch checked={v.enabled} onChange={(x) => setV({ ...v, enabled: x })} label={t('h.enabled')} />
      <Switch checked={v.adaptation_enabled} onChange={(x) => setV({ ...v, adaptation_enabled: x })} label={t('h.adaptOn')} />
      <div className="grid-3">
        <Field label={t('h.period')}>
          <select className="select" value={v.cycle_days} onChange={(e) => setV({ ...v, cycle_days: Number(e.target.value) })}>
            {[7, 14, 30].map((n) => (
              <option key={n} value={n}>
                {t('h.everyN', { n })}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('h.window')}>
          <select className="select" value={v.window_days} onChange={(e) => setV({ ...v, window_days: Number(e.target.value) })}>
            {[3, 5, 7, 10, 14].filter((n) => n <= v.cycle_days).map((n) => (
              <option key={n} value={n}>
                {t('h.days', { n })}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('h.minGroup')} hint={t('h.minGroupHint')}>
          <select className="select" value={v.min_group} onChange={(e) => setV({ ...v, min_group: Number(e.target.value) })}>
            {[5, 7, 10].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <Field label={t('h.hrEmails')} hint={t('h.hrEmailsHint')}>
        <input className="input" value={v.hr_emails} onChange={(e) => setV({ ...v, hr_emails: e.target.value })} placeholder="hr@company.by" />
      </Field>
      <Field label={t('h.emergency')} hint={t('h.emergencyHint')}>
        <textarea className="textarea" value={v.emergency_note} onChange={(e) => setV({ ...v, emergency_note: e.target.value })} />
      </Field>
      <div>
        <button className="btn" onClick={() => save.mutate(v)} disabled={save.isPending}>
          {t('common.save')}
        </button>
      </div>
    </div>
  );
}

function OwnQuestions() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ['health-q'], queryFn: () => api<any>('health/questions') });
  const [text, setText] = useState('');
  const inv = () => qc.invalidateQueries({ queryKey: ['health-q'] });
  const add = useMutation({
    mutationFn: () => api('health/questions', { method: 'POST', body: { text } }),
    onSuccess: () => {
      setText('');
      inv();
    },
    onError: (e: any) => toast(e.fieldError?.('text') || e.message, 'error'),
  });
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: any }) => api(`health/questions/${id}`, { method: body ? 'PATCH' : 'DELETE', body }),
    onSuccess: inv,
    onError: (e: any) => toast(e.message, 'error'),
  });
  if (!q.data) return null;
  const active = q.data.items.filter((x: any) => x.active).length;
  return (
    <div className="card stack" style={{ maxWidth: 760 }}>
      <div>
        <h3 style={{ margin: 0 }}>{t('h.ownTitle')}</h3>
        <p className="small muted" style={{ margin: '6px 0 0' }}>
          {t('h.ownHelp', { n: q.data.max })}
        </p>
      </div>
      {q.data.items.map((x: any) => (
        <div key={x.id} className="hrow">
          <span style={{ flex: 1, minWidth: 0 }}>{x.text}</span>
          <Switch checked={x.active} onChange={(on) => patch.mutate({ id: x.id, body: { active: on } })} label="" />
          <button className="icon-btn" aria-label={t('common.delete')} onClick={() => patch.mutate({ id: x.id, body: null })}>
            <Trash2 size={16} />
          </button>
        </div>
      ))}
      {active < q.data.max ? (
        <form
          className="row hnewteam"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) add.mutate();
          }}
        >
          <input className="input" style={{ flex: 1, minWidth: 0 }} maxLength={300} placeholder={t('h.ownPh')} value={text} onChange={(e) => setText(e.target.value)} />
          <button className="btn secondary" disabled={text.trim().length < 8}>
            <Plus size={16} />
            {t('common.add')}
          </button>
        </form>
      ) : (
        <p className="small muted">{t('h.ownMax', { n: q.data.max })}</p>
      )}
      <p className="tiny muted" style={{ margin: 0 }}>
        {t('h.ownNote')}
      </p>
    </div>
  );
}

// ---------------- отчёты ----------------

function ReportButtons() {
  const { t } = useI18n();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const xlsx = async () => {
    setBusy(true);
    try {
      await downloadAuthed('health/report?file=xlsx', `team-pulse-${new Date().toISOString().slice(0, 10)}.xlsx`);
    } catch (e: any) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="row" style={{ gap: 8 }}>
      <button className="btn secondary sm" onClick={xlsx} disabled={busy} title={t('h.xlsxHint')}>
        <FileSpreadsheet size={16} />
        Excel
      </button>
      <a className="btn secondary sm" href="/report/health?print=1" target="_blank" rel="noreferrer" title={t('h.pdfHint')}>
        <FileDown size={16} />
        PDF
      </a>
    </div>
  );
}

// ---------------- адаптация ----------------

const STAGE_TONE: Record<string, string> = { done: 'green', sent: 'blue', expired: 'red', planned: '', missed: '' };

function Adaptation() {
  const { t, lang } = useI18n();
  const q = useQuery({ queryKey: ['health-adapt'], queryFn: () => api<any>('health/adaptation') });
  const [open, setOpen] = useState<number | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const items = q.data.items as any[];
  return (
    <div className="stack">
      <Alert kind="warn">{t('h.adaptNote')}</Alert>
      {!items.length ? (
        <div className="card">
          <Empty icon={<Users size={34} />}>{t('h.adaptEmpty')}</Empty>
        </div>
      ) : (
        <div className="card" style={{ padding: 0 }}>
          {items.map((e) => (
            <div key={e.id} className="hadapt">
              <div className="hadapt__who">
                <b>{e.full_name}</b>
                <div className="tiny muted">
                  {[e.position, e.team].filter(Boolean).join(' · ')} · {t('h.adaptDays', { d: e.days })}
                </div>
                {e.summary && (
                  <div className="hint-int">
                    <span className={`badge ${e.summary.level === 'settled' ? 'green' : e.summary.level === 'risk' ? 'red' : e.summary.level === 'none' ? '' : 'amber'}`}>{t(`h.int.${e.summary.level}`)}</span>
                    {e.summary.issues.length > 0 && (
                      <div className="tiny">
                        <b>{t('h.int.issues')}:</b> {e.summary.issues.join(', ')}
                      </div>
                    )}
                    {e.summary.actions.length > 0 && (
                      <ul className="tiny hint-int__do">
                        {e.summary.actions.map((a: string) => (
                          <li key={a}>{a}</li>
                        ))}
                      </ul>
                    )}
                    {e.application && (
                      <Link className="tiny" to={`/app/applications/${e.application}`}>
                        {t('h.int.profile')} →
                      </Link>
                    )}
                  </div>
                )}
              </div>
              <div className="hadapt__stages">
                {e.stages.map((sg: any) => (
                  <button
                    key={sg.day}
                    className={`hstage ${sg.status === 'done' ? `done ${tone(sg.score)}` : STAGE_TONE[sg.status] || ''} ${sg.low ? 'warn' : ''}`}
                    disabled={sg.status !== 'done'}
                    onClick={() => setOpen(sg.id)}
                    title={`${t(`h.ast.${sg.status}`)} · ${fmtDate(sg.due, lang)}`}
                  >
                    <span className="hstage__day">{t('h.dayN', { d: sg.day })}</span>
                    <span className="hstage__val">
                      {sg.status === 'done' ? Math.round(sg.score ?? 0) : t(`h.ast.${sg.status}`)}
                      {sg.contact && sg.contact !== 'none' && <MessageCircle size={12} />}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
      <p className="tiny muted">{t('h.adaptLegend')}</p>
      {open && <AdaptModal id={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function AdaptModal({ id, onClose }: { id: number; onClose: () => void }) {
  const { t, lang } = useI18n();
  const q = useQuery({ queryKey: ['health-adapt', id], queryFn: () => api<any>(`health/adaptation/${id}`) });
  const scale = [t('a.s1'), t('a.s2'), t('a.s3'), t('a.s4'), t('a.s5')];
  return (
    <Modal open onClose={onClose} title={q.data ? `${q.data.employee}: ${t('h.dayN', { d: q.data.day })}` : '…'} width={640}>
      {!q.data ? (
        <Loading />
      ) : (
        <div className="stack" style={{ gap: 10 }}>
          <div className="small muted">
            {fmtDate(q.data.completed_at, lang, true)} · {t('h.adaptScore')}: <b className={`hscore ${tone(q.data.score)}`}>{Math.round(q.data.score ?? 0)}</b>
          </div>
          {q.data.items.map((x: any) => (
            <div key={x.code} className={`hans ${x.low ? 'low' : ''}`}>
              <span>{x.text}</span>
              <b>{x.value ? scale[x.value - 1] : t('h.skipped')}</b>
            </div>
          ))}
          {q.data.comment && (
            <div className="preq">
              <div className="tiny muted">{q.data.open}</div>
              <p style={{ margin: '4px 0 0', whiteSpace: 'pre-wrap' }}>{q.data.comment}</p>
            </div>
          )}
          {q.data.contact && <Alert kind="info">{t('h.adaptContact', { c: q.data.contact })}</Alert>}
        </div>
      )}
    </Modal>
  );
}
