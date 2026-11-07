import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, Download, FileText, HelpCircle, Lightbulb, RefreshCw, Sparkles, Trash2, UserCheck, XCircle } from 'lucide-react';
import { AddEmployee } from './Health';
import { api, downloadAuthed } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { pick } from '../../lib/pick';
import { fmtDate } from '../../lib/format';
import { Alert, Bar, Confirm, ErrorBox, Field, Fit, IntegrityBadge, Loading, PipelineBadge, Radar, Seg, Switch, Tabs, useToast } from '../../components/ui';

type Tab = 'overview' | 'scores' | 'profile' | 'answers' | 'cv' | 'integrity' | 'history' | 'data';

export default function ApplicationView() {
  const { id } = useParams();
  const { t, lang } = useI18n();
  const [tab, setTab] = useState<Tab>('overview');
  const q = useQuery({
    queryKey: ['application', id],
    queryFn: () => api<any>(`applications/${id}`),
    refetchInterval: (query) => ((query.state.data as any)?.ai_status === 'pending' ? 6000 : false),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const a = q.data;
  const recId = a.recommended_role_id;
  const roleId = recId ?? a.roles[0]?.id;
  const rs = a.roles.find((r: any) => r.id === roleId)?.score;
  const submitted = a.status === 'submitted';

  const tabs: { key: Tab; label: string }[] = [
    { key: 'overview', label: t('app.tab.overview') },
    { key: 'scores', label: t('app.tab.scores') },
    ...(a.can_view_psychometrics ? [{ key: 'profile' as Tab, label: t('app.tab.profile') }, { key: 'answers' as Tab, label: t('app.tab.answers') }] : []),
    { key: 'cv', label: t('app.tab.cv') },
    { key: 'integrity', label: t('app.tab.integrity') },
    { key: 'history', label: t('app.tab.history') },
    { key: 'data', label: t('app.tab.data') },
  ];

  return (
    <>
      <div className="crumbs">
        <Link to="/app/campaigns">{t('nav.campaigns')}</Link> / <Link to={`/app/campaigns/${a.campaign.id}?tab=candidates`}>{a.campaign.title}</Link> /
      </div>
      <div className="page-head">
        <div style={{ minWidth: 0 }}>
          <div className="row" style={{ gap: 8, marginBottom: 8 }}>
            <PipelineBadge value={a.pipeline} />
            {submitted && <IntegrityBadge level={a.integrity?.level} />}
            {a.candidate.in_pool && <span className="badge blue">{t('app.inPool')}</span>}
            {a.candidate.anonymized && <span className="badge red">{t('cand.anonymized')}</span>}
          </div>
          <h1>{a.candidate.full_name}</h1>
          <p className="small">
            {t('app.version', { v: a.campaign_version, s: a.scoring_version || '—' })} · {fmtDate(a.submitted_at, lang, true)}
          </p>
        </div>
        {submitted && rs && (
          <div className="card tight" style={{ minWidth: 220 }}>
            <div className="tiny muted strong">{a.roles.find((r: any) => r.id === roleId)?.title}</div>
            <Fit value={rs.fit} low={rs.low} high={rs.high} insufficient={rs.insufficient} size="lg" />
            <div className="tiny muted">
              {t('cand.confidence')}: {Math.round((rs.confidence || 0) * 100)}%
            </div>
          </div>
        )}
      </div>

      {submitted && <HireBar a={a} onDone={() => q.refetch()} />}
      {!submitted && <Alert kind="warn">{t('cand.inProgress')}</Alert>}
      {submitted && a.credit_state === 'queued' && (
        <div className="mb">
          <Alert kind="warn">
            {t('app.queued')}{' '}
            <Link to={`/app/campaigns/${a.campaign_id ?? a.campaign?.id ?? ''}`}>{t('bg.title')} →</Link>
          </Alert>
        </div>
      )}
      {submitted && a.ai_status === 'pending' && (
        <div className="mb">
          <Alert>{t('app.ai.pending')}</Alert>
        </div>
      )}
      {submitted && a.ai_status === 'failed' && (
        <div className="mb">
          <Alert kind="warn">{t('app.ai.failed')}</Alert>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 320px', gap: 20, alignItems: 'start' }} className="app-grid">
        <div style={{ minWidth: 0 }}>
          <Tabs tabs={tabs} value={tab} onChange={setTab} />
          {tab === 'overview' && <Overview a={a} />}
          {tab === 'scores' && <Scores a={a} />}
          {tab === 'profile' && <Profile a={a} />}
          {tab === 'answers' && <Answers a={a} />}
          {tab === 'cv' && <Cv a={a} />}
          {tab === 'integrity' && <Integrity a={a} />}
          {tab === 'history' && <History a={a} />}
          {tab === 'data' && <DataTab a={a} />}
        </div>
        <DecisionPanel a={a} />
      </div>
    </>
  );
}

function Items({ title, items, icon }: { title: string; items: any[]; icon: React.ReactNode }) {
  const { t } = useI18n();
  if (!items?.length) return null;
  return (
    <div className="card">
      <h3 className="mb">{title}</h3>
      <ul className="list">
        {items.map((i, k) => (
          <li key={k}>
            {icon}
            <span>
              {i.text}
              {i.sources?.length > 0 && (
                <span className="tiny muted">
                  {' '}
                  · {i.sources.map((s: string) => (t(`comp.${s}`) !== `comp.${s}` ? t(`comp.${s}`) : s.toUpperCase())).join(', ')}
                </span>
              )}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Overview({ a }: { a: any }) {
  const { t } = useI18n();
  const ins = a.insights || {};
  return (
    <div className="stack">
      {ins.summary && (
        <div className="card">
          <div className="row between mb">
            <h3>{t('app.summary')}</h3>
            <span className="tiny muted row" style={{ gap: 4 }}>
              {ins.source === 'ai' ? <Sparkles size={13} /> : null}
              {ins.source === 'ai' ? t('app.sourceAi') : t('app.sourceRules')}
            </span>
          </div>
          <p style={{ margin: 0 }}>{ins.summary}</p>
        </div>
      )}
      <div className="card">
        <h3 className="mb">{t('app.allRoles')}</h3>
        <div className="stack" style={{ gap: 12 }}>
          {a.roles.map((r: any) => (
            <div key={r.id}>
              <div className="row between">
                <span className="strong small">
                  {r.title} {r.id === a.recommended_role_id && <span className="badge yellow">{t('app.recommended')}</span>}
                </span>
                <Fit value={r.score?.fit} low={r.score?.low} high={r.score?.high} insufficient={r.score?.insufficient} />
              </div>
              <Bar value={r.score?.insufficient ? null : r.score?.fit} low={r.score?.low} high={r.score?.high} />
            </div>
          ))}
        </div>
      </div>
      {ins.source !== 'ai' && (a.ai_status === 'pending' || a.ai_status === 'failed') && <Alert kind="info">{t(a.ai_status === 'pending' ? 'app.aiPending' : 'app.aiFailed')}</Alert>}
      {ins.role_fit?.length > 0 && <Items title={t('app.roleFit')} items={ins.role_fit.map((x: any) => ({ ...x, text: `${x.role}: ${x.text}` }))} icon={<CheckCircle2 size={16} color="var(--blue-500)" />} />}
      <div className="grid-2">
        <Items title={t('app.strengths')} items={ins.strengths} icon={<CheckCircle2 size={16} color="var(--green)" />} />
        <Items title={t('app.limitations')} items={ins.limitations} icon={<AlertTriangle size={16} color="var(--amber)" />} />
      </div>
      <Items title={t('app.questions')} items={ins.interview_questions} icon={<HelpCircle size={16} color="var(--blue-500)" />} />
      <Items title={t('app.tips')} items={ins.manager_tips} icon={<Lightbulb size={16} color="#c49000" />} />
      <Items title={t('app.onboarding')} items={ins.onboarding} icon={<Lightbulb size={16} color="var(--green)" />} />
      <Items title={t('app.contradictions')} items={ins.contradictions} icon={<AlertTriangle size={16} color="var(--red)" />} />
      {ins.data_gaps?.length > 0 && (
        <p className="tiny muted" style={{ margin: 0 }}>
          {t('app.dataGaps')}: {ins.data_gaps.join('; ')}
        </p>
      )}
    </div>
  );
}

function Scores({ a }: { a: any }) {
  const { t } = useI18n();
  const [roleId, setRoleId] = useState<number>(a.recommended_role_id ?? a.roles[0]?.id);
  const r = a.roles.find((x: any) => x.id === roleId);
  const s = r?.score;
  if (!s) return <Alert>{t('common.notEnoughData')}</Alert>;
  return (
    <div className="stack">
      {a.roles.length > 1 && <Seg value={String(roleId)} onChange={(v) => setRoleId(Number(v))} options={a.roles.map((x: any) => ({ value: String(x.id), label: x.title }))} />}
      <div className="card">
        <div className="row between mb">
          <Fit value={s.fit} low={s.low} high={s.high} insufficient={s.insufficient} size="lg" />
          <span className="small muted">
            {t('cand.confidence')}: <b>{Math.round(s.confidence * 100)}%</b>
          </span>
        </div>
        <div className="comp-row tiny muted strong" style={{ paddingTop: 0 }}>
          <span>{t('app.component')}</span>
          <span>{t('app.weight')}</span>
          <span>{t('app.method')}</span>
          <span className="num">{t('app.score')}</span>
        </div>
        {Object.entries(s.components).map(([k, c]: [string, any]) => (
          <div className="comp-row" key={k} style={!c.used ? { opacity: 0.55 } : undefined}>
            <span className="strong">{a.component_labels[k]}</span>
            <span className="small">{c.weight}%</span>
            <span>
              <Bar value={c.score} />
              <span className="tiny muted method">
                {c.used ? `${c.method || ''}${c.n ? ` · ${t('app.items')}: ${c.n}` : ''}` : t('app.notUsed')}
              </span>
            </span>
            <span className="num strong">{c.score != null ? Math.round(c.score) : '—'}</span>
          </div>
        ))}
      </div>
      <div className="card">
        <h3 className="mb">{t('role.required')}</h3>
        <div className="row" style={{ gap: 6 }}>
          {s.skills?.matched_required?.map((x: string) => (
            <span key={x} className="badge green">
              <CheckCircle2 size={12} />
              {x}
            </span>
          ))}
          {s.skills?.missing_required?.map((x: string) => (
            <span key={x} className="badge red">
              <XCircle size={12} />
              {x}
            </span>
          ))}
          {s.skills?.matched_nice?.map((x: string) => (
            <span key={x} className="badge blue">
              + {x}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function Profile({ a }: { a: any }) {
  const { t } = useI18n();
  const traits = a.profile?.traits || {};
  const labels = a.trait_labels || {};
  const cog = a.results?.cognitive;
  const sjt = a.results?.sjt;
  return (
    <div className="stack">
      <div className="card">
        <div className="grid-2" style={{ alignItems: 'center' }}>
          <Radar data={Object.keys(labels).map((k) => ({ label: labels[k], value: traits[k]?.score ?? null }))} size={280} />
          <div className="stack" style={{ gap: 12 }}>
            {Object.keys(labels).map((k) => (
              <div key={k}>
                <div className="row between small">
                  <span className="strong">{labels[k]}</span>
                  <b>{traits[k] ? Math.round(traits[k].score) : '—'}</b>
                </div>
                <Bar value={traits[k]?.score} yellow />
              </div>
            ))}
          </div>
        </div>
        <p className="tiny muted mt">
          {t('app.profileNote')} {a.profile?.method}
        </p>
      </div>
      {cog && (
        <div className="card">
          <div className="row between mb">
            <h3>{t('wiz.block.cognitive')}</h3>
            <b className="display" style={{ fontSize: 22 }}>
              {cog.correct}/{cog.n}
            </b>
          </div>
          <div className="grid-3">
            {Object.entries(cog.by_type || {}).map(([k, v]: [string, any]) => (
              <div key={k}>
                <div className="small strong">{t(`cog.${k}`)}</div>
                <Bar value={v} />
              </div>
            ))}
          </div>
          <p className="tiny muted mt">{t('app.cognitiveNote')}</p>
        </div>
      )}
      {sjt && (
        <div className="card">
          <h3 className="mb">SJT</h3>
          <div className="grid-3">
            {Object.entries(sjt.competencies || {}).map(([k, v]: [string, any]) => (
              <div key={k}>
                <div className="small strong">{t(`sjt.${k}`)}</div>
                <Bar value={v} />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function Answers({ a }: { a: any }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const score = useMutation({
    mutationFn: (b: { qid: string; score: number | null }) => api(`applications/${a.id}/open-score`, { method: 'POST', body: b }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['application', String(a.id)] });
      toast(t('common.saved'));
    },
  });
  const sections = ['work', 'open', 'sjt', 'cognitive', 'motivation', 'profile'];
  return (
    <div className="stack">
      {sections.map((sec) => {
        const items = (a.answers || []).filter((x: any) => x.section === sec);
        if (!items.length) return null;
        return (
          <div className="card" key={sec}>
            <h3 className="mb">{t(`c.section.${sec}`)}</h3>
            <div className="stack" style={{ gap: 14 }}>
              {items.map((x: any) => (
                <div key={x.qid} style={{ borderBottom: '1px solid var(--line)', paddingBottom: 12 }}>
                  <div className="small strong">{x.text}</div>
                  {x.type === 'open' ? (
                    <>
                      <p style={{ whiteSpace: 'pre-wrap', margin: '6px 0' }}>{x.answer}</p>
                      {x.rubric && (
                        <div className="tiny muted">
                          {t('app.rubric')}: {x.rubric}
                        </div>
                      )}
                      <div className="row mt" style={{ gap: 8 }}>
                        {x.ai_score?.score && (
                          <span className="badge blue" title={x.ai_score.rationale}>
                            <Sparkles size={12} />
                            {t('app.aiScore')}: {x.ai_score.score}/5
                          </span>
                        )}
                        {can('score_open') && (
                          <span className="row small" style={{ gap: 4 }}>
                            {t('app.manualScore')}:
                            {[1, 2, 3, 4, 5].map((n) => (
                              <button key={n} className={`btn sm ${x.manual_score === n ? '' : 'secondary'}`} style={{ minWidth: 32, padding: 0 }} onClick={() => score.mutate({ qid: x.qid, score: x.manual_score === n ? null : n })}>
                                {n}
                              </button>
                            ))}
                          </span>
                        )}
                      </div>
                      {x.ai_score?.evidence?.length > 0 && (
                        <div className="tiny muted mt">
                          {t('app.evidence')}: {x.ai_score.evidence.map((e: string) => `«${e}»`).join(' ')}
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="row small" style={{ marginTop: 4, gap: 8 }}>
                      <span>{x.answer}</span>
                      {x.correct !== undefined && <span className={`badge ${x.correct ? 'green' : 'red'}`}>{x.correct ? t('app.correct') : t('app.wrong')}</span>}
                      {x.score !== undefined && x.score !== null && (
                        <span className="badge">
                          {x.score}/{x.max}
                        </span>
                      )}
                      <span className="tiny muted">{Math.round(x.time_ms / 1000)} s</span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function Cv({ a }: { a: any }) {
  const { t, lang } = useI18n();
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const check = useMutation({
    mutationFn: (b: any) => api(`applications/${a.id}/employment-check`, { method: 'POST', body: b }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['application', String(a.id)] }),
  });
  const cv = a.cv;
  const positions = cv.data?.positions || [];
  return (
    <div className="stack">
      <div className="card">
        <div className="row between">
          <div className="row">
            <FileText size={20} />
            <b>{cv.filename || t('app.noCv')}</b>
          </div>
          {cv.has_file && (
            <button className="btn sm secondary" onClick={() => downloadAuthed(`applications/${a.id}/cv`, cv.filename || 'cv').catch((e) => toast(e.message, 'error'))}>
              <Download size={14} />
              {t('app.downloadCv')}
            </button>
          )}
        </div>
        {cv.data?.skills?.length > 0 && (
          <div className="row mt" style={{ gap: 6 }}>
            {cv.data.skills.slice(0, 30).map((s: string) => (
              <span key={s} className="chip">
                {s}
              </span>
            ))}
          </div>
        )}
      </div>
      <div className="card">
        <h3 className="mb">{t('app.checks')}</h3>
        {cv.checks?.length ? (
          <ul className="list">
            {cv.checks.map((c: any, i: number) => (
              <li key={i}>
                <AlertTriangle size={16} color={c.severity === 'check' ? 'var(--amber)' : 'var(--muted)'} />
                <span>{pick(c, lang)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted small">{t('app.noChecks')}</p>
        )}
      </div>
      {positions.length > 0 && (
        <div className="card">
          <h3>{t('app.positions')}</h3>
          <p className="tiny muted">{t('app.registryNote')}</p>
          <div className="stack mt" style={{ gap: 10 }}>
            {positions.map((p: any, i: number) => {
              const st = cv.employment_checks?.[String(i)]?.status || 'unknown';
              return (
                <div key={i} className="row between" style={{ borderBottom: '1px solid var(--line)', paddingBottom: 10 }}>
                  <div style={{ minWidth: 0 }}>
                    <b>{p.title}</b> · {p.company}
                    <div className="tiny muted">
                      {p.start || '?'} — {p.end || '?'}
                    </div>
                  </div>
                  {can('decide') ? (
                    <Seg
                      value={st}
                      onChange={(v) => check.mutate({ index: i, status: v })}
                      options={[
                        { value: 'unknown', label: t('app.unknown') },
                        { value: 'verified', label: t('app.verified') },
                        { value: 'not_found', label: t('app.notFound') },
                      ]}
                    />
                  ) : (
                    <span className="badge">{t(`app.${st === 'not_found' ? 'notFound' : st}`)}</span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
      {cv.text_preview && (
        <details className="card">
          <summary className="strong" style={{ cursor: 'pointer' }}>
            CV text
          </summary>
          <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: 13, margin: '12px 0 0' }}>{cv.text_preview}</pre>
        </details>
      )}
    </div>
  );
}

function Integrity({ a }: { a: any }) {
  const { t, lang } = useI18n();
  const { can } = useAuth();
  const toast = useToast();
  const retry = useMutation({ mutationFn: () => api(`applications/${a.id}/allow-retry`, { method: 'POST' }), onSuccess: () => toast(t('common.saved')) });
  const it = a.integrity || {};
  return (
    <div className="stack">
      <Alert>{t('app.integrityNote')}</Alert>
      <div className="card">
        <div className="row between mb">
          <IntegrityBadge level={it.level} />
        </div>
        {it.items?.length ? (
          <div className="stack" style={{ gap: 10 }}>
            {it.items.map((x: any, i: number) => (
              <div key={i} className="row between" style={{ borderBottom: '1px solid var(--line)', paddingBottom: 8 }}>
                <div>
                  <b className="small">{pick(x, lang)}</b>
                  {x.at?.length > 0 && <div className="tiny muted">{x.at.slice(0, 5).map((d: string) => fmtDate(d, lang, true)).join(' · ')}</div>}
                </div>
                <span className="badge">× {x.count}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="muted small">{t('app.noSignals')}</p>
        )}
      </div>
      <div className="card">
        <h3 className="mb">{t('app.attempts')}</h3>
        <div className="stack" style={{ gap: 6 }}>
          {a.attempts.map((s: any) => (
            <div key={s.attempt} className="row small">
              <b>#{s.attempt}</b>
              <span className="badge">{s.status}</span>
              <span className="muted">{fmtDate(s.started_at, lang, true)}</span>
              {s.annul_reason && <span className="muted">({s.annul_reason})</span>}
            </div>
          ))}
        </div>
        {can('edit_campaigns') && (
          <button className="btn sm secondary mt" onClick={() => retry.mutate()}>
            <RefreshCw size={14} />
            {t('app.allowRetry')}
          </button>
        )}
      </div>
    </div>
  );
}

function History({ a }: { a: any }) {
  const { t, lang } = useI18n();
  const { can } = useAuth();
  const qc = useQueryClient();
  const [text, setText] = useState('');
  const add = useMutation({
    mutationFn: () => api(`applications/${a.id}/comments`, { method: 'POST', body: { text } }),
    onSuccess: () => {
      setText('');
      qc.invalidateQueries({ queryKey: ['application', String(a.id)] });
    },
  });
  return (
    <div className="stack">
      <div className="card">
        <h3 className="mb">{t('app.comments')}</h3>
        <div className="timeline">
          {a.comments.map((c: any) => (
            <div className="item" key={c.id}>
              <div>
                <div className="tiny muted">
                  {c.user} · {fmtDate(c.at, lang, true)}
                </div>
                <div style={{ whiteSpace: 'pre-wrap' }}>{c.text}</div>
              </div>
            </div>
          ))}
        </div>
        {can('comment') && (
          <form
            className="stack mt"
            onSubmit={(e) => {
              e.preventDefault();
              if (text.trim()) add.mutate();
            }}
          >
            <textarea className="textarea" style={{ minHeight: 70 }} placeholder={t('app.commentPh')} value={text} onChange={(e) => setText(e.target.value)} />
            <button className="btn sm" style={{ justifySelf: 'start' }} disabled={!text.trim() || add.isPending}>
              {t('common.add')}
            </button>
          </form>
        )}
      </div>
      <div className="card">
        <h3 className="mb">{t('app.history')}</h3>
        {a.decisions.length === 0 ? (
          <p className="muted small">{t('common.empty')}</p>
        ) : (
          <div className="timeline">
            {a.decisions.map((d: any) => (
              <div className="item" key={d.id}>
                <div>
                  <div className="tiny muted">
                    {d.user} · {fmtDate(d.at, lang, true)}
                  </div>
                  <b>{t(`app.decision.${d.decision}`)}</b>
                  {d.role && <span className="muted"> · {d.role}</span>}
                  {d.reason && <div className="small">{d.reason}</div>}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function DataTab({ a }: { a: any }) {
  const { t, lang } = useI18n();
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);
  const anon = useMutation({
    mutationFn: () => api(`applications/${a.id}/anonymize`, { method: 'POST', body: { reason: 'manual' } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['application', String(a.id)] });
      toast(t('common.saved'));
    },
  });
  const c = a.candidate;
  return (
    <div className="stack">
      <div className="card">
        <h3 className="mb">{t('app.contacts')}</h3>
        <dl className="kv">
          <dt>{t('c.phone')}</dt>
          <dd>{c.phone || '—'}</dd>
          <dt>Email</dt>
          <dd>{c.email || '—'}</dd>
          <dt>Telegram</dt>
          <dd>{c.no_telegram ? t('c.noTelegram') : c.telegram ? `@${c.telegram}` : '—'}</dd>
          <dt>Instagram</dt>
          <dd>{c.no_instagram ? t('c.noInstagram') : c.instagram || '—'}</dd>
          <dt>{t('c.lang')}</dt>
          <dd>{c.language.toUpperCase()}</dd>
        </dl>
      </div>
      <div className="card">
        <h3 className="mb">{t('app.consents')}</h3>
        <div className="stack" style={{ gap: 6 }}>
          {a.consents.map((x: any, i: number) => (
            <div key={i} className="row small">
              {x.accepted ? <CheckCircle2 size={15} color="var(--green)" /> : <XCircle size={15} color="var(--muted)" />}
              <b>{x.kind}</b>
              <span className="muted">
                v{x.version} · {x.language} · {fmtDate(x.at, lang, true)}
              </span>
            </div>
          ))}
        </div>
      </div>
      {a.data_requests.length > 0 && (
        <div className="card">
          <h3 className="mb">{t('app.requests')}</h3>
          {a.data_requests.map((r: any) => (
            <div key={r.id} className="row small">
              <b>{t(`req.kind.${r.kind}`)}</b>
              <span className="badge">{t(`req.status.${r.status}`)}</span>
              <span className="muted">{r.message}</span>
            </div>
          ))}
        </div>
      )}
      {can('delete_candidate_data') && !c.anonymized && (
        <button className="btn danger" style={{ justifySelf: 'start' }} onClick={() => setConfirm(true)}>
          <Trash2 size={16} />
          {t('app.delete')}
        </button>
      )}
      <Confirm open={confirm} danger text={t('app.deleteConfirm')} onClose={() => setConfirm(false)} onConfirm={() => anon.mutate()} />
    </div>
  );
}

function DecisionPanel({ a }: { a: any }) {
  const { t } = useI18n();
  const { can, me } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const [decision, setDecision] = useState('');
  const [reason, setReason] = useState('');
  const [tell, setTell] = useState(false);
  const [message, setMessage] = useState('');
  const canTell = !!a.candidate?.email && ['shortlist', 'interview', 'offer', 'hire', 'reject'].includes(decision);
  const [roleId, setRoleId] = useState<string>(a.recommended_role_id ? String(a.recommended_role_id) : a.roles[0] ? String(a.roles[0].id) : '');
  const needReason = decision === 'reject' || decision === 'override';
  const go = useMutation({
    mutationFn: () => api(`applications/${a.id}/decision`, { method: 'POST', body: { decision, reason, role_id: roleId || null, notify_candidate: canTell && tell, message } }),
    onSuccess: (d: any) => {
      setDecision('');
      setReason('');
      setTell(false);
      setMessage('');
      if (d?.notified) toast(t('app.tellSent'));
      qc.invalidateQueries({ queryKey: ['application', String(a.id)] });
      qc.invalidateQueries({ queryKey: ['applications'] });
      toast(t('common.saved'));
    },
    onError: (e: any) => toast(e.fieldError?.('reason') || e.message, 'error'),
  });
  const rescore = useMutation({
    mutationFn: (withAi: boolean) => api(`applications/${a.id}/rescore`, { method: 'POST', body: { with_ai: withAi } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['application', String(a.id)] });
      toast(t('common.saved'));
    },
  });
  if (!can('decide') || a.status !== 'submitted') return <div />;
  const options = ['shortlist', 'interview', 'offer', 'hire', 'reject', 'override'];
  return (
    <div className="card" style={{ position: 'sticky', top: 20 }}>
      <h3 className="mb">{t('app.decide')}</h3>
      <div className="stack" style={{ gap: 12 }}>
        {a.roles.length > 1 && (
          <Field label={t('q.role')}>
            <select className="select" value={roleId} onChange={(e) => setRoleId(e.target.value)}>
              {a.roles.map((r: any) => (
                <option key={r.id} value={r.id}>
                  {r.title}
                </option>
              ))}
            </select>
          </Field>
        )}
        <div className="stack" style={{ gap: 6 }}>
          {options.map((o) => (
            <button key={o} className={`btn sm ${decision === o ? (o === 'reject' ? 'danger' : '') : 'secondary'}`} style={{ justifyContent: 'flex-start' }} onClick={() => setDecision(o)}>
              {t(`app.decision.${o}`)}
            </button>
          ))}
        </div>
        {decision && (
          <Field label={`${t('app.reason')}${needReason ? ' *' : ''}`} error={needReason && reason.trim().length < 5 ? t('app.reasonRequired') : undefined}>
            <textarea className="textarea" style={{ minHeight: 70 }} value={reason} onChange={(e) => setReason(e.target.value)} />
          </Field>
        )}
        {decision && (
          <div className="stack" style={{ gap: 8 }}>
            {canTell ? (
              <>
                <Switch checked={tell} onChange={setTell} label={<span className="small">{t('app.tell', { email: a.candidate.email })}</span>} />
                {tell && (
                  <p className="tiny muted" style={{ margin: 0 }}>
                    {t('app.tellFrom', { org: me?.organization?.name || '', email: me?.organization?.reply_to_email || me?.user.email || '' })}
                  </p>
                )}
                {tell && (
                  <Field label={t('app.tellMessage')} hint={t('app.tellHint')}>
                    <textarea className="textarea" style={{ minHeight: 80 }} value={message} onChange={(e) => setMessage(e.target.value)} />
                  </Field>
                )}
              </>
            ) : (
              !a.candidate?.email && decision !== 'override' && <p className="tiny muted" style={{ margin: 0 }}>{t('app.tellNoEmail')}</p>
            )}
          </div>
        )}
        <button className="btn" disabled={!decision || go.isPending || (needReason && reason.trim().length < 5)} onClick={() => go.mutate()}>
          {t('common.confirm')}
        </button>
        <p className="tiny muted" style={{ margin: 0 }}>
          {t('app.humanNote')}
        </p>
        {can('edit_campaigns') && (
          <div className="row" style={{ gap: 6 }}>
            <button className="btn ghost sm" onClick={() => rescore.mutate(false)}>
              <RefreshCw size={14} />
              {t('app.rescore')}
            </button>
            {a.ai_status !== 'disabled' && (
              <button className="btn ghost sm" onClick={() => rescore.mutate(true)}>
                <Sparkles size={14} />
                {t('app.rescoreAi')}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/** «Нанят → в сотрудники»: кандидат попадает в «Пульс команды» (если он включён). */
function HireBar({ a, onDone }: { a: any; onDone: () => void }) {
  const { t } = useI18n();
  const { me, can } = useAuth();
  const [open, setOpen] = useState(false);
  const teams = useQuery({ queryKey: ['health-teams'], queryFn: () => api<any>('health/teams'), enabled: open });
  if (!me?.organization?.health_enabled || !can('manage_org')) return null;
  if (a.employee_id)
    return (
      <div className="row mb" style={{ gap: 8 }}>
        <span className="badge green">
          <UserCheck size={13} />
          {t('h.isEmployee')}
        </span>
        <Link className="small" to="/app/health?tab=people">
          {t('nav.health')} →
        </Link>
      </div>
    );
  return (
    <>
      <div className="row mb">
        <button className="btn secondary sm" onClick={() => setOpen(true)}>
          <UserCheck size={15} />
          {t('h.hireBtn')}
        </button>
      </div>
      {open && teams.data && (
        <AddEmployee
          teams={teams.data.teams}
          hireId={a.id}
          initial={{ full_name: a.candidate.full_name, email: a.candidate.email || '', position: a.roles.find((r: any) => r.id === a.recommended_role_id)?.title || '' }}
          onClose={() => setOpen(false)}
          onDone={onDone}
        />
      )}
    </>
  );
}
