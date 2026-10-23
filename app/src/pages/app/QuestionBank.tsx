import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ChevronDown, ChevronRight, Pencil, Plus, RotateCcw, Trash2 } from 'lucide-react';
import { api } from '../../lib/api';
import { useI18n } from '../../lib/i18n';
import { Alert, Confirm, Field, Modal, Seg, Switch, useToast } from '../../components/ui';
import { TRAITS, TRAIT_LABELS } from './CampaignParts';

export type CatKey = 'motivation' | 'profile' | 'cognitive' | 'sjt' | 'work' | 'open';
const CATS: CatKey[] = ['motivation', 'profile', 'cognitive', 'sjt', 'work', 'open'];
const FLAG: Partial<Record<CatKey, string>> = { profile: 'include_profile', cognitive: 'include_cognitive', open: 'include_open' };
const EDIT_KEYS = ['text', 'options', 'rubric', 'trait', 'reverse'] as const;

export type Item = {
  qid: string;
  category: CatKey;
  source: 'bank' | 'custom';
  type: 'choice' | 'likert' | 'open';
  text: string;
  options: { text: string; score: number }[];
  rubric?: string;
  trait?: string | null;
  reverse?: boolean;
  role?: number | null;
  hidden: boolean;
  edited: boolean;
};

/** Изменения, сделанные в мастере до создания кампании (отправляются вместе с кампанией). */
export type LocalChanges = { overrides: Record<string, any>; custom: any[] };
export const emptyChanges = (): LocalChanges => ({ overrides: {}, custom: [] });

type Props = {
  flags: Record<string, any>;
  onFlag: (key: string, value: boolean) => void;
  campaign?: any; // режим кампании: изменения сохраняются сразу
  lang?: string; // режим мастера
  changes?: LocalChanges;
  onChanges?: (c: LocalChanges) => void;
};

// ---------- проверка на клиенте (сервер проверяет то же самое) ----------
function validate(category: CatKey, q: any, t: (k: string) => string): string | null {
  if (!q.text || q.text.trim().length < 3) return t('cat.err.text');
  if (q.type === 'choice') {
    const opts = (q.options || []).filter((o: any) => o.text.trim());
    if (opts.length < 2) return t('cat.err.options');
    if (category === 'cognitive') {
      if (opts.filter((o: any) => o.score > 0).length !== 1) return t('cat.err.correct');
    } else if (!opts.some((o: any) => o.score > 0)) return t('cat.err.score');
  }
  if (q.type === 'likert' && !q.trait) return t('cat.err.trait');
  return null;
}

function cleanBody(category: CatKey, q: any) {
  const body: any = { type: q.type, text: q.text.trim() };
  if (q.type === 'choice') body.options = q.options.filter((o: any) => o.text.trim()).map((o: any) => ({ text: o.text.trim(), score: category === 'cognitive' ? (o.score > 0 ? 3 : 0) : o.score }));
  if (q.type === 'open') body.rubric = q.rubric || '';
  if (q.type === 'likert') {
    body.trait = q.trait;
    body.reverse = !!q.reverse;
  }
  if (category === 'work') body.role = q.role ?? null;
  return body;
}

function applyLocal(base: Item[], ch: LocalChanges): Item[] {
  const out = base.map((it) => {
    const ov = ch.overrides[it.qid];
    if (!ov) return it;
    const edited = EDIT_KEYS.some((k) => k in ov);
    return { ...it, ...Object.fromEntries(EDIT_KEYS.filter((k) => k in ov).map((k) => [k, ov[k]])), hidden: !!ov.hidden, edited };
  });
  return [
    ...out,
    ...ch.custom.map((c) => ({ qid: `new:${c._id}`, source: 'custom' as const, hidden: false, edited: false, role: null, ...c })),
  ];
}

// ---------- основной блок ----------
export function QuestionCategories(p: Props) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const remote = !!p.campaign;
  const cid = p.campaign?.id;

  const remoteQ = useQuery({ queryKey: ['catalog', cid], queryFn: () => api<any>(`campaigns/${cid}/catalog`), enabled: remote });
  const defaultQ = useQuery({ queryKey: ['catalog-default', p.lang], queryFn: () => api<any>(`catalog/default?lang=${p.lang}`), enabled: !remote });
  const data = remote ? remoteQ.data : defaultQ.data;

  const items: Item[] = useMemo(() => {
    if (!data) return [];
    const all: Item[] = data.categories.flatMap((c: any) => c.items);
    return remote ? all : applyLocal(all, p.changes || emptyChanges());
  }, [data, remote, p.changes]);

  const perAttempt = data?.per_attempt || { cognitive: 8, sjt: 5 };
  const serverWarnings: any[] = remote ? remoteQ.data?.warnings || [] : [];

  const onDone = (d: any) => {
    qc.setQueryData(['catalog', cid], d);
    qc.invalidateQueries({ queryKey: ['campaign', cid] });
  };
  const onErr = (e: any) => toast(e.message, 'error');
  const mHide = useMutation({ mutationFn: (qid: string) => api(`campaigns/${cid}/catalog/${encodeURIComponent(qid)}`, { method: 'DELETE' }), onSuccess: onDone, onError: onErr });
  const mRestore = useMutation({ mutationFn: (qid: string) => api(`campaigns/${cid}/catalog/${encodeURIComponent(qid)}`, { method: 'PATCH', body: { restore: true } }), onSuccess: onDone, onError: onErr });

  // ---- операции, общие для обоих режимов ----
  const ch = p.changes || emptyChanges();
  const setCh = (next: LocalChanges) => p.onChanges?.(next);

  const hide = (it: Item) => {
    if (remote) return mHide.mutate(it.qid);
    if (it.qid.startsWith('new:')) return setCh({ ...ch, custom: ch.custom.filter((c) => `new:${c._id}` !== it.qid) });
    setCh({ ...ch, overrides: { ...ch.overrides, [it.qid]: { ...(ch.overrides[it.qid] || {}), hidden: true } } });
  };
  const restore = (it: Item) => {
    if (remote) return mRestore.mutate(it.qid);
    const next = { ...ch.overrides };
    delete next[it.qid];
    setCh({ ...ch, overrides: next });
  };
  /** Возвращает текст ошибки или null. */
  const save = async (category: CatKey, it: Item | null, q: any): Promise<string | null> => {
    const err = validate(category, q, t);
    if (err) return err;
    const body = cleanBody(category, q);
    if (remote) {
      try {
        const d = it
          ? await api(`campaigns/${cid}/catalog/${encodeURIComponent(it.qid)}`, { method: 'PATCH', body })
          : await api(`campaigns/${cid}/catalog`, { method: 'POST', body: { ...body, category } });
        onDone(d);
        toast(t('common.saved'));
        return null;
      } catch (e: any) {
        return e.message;
      }
    }
    if (!it) {
      setCh({ ...ch, custom: [...ch.custom, { ...body, category, _id: Math.random().toString(36).slice(2) }] });
    } else if (it.qid.startsWith('new:')) {
      setCh({ ...ch, custom: ch.custom.map((c) => (`new:${c._id}` === it.qid ? { ...c, ...body } : c)) });
    } else {
      const ov: any = { ...(ch.overrides[it.qid] || {}) };
      EDIT_KEYS.forEach((k) => k in body && (ov[k] = body[k]));
      setCh({ ...ch, overrides: { ...ch.overrides, [it.qid]: ov } });
    }
    return null;
  };

  if (!data) return <div className="card flat muted small">{t('common.loading')}</div>;

  return (
    <div className="card flat">
      <h3>{t('wiz.blocks')}</h3>
      {remote && p.campaign.status !== 'draft' && (
        <div className="mt-s">
          <Alert kind="warn">{t('cat.publishedNote')}</Alert>
        </div>
      )}
      {!remote && <p className="small muted" style={{ margin: '4px 0 0' }}>{t('cat.wizardNote')}</p>}
      <div className="cats">
        {CATS.map((cat) => (
          <Category
            key={cat}
            cat={cat}
            items={items.filter((i) => i.category === cat)}
            flagKey={FLAG[cat]}
            enabled={FLAG[cat] ? !!p.flags[FLAG[cat]!] : true}
            onFlag={(v) => p.onFlag(FLAG[cat]!, v)}
            perAttempt={(perAttempt as any)[cat]}
            warnings={serverWarnings.filter((w) => w.category === cat)}
            roles={remote ? p.campaign.roles : []}
            onHide={hide}
            onRestore={restore}
            onSave={(it, q) => save(cat, it, q)}
          />
        ))}
      </div>
    </div>
  );
}

function Category({
  cat,
  items,
  flagKey,
  enabled,
  onFlag,
  perAttempt,
  warnings,
  roles,
  onHide,
  onRestore,
  onSave,
}: {
  cat: CatKey;
  items: Item[];
  flagKey?: string;
  enabled: boolean;
  onFlag: (v: boolean) => void;
  perAttempt?: number;
  warnings: any[];
  roles: any[];
  onHide: (it: Item) => void;
  onRestore: (it: Item) => void;
  onSave: (it: Item | null, q: any) => Promise<string | null>;
}) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const [edit, setEdit] = useState<{ it: Item | null } | null>(null);
  const [ask, setAsk] = useState<Item | null>(null);
  const visible = items.filter((i) => !i.hidden);
  const traitName = (k: string) => TRAIT_LABELS[k]?.[lang === 'en' ? 1 : 0] || k;

  return (
    <div className={`cat ${enabled ? '' : 'off'}`}>
      <div className="cat__head">
        <div className="cat__toggle">
          {flagKey ? <Switch checked={enabled} onChange={onFlag} label="" /> : <span className="cat__always" title={t('cat.always')}><Check size={14} /></span>}
        </div>
        <div className="cat__info" onClick={() => setOpen(!open)}>
          <div className="row" style={{ gap: 8 }}>
            <b>{t(`cat.${cat}`)}</b>
            <span className="badge">{t('cat.count', { n: visible.length })}</span>
            {!flagKey && <span className="tiny muted">{t('cat.always')}</span>}
          </div>
          <div className="small muted">{enabled ? t(`cat.${cat}.d`) : t('cat.off')}</div>
        </div>
        <button type="button" className="btn ghost sm cat__more" onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
          {open ? t('cat.hide') : t('cat.show')}
        </button>
      </div>

      {cat === 'work' && visible.length === 0 && (
        <div className="cat__warn">
          <Alert kind="warn">{t('cat.warn.workEmpty')}</Alert>
        </div>
      )}
      {warnings.map((w, i) => (
        <div className="cat__warn" key={i}>
          <Alert kind="warn">
            {w.code === 'profile_traits' ? w.traits.map((k: string) => t('cat.warn.profile', { t: traitName(k) })).join(' ') : t('cat.warn.few', { n: w.min })}
          </Alert>
        </div>
      ))}

      {open && (
        <div className="cat__body">
          {perAttempt && (cat === 'cognitive' || cat === 'sjt') && <p className="tiny muted" style={{ margin: '0 0 8px' }}>{t('cat.sample', { k: perAttempt })}</p>}
          {items.length === 0 && <p className="small muted">{t('cat.empty')}</p>}
          <ol className="qlist">
            {items.map((it) => (
              <li key={it.qid} className={`q ${it.hidden ? 'q--hidden' : ''}`}>
                <div className="q__main">
                  <div className="q__text">{it.text}</div>
                  <div className="row" style={{ gap: 6, marginTop: 4 }}>
                    {it.source === 'custom' && <span className="badge blue">{t('cat.own')}</span>}
                    {it.edited && <span className="badge amber">{t('cat.edited')}</span>}
                    {it.hidden && <span className="badge">{t('cat.hidden')}</span>}
                    {it.type === 'likert' && it.trait && <span className="tiny muted">{traitName(it.trait)}{it.reverse ? ' · ↺' : ''}</span>}
                    {it.role && <span className="tiny muted">{roles.find((r) => r.id === it.role)?.title}</span>}
                  </div>
                  {!it.hidden && it.type === 'choice' && (
                    <ul className="q__opts">
                      {it.options.map((o, i) => (
                        <li key={i}>
                          <span>{o.text}</span>
                          {cat === 'cognitive' ? (
                            o.score > 0 && <span className="q__pt ok">✓ {t('cat.correct')}</span>
                          ) : (
                            <span className={`q__pt s${o.score}`}>
                              {o.score} {t('cat.points')}
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                  {!it.hidden && it.type === 'open' && it.rubric && (
                    <p className="tiny muted" style={{ margin: '4px 0 0' }}>
                      {t('q.rubric')}: {it.rubric}
                    </p>
                  )}
                </div>
                <div className="q__actions">
                  {it.hidden ? (
                    <button type="button" className="btn ghost sm" onClick={() => onRestore(it)}>
                      <RotateCcw size={14} />
                      {t('cat.restore')}
                    </button>
                  ) : (
                    <>
                      <button type="button" className="icon-btn" title={t('common.edit')} aria-label={t('common.edit')} onClick={() => setEdit({ it })}>
                        <Pencil size={15} />
                      </button>
                      {it.edited && (
                        <button type="button" className="icon-btn" title={t('cat.restoreOrig')} aria-label={t('cat.restoreOrig')} onClick={() => onRestore(it)}>
                          <RotateCcw size={15} />
                        </button>
                      )}
                      <button type="button" className="icon-btn" title={t('cat.remove')} aria-label={t('cat.remove')} onClick={() => setAsk(it)}>
                        <Trash2 size={15} />
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ol>
          <button type="button" className="btn secondary sm" onClick={() => setEdit({ it: null })}>
            <Plus size={15} />
            {t('cat.add')}
          </button>
        </div>
      )}

      {edit && <ItemModal cat={cat} item={edit.it} roles={roles} onClose={() => setEdit(null)} onSave={(q) => onSave(edit.it, q)} />}
      <Confirm
        open={!!ask}
        danger
        text={ask?.source === 'custom' ? t('cat.deleteConfirm') : t('cat.removeConfirm')}
        onClose={() => setAsk(null)}
        onConfirm={() => {
          if (ask) onHide(ask);
          setAsk(null);
        }}
      />
    </div>
  );
}

function blank(cat: CatKey): any {
  if (cat === 'profile') return { type: 'likert', text: '', trait: 'organization', reverse: false, options: [] };
  if (cat === 'open') return { type: 'open', text: '', rubric: '', options: [] };
  if (cat === 'cognitive') return { type: 'choice', text: '', options: [{ text: '', score: 3 }, { text: '', score: 0 }, { text: '', score: 0 }] };
  return { type: 'choice', text: '', rubric: '', role: null, options: [{ text: '', score: 3 }, { text: '', score: 1 }, { text: '', score: 0 }] };
}

function ItemModal({ cat, item, roles, onClose, onSave }: { cat: CatKey; item: Item | null; roles: any[]; onClose: () => void; onSave: (q: any) => Promise<string | null> }) {
  const { t, lang } = useI18n();
  const [q, setQ] = useState<any>(() => (item ? { ...item, options: item.options.map((o) => ({ ...o })) } : blank(cat)));
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const setOpt = (i: number, patch: any) => setQ({ ...q, options: q.options.map((o: any, k: number) => (k === i ? { ...o, ...patch } : o)) });
  const submit = async () => {
    setBusy(true);
    const e = await onSave(q);
    setBusy(false);
    if (e) setErr(e);
    else onClose();
  };
  const canChangeType = cat === 'work' && !item;

  return (
    <Modal
      open
      onClose={onClose}
      width={660}
      title={item ? t('cat.editTitle') : t('cat.addTitle', { c: t(`cat.${cat}`) })}
      footer={
        <>
          <button className="btn secondary" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button className="btn" disabled={busy} onClick={submit}>
            {t('common.save')}
          </button>
        </>
      }
    >
      {err && <Alert kind="danger">{err}</Alert>}
      {canChangeType && (
        <Seg
          value={q.type}
          onChange={(v) => setQ({ ...q, type: v, options: v === 'choice' ? blank('work').options : [] })}
          options={[
            { value: 'choice', label: t('q.kind.choice') },
            { value: 'open', label: t('q.kind.open') },
          ]}
        />
      )}
      {cat === 'work' && roles.length > 1 && (
        <Field label={t('q.role')}>
          <select className="select" value={q.role ?? ''} onChange={(e) => setQ({ ...q, role: e.target.value ? Number(e.target.value) : null })}>
            <option value="">{t('q.allRoles')}</option>
            {roles.map((r: any) => (
              <option key={r.id} value={r.id}>
                {r.title}
              </option>
            ))}
          </select>
        </Field>
      )}
      <Field label={q.type === 'likert' ? t('cat.profile') : t('q.text')}>
        <textarea className="textarea" autoFocus value={q.text} onChange={(e) => setQ({ ...q, text: e.target.value })} />
      </Field>

      {q.type === 'choice' && (
        <Field label={t('q.options')} hint={cat === 'cognitive' ? undefined : t('cat.scoreHint')}>
          <div className="stack" style={{ gap: 8 }}>
            {q.options.map((o: any, i: number) => (
              <div className="row" key={i} style={{ flexWrap: 'nowrap' }}>
                <input className="input" placeholder={`${t('q.option')} ${i + 1}`} value={o.text} onChange={(e) => setOpt(i, { text: e.target.value })} />
                {cat === 'cognitive' ? (
                  <label className="q__correct" title={t('cat.markCorrect')}>
                    <input type="radio" name="correct" checked={o.score > 0} onChange={() => setQ({ ...q, options: q.options.map((x: any, k: number) => ({ ...x, score: k === i ? 3 : 0 })) })} />
                    <span>{t('cat.correct')}</span>
                  </label>
                ) : (
                  <select className="select" style={{ width: 96 }} value={o.score} onChange={(e) => setOpt(i, { score: Number(e.target.value) })} aria-label="points">
                    {[3, 2, 1, 0].map((s) => (
                      <option key={s} value={s}>
                        {s} {t('cat.points')}
                      </option>
                    ))}
                  </select>
                )}
                <button type="button" className="icon-btn" disabled={q.options.length <= 2} onClick={() => setQ({ ...q, options: q.options.filter((_: any, k: number) => k !== i) })} aria-label={t('common.delete')}>
                  <Trash2 size={15} />
                </button>
              </div>
            ))}
            {q.options.length < 6 && (
              <button type="button" className="btn ghost sm" style={{ justifySelf: 'start' }} onClick={() => setQ({ ...q, options: [...q.options, { text: '', score: 0 }] })}>
                <Plus size={14} />
                {t('q.addOption')}
              </button>
            )}
          </div>
        </Field>
      )}

      {q.type === 'likert' && (
        <>
          <p className="small muted" style={{ margin: 0 }}>{t('cat.likertNote')}</p>
          <Field label={t('cat.trait')}>
            <select className="select" value={q.trait || ''} onChange={(e) => setQ({ ...q, trait: e.target.value })}>
              {TRAITS.map((k) => (
                <option key={k} value={k}>
                  {TRAIT_LABELS[k][lang === 'en' ? 1 : 0]}
                </option>
              ))}
            </select>
          </Field>
          <Switch checked={!!q.reverse} onChange={(v) => setQ({ ...q, reverse: v })} label={<span className="small">{t('cat.reverse')}</span>} />
        </>
      )}

      {q.type === 'open' && (
        <Field label={t('q.rubric')}>
          <textarea className="textarea" placeholder={t('q.rubricPh')} value={q.rubric || ''} onChange={(e) => setQ({ ...q, rubric: e.target.value })} />
        </Field>
      )}
    </Modal>
  );
}
