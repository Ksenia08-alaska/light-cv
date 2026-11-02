import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Printer } from 'lucide-react';
import { api } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { ErrorBox, Loading, Logo } from '../../components/ui';
import { Spark, tone } from '../../components/charts';

/** Печатная версия отчёта «Пульса команды» — «Сохранить как PDF» в окне печати браузера. */
export default function HealthReport() {
  const { t, lang } = useI18n();
  const [sp] = useSearchParams();
  const q = useQuery({ queryKey: ['health-report'], queryFn: () => api<any>('health/report?cycles=6') });
  useEffect(() => {
    document.title = `Light CV — ${t('nav.health')}`;
    if (q.data && sp.get('print') === '1') setTimeout(() => window.print(), 600);
  }, [q.data]); // eslint-disable-line react-hooks/exhaustive-deps
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const r = q.data;
  const keys = Object.keys(r.labels);
  const last = (h: any[]) => [...h].reverse().find((x) => x.status === 'closed') || h[h.length - 1];
  const orgLast = r.org_trend ? last(r.org_trend) : null;
  const signals = r.teams.flatMap((tm: any) => tm.signals.map((s: any) => ({ ...s, team: tm.name })));
  const st: Record<string, string> = { done: t('h.ast.done'), sent: t('h.ast.sent'), expired: t('h.ast.expired'), planned: t('h.ast.planned'), missed: t('h.ast.missed') };
  return (
    <div className="report">
      <div className="report__bar noprint">
        <button className="btn" onClick={() => window.print()}>
          <Printer size={16} />
          {t('h.savePdf')}
        </button>
        <span className="small muted">{t('h.savePdfHint')}</span>
      </div>
      <header className="report__head">
        <Logo dark={false} size={22} />
        <div>
          <h1>
            {t('nav.health')} · {r.org}
          </h1>
          <div className="small muted">
            {t('h.reportAt', { d: fmtDate(r.generated_at, lang, true) })} · {t('h.reportMin', { n: r.min_group })}
          </div>
        </div>
      </header>

      <section className="report__kpis">
        {orgLast && (
          <div>
            <span>{t('h.orgIndex')}</span>
            <b className={`hscore big ${tone(orgLast.total)}`}>{orgLast.suppressed ? '—' : Math.round(orgLast.total)}</b>
            <Spark points={r.org_trend.map((h: any) => (h.suppressed ? null : h.total))} w={140} />
          </div>
        )}
        <div>
          <span>{t('h.teams')}</span>
          <b className="hscore big">{r.teams.length}</b>
        </div>
        <div>
          <span>{t('h.signalsOpen')}</span>
          <b className="hscore big">{signals.filter((s: any) => s.status_code !== 'closed').length}</b>
        </div>
        <div>
          <span>{t('h.tab.help')}</span>
          <b className="hscore big">{r.help.total}</b>
        </div>
      </section>

      <h2>{t('h.teams')}</h2>
      <table className="report__table">
        <thead>
          <tr>
            <th>{t('h.team')}</th>
            <th>{t('h.total')}</th>
            <th>{t('h.trend')}</th>
            {keys.map((k) => (
              <th key={k} className="rot" title={r.labels[k]}>
                {t(`h.short.${k}`)}
              </th>
            ))}
            <th>{t('h.rateRow')}</th>
          </tr>
        </thead>
        <tbody>
          {r.teams.map((tm: any) => {
            const L = tm.history.length ? last(tm.history) : null;
            return (
              <tr key={tm.id}>
                <td>
                  <b>{tm.name}</b>
                  <div className="tiny muted">{tm.manager}</div>
                </td>
                {!L || L.suppressed ? (
                  <td colSpan={keys.length + 2} className="muted small">
                    {L ? t('h.suppressed', { n: L.n, min: r.min_group }) : t('h.noData')}
                  </td>
                ) : (
                  <>
                    <td>
                      <b className={`hscore ${tone(L.total)}`}>{Math.round(L.total)}</b>
                    </td>
                    <td>
                      <Spark points={tm.history.map((h: any) => (h.suppressed ? null : h.total))} w={90} h={26} />
                    </td>
                    {keys.map((k) => {
                      // сменные шкалы (развитие, руководство) — последний замер, даже если он был в прошлых опросах
                      const v = L.indices[k] ?? [...tm.history].reverse().find((h: any) => !h.suppressed && h.indices[k] != null)?.indices[k];
                      return <td key={k}>{v != null ? <span className={`hcell ${tone(v)}`}>{Math.round(v)}</span> : <span className="muted">·</span>}</td>;
                    })}
                  </>
                )}
                <td className="small">{L ? `${L.completed}/${L.assigned}` : ''}</td>
              </tr>
            );
          })}
        </tbody>
      </table>

      {r.teams.some((tm: any) => tm.review && tm.review.state !== 'no_data') && (
        <>
          <h2>{t('h.plan.title')}</h2>
          <table className="report__table">
            <thead>
              <tr>
                <th>{t('h.team')}</th>
                <th>{t('h.plan.problems')}</th>
                <th>{t('h.plan.measures')}</th>
              </tr>
            </thead>
            <tbody>
              {r.teams
                .filter((tm: any) => tm.review && tm.review.state !== 'no_data')
                .map((tm: any) => (
                  <tr key={tm.id}>
                    <td>
                      <b>{tm.name}</b>
                      {tm.review.strengths.length > 0 && (
                        <div className="tiny muted">
                          {t('h.plan.strengths')}: {tm.review.strengths.map((s: any) => `${s.label} ${s.value}`).join(', ')}
                        </div>
                      )}
                    </td>
                    <td className="small">
                      {tm.review.problems.length
                        ? tm.review.problems.map((p: any) => `${p.label} ${p.value}${p.delta != null ? ` (${p.delta > 0 ? '+' : '−'}${Math.abs(Math.round(p.delta))})` : ''}`).join('; ')
                        : t('h.plan.ok')}
                    </td>
                    <td className="small">
                      {tm.review.measures.map((m: any) => (
                        <div key={m.title}>
                          • {m.title} <span className="tiny muted">({m.source})</span>
                        </div>
                      ))}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </>
      )}

      {signals.length > 0 && (
        <>
          <h2>{t('h.signals')}</h2>
          <table className="report__table">
            <thead>
              <tr>
                <th>{t('h.team')}</th>
                <th>{t('h.signal')}</th>
                <th>{t('h.index')}</th>
                <th>{t('h.plan')}</th>
                <th>{t('h.result')}</th>
              </tr>
            </thead>
            <tbody>
              {signals.map((s: any, i: number) => (
                <tr key={i}>
                  <td>{s.team}</td>
                  <td>
                    {t(`h.sk.${s.kind_code}`)} <span className="tiny muted">№{s.cycle}</span>
                    <div className="tiny muted">{t(`h.ss.${s.status_code}`)}</div>
                  </td>
                  <td className="small">
                    {s.index_code ? r.labels[s.index_code] : t('h.participation')} {s.value != null && `· ${Math.round(s.value)}`} {s.delta != null && `(${Math.round(s.delta)})`}
                  </td>
                  <td className="small">
                    {s.plan || '—'}
                    {s.owner && <div className="tiny muted">{s.owner}{s.due && ` · ${fmtDate(s.due, lang)}`}</div>}
                  </td>
                  <td className="small">{s.after != null ? `${Math.round(s.value)} → ${Math.round(s.after)}` : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <h2>{t('h.tab.help')}</h2>
      <p className="small">
        {t('h.reportHelp', { n: r.help.total, open: r.help.open, anon: r.help.anonymous })}
        {r.help.by_topic.length > 0 && ': ' + r.help.by_topic.map((x: any) => `${x.topic} — ${x.n}`).join(', ')}
      </p>

      {r.adaptation.length > 0 && (
        <>
          <h2>{t('h.tab.adaptation')}</h2>
          <table className="report__table">
            <thead>
              <tr>
                <th>{t('h.staffOne')}</th>
                {[7, 30, 90, 180].map((d) => (
                  <th key={d}>{t('h.dayN', { d })}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {r.adaptation.map((e: any) => (
                <tr key={e.id}>
                  <td>
                    <b>{e.full_name}</b>
                    <div className="tiny muted">
                      {e.team} · {t('h.adaptDays', { d: e.days })}
                    </div>
                    {e.summary && e.summary.level !== 'none' && (
                      <div className="tiny">
                        <b>{t(`h.int.${e.summary.level}`)}</b>
                        {e.summary.issues.length > 0 && ` · ${e.summary.issues.join(', ')}`}
                      </div>
                    )}
                  </td>
                  {e.stages.map((sg: any) => (
                    <td key={sg.day} className="small">
                      {sg.status === 'done' ? <span className={`hcell ${tone(sg.score)}`}>{Math.round(sg.score ?? 0)}</span> : <span className="muted">{st[sg.status]}</span>}
                      {sg.contact && sg.contact !== 'none' && <div className="tiny">{t('h.wantsTalk')}</div>}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      <p className="tiny muted report__foot">{t('h.disclaimer', { n: r.min_group })}</p>
    </div>
  );
}
