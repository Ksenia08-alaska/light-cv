import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Clock, CreditCard, Layers, Sparkles } from 'lucide-react';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { fmtDate } from '../../lib/format';
import { Alert, Bar, ErrorBox, Field, Loading, Modal, Seg, useToast } from '../../components/ui';
import { ApiError } from '../../lib/api';
import { contactError, filterContact, type ContactMethod } from '../../lib/contact';

type Bal = { granted: number; used: number; reserved: number; available: number; allocated: number; free: number; expiring: number; queued: number; period_start: string; period_end: string | null };
type Billing = {
  balance: Bal;
  plan: { code: string; name: string; credits_per_month: number; vacancies: number; users: number; price_month: number; price_year: number; is_trial: boolean };
  subscription: { cycle: 'month' | 'year'; started_at: string; paid_until: string; status: string } | null;
  renews_soon: boolean;
  is_free: boolean;
};

const money = (v: number) => `$${v % 1 ? v.toFixed(2) : v}`;

type ReqItem = { kind: 'plan'; plan: string; cycle: 'month' | 'year'; label: string } | { kind: 'topup'; amount: number; label: string };
type Method = ContactMethod;
const CONTACT_KEY = 'lcv.payContact';

function loadContact(): { method: Method; contact: string } | null {
  try {
    const v = JSON.parse(localStorage.getItem(CONTACT_KEY) || 'null');
    return v && ['telegram', 'phone', 'email'].includes(v.method) ? v : null;
  } catch {
    return null;
  }
}

/** Заявка на тариф или пакет: оплата пока по счёту — спрашиваем, как связаться, заявку получает команда Light CV. */
function RequestDialog({ item, onClose, onSent }: { item: ReqItem | null; onClose: () => void; onSent: () => void }) {
  const { t } = useI18n();
  const { me } = useAuth();
  const toast = useToast();
  const saved = loadContact();
  const savedOk = saved && !contactError(saved.method, saved.contact) ? saved : null;
  const [method, setMethod] = useState<Method>(savedOk?.method || 'telegram');
  const [contact, setContact] = useState(savedOk?.contact || '');
  const [comment, setComment] = useState('');
  const [err, setErr] = useState<string | undefined>();
  const req = useMutation({
    mutationFn: (body: Record<string, unknown>) => api('billing/request', { method: 'POST', body }),
  });
  if (!item) return null;
  const pick = (m: Method) => {
    setMethod(m);
    setErr(undefined);
    // при смене способа связи оставляем введённое, только если оно подходит новому способу
    if (m === 'email') setContact(contactError('email', contact) ? me?.user.email || '' : contact);
    else setContact(contactError(m, contact) ? '' : contact);
  };
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const bad = contactError(method, contact);
    if (bad) return setErr(t(bad));
    const { label, ...rest } = item;
    req.mutate(
      { ...rest, contact_method: method, contact: contact.trim(), comment: comment.trim() },
      {
        onSuccess: () => {
          try {
            localStorage.setItem(CONTACT_KEY, JSON.stringify({ method, contact: contact.trim() }));
          } catch {
            /* хранилище недоступно — не страшно */
          }
          toast(t('bl.requested'));
          onSent();
          onClose();
        },
        onError: (e: any) => {
          const f = e instanceof ApiError ? e.fieldError('contact') || e.fieldError('contact_method') : undefined;
          if (f) setErr(f);
          else toast(e.message, 'error');
        },
      },
    );
  };
  return (
    <Modal open onClose={onClose} title={t('rq.title')} width={480}>
      <form className="stack" style={{ gap: 14 }} onSubmit={submit}>
        <div className="rq-what">
          <span className="tiny muted">{t('rq.what')}</span>
          <b>{item.label}</b>
        </div>
        <Field label={t('rq.how')} error={err}>
          <Seg value={method} onChange={pick} options={(['telegram', 'phone', 'email'] as Method[]).map((m) => ({ value: m, label: t(`rq.${m}`) }))} />
          <input
            className="input"
            style={{ marginTop: 8 }}
            value={contact}
            onChange={(e) => {
              const raw = e.target.value;
              setContact(filterContact(method, raw));
              // недопустимые символы не вводятся — объясняем почему
              if (method === 'phone' && /[^\d+()\-\s]/.test(raw)) setErr(t('rq.digitsOnly'));
              else if (method === 'telegram' && /[А-Яа-яЁё]/.test(raw)) setErr(t('rq.latinOnly'));
              else if (method === 'telegram' && /[^@A-Za-z0-9_]/.test(raw.replace(/^(https?:\/\/)?(t\.me|telegram\.me)\//i, ''))) setErr(t('rq.nickChars'));
              else setErr(undefined);
            }}
            onBlur={() => {
              const bad = contact.trim() ? contactError(method, contact) : null;
              if (bad) setErr(t(bad));
            }}
            placeholder={t(`rq.ph.${method}`)}
            type={method === 'email' ? 'email' : method === 'phone' ? 'tel' : 'text'}
            inputMode={method === 'phone' ? 'tel' : method === 'email' ? 'email' : 'text'}
            autoComplete={method === 'email' ? 'email' : method === 'phone' ? 'tel' : 'off'}
            maxLength={method === 'email' ? 120 : method === 'phone' ? 20 : 60}
            autoFocus
            aria-invalid={!!err}
          />
        </Field>
        <Field label={t('rq.comment')} hint={t('rq.commentHint')}>
          <textarea className="input" rows={3} maxLength={600} value={comment} onChange={(e) => setComment(e.target.value)} />
        </Field>
        <p className="tiny muted" style={{ margin: 0 }}>
          {t('rq.note')}
        </p>
        <div className="row" style={{ gap: 10, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
          <button type="button" className="btn secondary" onClick={onClose}>
            {t('rq.cancel')}
          </button>
          <button className="btn" disabled={req.isPending}>
            {t('rq.send')}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function Packages({ compact = false }: { compact?: boolean }) {
  const { t, lang } = useI18n();
  const { me } = useAuth();
  const q = useQuery({ queryKey: ['billing-plans'], queryFn: () => api<any>('billing/plans', { auth: false }) });
  const [item, setItem] = useState<ReqItem | null>(null);
  const [sent, setSent] = useState<number | null>(null);
  const end = me?.organization?.billing?.balance.period_end;
  if (!q.data) return null;
  return (
    <div className="stack" style={{ gap: 10 }}>
      {!compact && <h3 style={{ margin: 0 }}>{t('bl.topups')}</h3>}
      <div className="packs">
        {q.data.topups.map((p: any) => (
          <div key={p.credits} className={`pack ${p.credits === 500 ? 'pack--hot' : ''}`}>
            <b className="pack__n">+{p.credits}</b>
            <span className="pack__price">{money(p.price)}</span>
            <span className="tiny muted">{t('bl.perAnalysis', { p: (p.price / p.credits).toFixed(3) })}</span>
            <button
              className={`btn sm ${p.credits === 500 ? '' : 'secondary'}`}
              disabled={sent === p.credits}
              onClick={() => setItem({ kind: 'topup', amount: p.credits, label: t('rq.topupLabel', { n: p.credits, price: money(p.price) }) })}
            >
              {sent === p.credits ? '✓' : t('bl.request')}
            </button>
          </div>
        ))}
      </div>
      <p className="tiny muted" style={{ margin: 0 }}>
        {end ? t('bl.topupNote', { d: ` (${fmtDate(end, lang)})` }) : t('bl.topupNoteFree')} {t('bl.manual')}
      </p>
      <RequestDialog item={item} onClose={() => setItem(null)} onSent={() => item?.kind === 'topup' && setSent(item.amount)} />
    </div>
  );
}

export function CreditsMeter() {
  const { t } = useI18n();
  const { me } = useAuth();
  const b = me?.organization?.billing?.balance;
  if (!b) return null;
  return (
    <div>
      <div className="row between small">
        <span className="strong">{t('bl.used')}</span>
        <span>
          {b.used} / {b.granted} · {t('bl.freeToAllocate')}: <b>{b.free}</b>
        </span>
      </div>
      <Bar value={Math.min(100, ((b.used + b.reserved) / Math.max(1, b.granted)) * 100)} yellow={b.available === 0} />
    </div>
  );
}

/** Кредиты закончились: анкеты принимаются, анализ ждёт. */
export function CreditsOut() {
  const { t } = useI18n();
  const { me } = useAuth();
  const bl = me!.organization!.billing;
  return (
    <div className="cr-out card">
      <div className="cr-out__art" aria-hidden="true">
        <span className="cr-ticket cr-ticket--1" />
        <span className="cr-ticket cr-ticket--2" />
        <span className="cr-ticket cr-ticket--3">
          <b>0</b>
        </span>
      </div>
      <div className="cr-out__text">
        <h2>{bl.is_free ? t('bl.outTitleFree') : t('bl.outTitle')}</h2>
        <p>{t('bl.outText')}</p>
        {bl.balance.queued > 0 && <p className="strong">{t('bl.queued')}: {bl.balance.queued}</p>}
      </div>
      {bl.is_free ? (
        <>
          <PlanCards />
          <Packages />
        </>
      ) : (
        <Packages />
      )}
    </div>
  );
}

export function PlanCards() {
  const { t } = useI18n();
  const { me } = useAuth();
  const q = useQuery({ queryKey: ['billing-plans'], queryFn: () => api<any>('billing/plans', { auth: false }) });
  const [cycle, setCycle] = useState<'month' | 'year'>('month');
  const [item, setItem] = useState<ReqItem | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const current = me?.organization?.billing?.subscription ? me.organization.billing.plan.code : null;
  if (!q.data) return null;
  return (
    <div className="stack" style={{ gap: 12 }}>
      <div className="row between" style={{ flexWrap: 'wrap', gap: 10 }}>
        <h3 style={{ margin: 0 }}>{t('bl.plans')}</h3>
        <div className="row" style={{ gap: 10 }}>
          <span className="badge green">{t('bl.save')}</span>
          <Seg value={cycle} onChange={setCycle} options={[{ value: 'month', label: t('bl.month') }, { value: 'year', label: t('bl.year') }]} />
        </div>
      </div>
      <div className="plans">
        {q.data.plans.map((p: any) => {
          const price = cycle === 'year' ? p.price_year : p.price_month;
          const per = cycle === 'year' ? p.price_year / 12 / p.credits_per_month : p.price_month / p.credits_per_month;
          return (
            <div key={p.code} className={`plan ${p.code === 'pro' ? 'plan--hot' : ''} ${current === p.code ? 'plan--current' : ''}`}>
              <div className="plan__name">{p.name}</div>
              <div className="plan__price">
                {money(price)} <span className="tiny muted">{cycle === 'year' ? t('bl.perYear') : t('bl.perMonth')}</span>
              </div>
              <ul className="plan__list small">
                <li>{t('bl.analyses', { n: p.credits_per_month.toLocaleString('ru-RU') })}</li>
                <li>{t('bl.vacancies', { n: p.vacancies })}</li>
                <li>{t('bl.users', { n: p.users })}</li>
                <li className="muted">{t('bl.perAnalysis', { p: per.toFixed(3) })}</li>
              </ul>
              {current === p.code ? (
                <span className="badge blue">{t('bl.current')}</span>
              ) : (
                <button
                  className={`btn sm ${p.code === 'pro' ? '' : 'secondary'}`}
                  disabled={sent === p.code + cycle}
                  onClick={() =>
                    setItem({
                      kind: 'plan',
                      plan: p.code,
                      cycle,
                      label: t('rq.planLabel', { name: p.name, cycle: cycle === 'year' ? t('bl.year').toLowerCase() : t('bl.month').toLowerCase(), price: money(price) }),
                    })
                  }
                >
                  {sent === p.code + cycle ? '✓' : t('bl.choose')}
                </button>
              )}
            </div>
          );
        })}
      </div>
      <p className="tiny muted" style={{ margin: 0 }}>
        {cycle === 'year' ? `${t('bl.yearNote')} ` : ''}
        {t('bl.manual')}
      </p>
      <RequestDialog item={item} onClose={() => setItem(null)} onSent={() => item?.kind === 'plan' && setSent(item.plan + item.cycle)} />
    </div>
  );
}

/** Раздел «Подписка и кредиты» (ТЗ 8.1). */
export function BillingPanel() {
  const { t, lang } = useI18n();
  const q = useQuery({ queryKey: ['billing'], queryFn: () => api<Billing>('billing/balance') });
  const led = useQuery({ queryKey: ['billing-ledger'], queryFn: () => api<any[]>('billing/ledger') });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const b = d.balance;
  const tiles: [string, number, string?][] = [
    ['bl.granted', b.granted],
    ['bl.used', b.used],
    ['bl.reserved', b.reserved],
    ['bl.allocated', b.allocated],
    ['bl.freeToAllocate', b.free, 'accent'],
    ...(b.period_end ? ([['bl.expiring', b.expiring]] as [string, number][]) : []),
  ];
  return (
    <div className="stack">
      <div className="card stack" style={{ gap: 14 }}>
        <div className="row between" style={{ flexWrap: 'wrap', gap: 12, alignItems: 'flex-start' }}>
          <div>
            <div className="sec-title">{t('bl.plan')}</div>
            <h2 className="display" style={{ fontSize: 26, margin: '4px 0' }}>
              {d.is_free ? t('bl.free') : d.plan.name}
            </h2>
            <div className="small muted">
              {d.is_free
                ? t('bl.freeText')
                : `${d.subscription!.cycle === 'year' ? t('bl.year') : t('bl.month')} · ${money(d.subscription!.cycle === 'year' ? d.plan.price_year : d.plan.price_month)} · ${t('bl.paidUntil', { d: fmtDate(d.subscription!.paid_until, lang) })}`}
            </div>
            {d.subscription?.cycle === 'year' && <div className="tiny muted">{t('bl.yearNote')}</div>}
          </div>
          {b.period_end && (
            <div className="row small muted" style={{ gap: 6 }}>
              <Clock size={15} />
              {t('bl.renews', { d: fmtDate(b.period_end, lang) })}
            </div>
          )}
        </div>
        {d.renews_soon && b.expiring > 0 && <Alert kind="warn">{t('bl.renewsSoon', { n: b.expiring, d: fmtDate(b.period_end!, lang) })}</Alert>}
        <div className="bl-tiles">
          {tiles.map(([k, v, cls]) => (
            <div key={k} className={`bl-tile ${cls || ''}`}>
              <b>{v.toLocaleString('ru-RU')}</b>
              <span>{t(k)}</span>
            </div>
          ))}
        </div>
        <Bar value={Math.min(100, ((b.used + b.reserved) / Math.max(1, b.granted)) * 100)} yellow={b.available === 0} />
        {b.queued > 0 && (
          <Alert kind="info">
            {t('bl.queued')}: <b>{b.queued}</b>
          </Alert>
        )}
        <p className="tiny muted" style={{ margin: 0 }}>
          {t('bl.lead')}
        </p>
      </div>

      <div className="card">
        <PlanCards />
      </div>
      <div className="card">
        <Packages />
      </div>

      <div className="card">
        <h3 className="mb">{t('bl.history')}</h3>
        {!led.data?.length ? (
          <p className="small muted">{t('bl.noHistory')}</p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <tbody>
                {led.data.slice(0, 60).map((e) => (
                  <tr key={e.id}>
                    <td className="nowrap small muted">{fmtDate(e.created_at, lang, true)}</td>
                    <td className="small">
                      <span className="row" style={{ gap: 6 }}>
                        {e.kind === 'grant' ? <Sparkles size={14} color="var(--green)" /> : e.kind === 'charge' ? <Layers size={14} /> : <CreditCard size={14} />}
                        {t(`bl.k.${e.kind}`)}
                        {e.kind === 'grant' && e.source ? ` · ${e.source}` : ''}
                      </span>
                      <div className="tiny muted">
                        {[e.campaign, e.candidate, e.note].filter(Boolean).join(' · ')}
                        {e.kind === 'grant' && e.expires_at ? ` · до ${fmtDate(e.expires_at, lang)}` : ''}
                      </div>
                    </td>
                    <td className={`num strong ${e.delta > 0 ? 'text-green' : ''}`}>{e.delta > 0 ? `+${e.delta}` : e.delta}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function BillingPage() {
  const { t } = useI18n();
  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="display">{t('bl.title')}</h1>
          <p className="muted">{t('bl.lead')}</p>
        </div>
      </div>
      <BillingPanel />
    </div>
  );
}

/** Лимит анализов вакансии на текущий месяц (ТЗ 4 и 8.2). */
export function BudgetCard({ campaignId, canEdit }: { campaignId: number; canEdit: boolean }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const { refresh } = useAuth();
  const q = useQuery({ queryKey: ['budget', campaignId], queryFn: () => api<any>(`campaigns/${campaignId}/budget`) });
  const [val, setVal] = useState<string>('');
  const [auto, setAuto] = useState<boolean | null>(null);
  const save = useMutation({
    mutationFn: (limit: number) => api<any>(`campaigns/${campaignId}/budget`, { method: 'PUT', body: { limit, ...(auto !== null ? { auto_renew: auto } : {}) } }),
    onSuccess: (d) => {
      qc.setQueryData(['budget', campaignId], d);
      qc.invalidateQueries({ queryKey: ['campaign', String(campaignId)] });
      qc.invalidateQueries({ queryKey: ['billing'] });
      setVal('');
      refresh();
      toast(t('bg.saved'));
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  if (q.isLoading) return <div className="card"><Loading /></div>;
  if (!q.data) return null;
  const b = q.data;
  const org = b.org;
  const done = b.used + b.reserved;
  const pct = b.limit ? Math.round((done / b.limit) * 100) : 0;
  const maxPossible = done + Math.max(0, b.remaining) + org.free;
  const n = val === '' ? b.limit : Number(val);
  const changed = val !== '' && n !== b.limit;
  const tooMuch = n > maxPossible;
  return (
    <div className="card stack budget" style={{ gap: 12 }}>
      <div className="row between" style={{ flexWrap: 'wrap', gap: 8 }}>
        <h3 style={{ margin: 0 }}>{t('bg.title')}</h3>
        <span className="small muted">{t('bg.orgFree', { n: org.free })}</span>
      </div>
      <div>
        <div className="row between small">
          <span className="strong">{t('bg.progress', { used: b.used, limit: b.limit })}</span>
          <span className="muted">
            {[b.reserved ? t('bg.inWork', { n: b.reserved }) : '', b.queued ? t('bg.queued', { n: b.queued }) : ''].filter(Boolean).join(' · ')}
          </span>
        </div>
        <Bar value={b.limit ? Math.min(100, pct) : 0} yellow={pct >= 95} />
      </div>
      {b.limit === 0 ? (
        <Alert kind="warn">{t('bg.zero')}</Alert>
      ) : pct >= 100 ? (
        <Alert kind="danger">{t('bg.w100')}</Alert>
      ) : pct >= 80 ? (
        <Alert kind="warn">{t('bg.w80', { p: pct })}</Alert>
      ) : null}
      {canEdit && (
        <>
          <div className="budget__row">
            <input className="input" type="number" min={done} max={maxPossible} value={val === '' ? b.limit : val} onChange={(e) => setVal(e.target.value)} aria-label={t('bg.title')} />
            <div className="budget__quick">
              {b.suggested.map((s: number) => (
                <button key={s} type="button" className={`qchip ${n === s ? "on" : ""}`} disabled={s < done || s > maxPossible} onClick={() => setVal(String(s))}>
                  {s}
                </button>
              ))}
            </div>
            <button className="btn" disabled={!changed || tooMuch || n < done || save.isPending} onClick={() => window.confirm(t('bg.confirm', { a: b.limit, b: n })) && save.mutate(n)}>
              {t('bg.save')}
            </button>
          </div>
          <label className="row small" style={{ gap: 8 }}>
            <input type="checkbox" checked={auto ?? b.auto_renew} onChange={(e) => setAuto(e.target.checked)} />
            {t('bg.auto')}
          </label>
          <p className="tiny muted" style={{ margin: 0 }}>
            {t('bg.hint')}
          </p>
          {tooMuch && (
            <Link className="small" to="/app/billing">
              {t('bg.buy')} →
            </Link>
          )}
        </>
      )}
    </div>
  );
}
