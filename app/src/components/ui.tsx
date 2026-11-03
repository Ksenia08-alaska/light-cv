import { createContext, useCallback, useContext, useEffect, useState, type KeyboardEvent, type ReactNode } from 'react';
import { AlertTriangle, Info, X } from 'lucide-react';
import { useI18n } from '../lib/i18n';
import { fitTone } from '../lib/format';

export function Mark({ size = 28, dark = true }: { size?: number; dark?: boolean }) {
  const body = dark ? '#FFFFFF' : '#0B1F4D';
  const fold = dark ? '#BFD3F2' : '#2C4C92';
  const lines = dark ? '#0EA5F0' : '#38BDF8';
  return (
    <svg width={size * 1.25} height={size} viewBox="0 0 80 64" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="lcv-ray" x1="22" y1="0" x2="0" y2="0" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#F7C948" />
          <stop offset="1" stopColor="#FFE7A0" stopOpacity="0.15" />
        </linearGradient>
      </defs>
      <g fill="url(#lcv-ray)">
        <path d="M20.5 14.5 L3 2.5 L0.5 8.5 Z" />
        <path d="M20.5 19 L0 15.5 L0 22.5 Z" />
        <path d="M20.5 23.5 L1.5 29.5 L4.5 35.5 Z" />
      </g>
      <path d="M29 6 H54 L66 18 V51 A7 7 0 0 1 59 58 H29 A7 7 0 0 1 22 51 V13 A7 7 0 0 1 29 6 Z" fill={body} />
      <path d="M54 6 V14 A4 4 0 0 0 58 18 H66 Z" fill={fold} />
      <g fill={lines}>
        <rect x="29" y="22" width="18" height="4.6" rx="2.3" />
        <rect x="29" y="30.5" width="25" height="4.6" rx="2.3" />
        <rect x="29" y="39" width="13" height="4.6" rx="2.3" />
      </g>
      <polyline points="40,46 47,53 68,30" stroke="var(--mark-gap, #fff)" strokeWidth="12" strokeLinecap="round" strokeLinejoin="round" />
      <polyline points="40,46 47,53 68,30" stroke="#0EA5F0" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo({ dark = true, size = 26 }: { dark?: boolean; size?: number }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
      <Mark size={size} dark={dark} />
      <span style={{ fontFamily: 'var(--font-display)', fontWeight: 800, fontSize: size * 0.68, letterSpacing: '0.01em', color: dark ? '#fff' : 'var(--navy-800)' }}>
        LIGHT <span style={{ color: 'var(--blue-500)' }}>CV</span>
      </span>
    </span>
  );
}

export function Spinner() {
  return <div className="spinner" role="status" aria-label="loading" />;
}

export function Loading() {
  return (
    <div className="center">
      <Spinner />
    </div>
  );
}

export function Empty({ icon, children, action }: { icon?: ReactNode; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      {icon}
      <div style={{ maxWidth: 440 }}>{children}</div>
      {action}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useI18n();
  const msg = error instanceof Error ? error.message : t('common.error');
  return (
    <div className="alert danger">
      <AlertTriangle size={18} />
      <div style={{ flex: 1 }}>{msg}</div>
      {onRetry && (
        <button className="btn sm secondary" onClick={onRetry}>
          {t('common.retry')}
        </button>
      )}
    </div>
  );
}

export function Alert({ kind = 'info', children }: { kind?: 'info' | 'warn' | 'danger' | 'ok' | 'yellow'; children: ReactNode }) {
  return (
    <div className={`alert ${kind === 'info' ? '' : kind}`}>
      {kind === 'warn' || kind === 'danger' ? <AlertTriangle size={18} /> : <Info size={18} />}
      <div>{children}</div>
    </div>
  );
}

export function Field({ label, hint, error, children, className = '' }: { label?: ReactNode; hint?: ReactNode; error?: string; children: ReactNode; className?: string }) {
  return (
    <div className={`field ${className}`}>
      {label && <label>{label}</label>}
      {children}
      {error ? <div className="err">{error}</div> : hint ? <div className="hint">{hint}</div> : null}
    </div>
  );
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: ReactNode }) {
  return (
    <label className="switch">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span className="track" />
      <span>{label}</span>
    </label>
  );
}

export function Modal({ open, onClose, title, children, footer, width }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode; width?: number }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: globalThis.KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" style={width ? { width: `min(${width}px, 100%)` } : undefined}>
        <div className="row between" style={{ alignItems: 'flex-start' }}>
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="close">
            <X size={18} />
          </button>
        </div>
        <div className="stack" style={{ gap: 14, marginTop: 8 }}>
          {children}
        </div>
        {footer && <div className="modal__foot">{footer}</div>}
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { key: T; label: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button
          key={t.key}
          role="tab"
          aria-selected={value === t.key}
          className={value === t.key ? 'on' : ''}
          onClick={(e) => {
            // на телефоне вкладки листаются вбок — выбранную подтягиваем в видимую область
            e.currentTarget.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
            onChange(t.key);
          }}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Seg<T extends string>({ options, value, onChange }: { options: { value: T; label: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="seg">
      {options.map((o) => (
        <button type="button" key={o.value} className={value === o.value ? 'on' : ''} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function ChipsInput({ value, onChange, placeholder }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string }) {
  const [text, setText] = useState('');
  const add = (raw: string) => {
    const parts = raw
      .split(/[,;\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
    const next = [...value];
    for (const p of parts) if (!next.some((x) => x.toLowerCase() === p.toLowerCase())) next.push(p);
    onChange(next);
    setText('');
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      if (text.trim()) add(text);
    } else if (e.key === 'Backspace' && !text && value.length) {
      onChange(value.slice(0, -1));
    }
  };
  return (
    <div className="chips">
      {value.map((v) => (
        <span className="chip" key={v}>
          {v}
          <button type="button" aria-label="remove" onClick={() => onChange(value.filter((x) => x !== v))}>
            <X size={13} />
          </button>
        </span>
      ))}
      <input value={text} placeholder={value.length ? '' : placeholder} onChange={(e) => setText(e.target.value)} onKeyDown={onKey} onBlur={() => text.trim() && add(text)} />
    </div>
  );
}

export function Fit({ value, low, high, insufficient, size }: { value?: number | null; low?: number | null; high?: number | null; insufficient?: boolean; size?: 'lg' }) {
  const { t } = useI18n();
  if (insufficient || value === null || value === undefined) {
    return (
      <span className="fit muted">
        <b>{t('common.notEnoughData')}</b>
      </span>
    );
  }
  const tone = fitTone(value);
  const hasRange = size === 'lg' && low !== undefined && low !== null && high !== undefined && high !== null;
  return (
    <span className={`fit ${tone} ${size === 'lg' ? 'lg' : ''}`} title={low != null && high != null ? t('fit.range', { a: Math.round(low), b: Math.round(high) }) : undefined}>
      <b style={size === 'lg' ? { fontSize: 34 } : undefined}>{Math.round(value)}</b>
      <small>
        {t('fit.of')} · <span className="fit__label">{t(`fit.${tone}`)}</span>
        {hasRange && (
          <>
            <br />
            {t('fit.range', { a: Math.round(low!), b: Math.round(high!) })}
          </>
        )}
      </small>
    </span>
  );
}

export function Bar({ value, low, high, yellow }: { value?: number | null; low?: number | null; high?: number | null; yellow?: boolean }) {
  return (
    <div className={`bar ${yellow ? 'yellow' : ''}`}>
      {low != null && high != null && <span className="range" style={{ left: `${low}%`, width: `${Math.max(0, high - low)}%` }} />}
      {value != null && <i style={{ width: `${Math.max(2, value)}%` }} />}
    </div>
  );
}

export function IntegrityBadge({ level }: { level?: string | null }) {
  const { t } = useI18n();
  if (!level) return <span className="muted">—</span>;
  const cls = level === 'low' ? 'green' : level === 'review' ? 'amber' : 'red';
  return (
    <span className={`badge ${cls}`}>
      <span className="dot" />
      {t(`int.${level}`)}
    </span>
  );
}

export function PipelineBadge({ value }: { value: string }) {
  const { t } = useI18n();
  const cls: Record<string, string> = { shortlist: 'blue', interview: 'blue', offer: 'yellow', hired: 'green', rejected: 'red', withdrawn: '' };
  return <span className={`badge ${cls[value] ?? ''}`}>{t(`pipe.${value}`)}</span>;
}

export function Radar({ data, size = 240 }: { data: { label: string; value: number | null }[]; size?: number }) {
  const n = data.length;
  const c = size / 2;
  const r = size / 2 - 28;
  const pad = 78;
  const pt = (i: number, v: number) => {
    const a = (Math.PI * 2 * i) / n - Math.PI / 2;
    return [c + Math.cos(a) * r * v, c + Math.sin(a) * r * v];
  };
  const poly = data.map((d, i) => pt(i, (d.value ?? 0) / 100).join(',')).join(' ');
  return (
    <svg className="radar" viewBox={`${-pad} -14 ${size + pad * 2} ${size + 28}`} width="100%" style={{ maxWidth: size + pad * 2 }}>
      {[0.25, 0.5, 0.75, 1].map((k) => (
        <polygon key={k} points={data.map((_, i) => pt(i, k).join(',')).join(' ')} fill="none" stroke="#dfe5f0" />
      ))}
      {data.map((_, i) => {
        const [x, y] = pt(i, 1);
        return <line key={i} x1={c} y1={c} x2={x} y2={y} stroke="#dfe5f0" />;
      })}
      <polygon points={poly} fill="rgba(14,165,240,0.18)" stroke="#0EA5F0" strokeWidth="2" />
      {data.map((d, i) => {
        const [x, y] = pt(i, (d.value ?? 0) / 100);
        return <circle key={i} cx={x} cy={y} r="3.5" fill="#0B1F4D" />;
      })}
      {data.map((d, i) => {
        const [x, y] = pt(i, 1.14);
        const words = d.label.split(' ');
        const mid = Math.ceil(words.length / 2);
        const lines = words.length > 2 ? [words.slice(0, mid).join(' '), words.slice(mid).join(' ')] : [d.label];
        return (
          <text key={i} x={x} y={y - (lines.length - 1) * 6} textAnchor={Math.abs(x - c) < 10 ? 'middle' : x > c ? 'start' : 'end'} dominantBaseline="middle">
            {lines.map((l, k) => (
              <tspan key={k} x={x} dy={k ? 12 : 0}>
                {l}
              </tspan>
            ))}
          </text>
        );
      })}
    </svg>
  );
}

// ---------- toasts ----------
type Toast = { id: number; text: string; kind?: 'error' };
const ToastCtx = createContext<(text: string, kind?: 'error') => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((text: string, kind?: 'error') => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, text, kind }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 3800);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toast-wrap" aria-live="polite">
        {items.map((i) => (
          <div key={i.id} className={`toast ${i.kind ?? ''}`}>
            {i.text}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);

export function Confirm({ open, text, onConfirm, onClose, danger }: { open: boolean; text: ReactNode; onConfirm: () => void; onClose: () => void; danger?: boolean }) {
  const { t } = useI18n();
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={t('common.confirm')}
      footer={
        <>
          <button className="btn secondary" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button
            className={`btn ${danger ? 'danger' : ''}`}
            onClick={() => {
              onConfirm();
              onClose();
            }}
          >
            {t('common.confirm')}
          </button>
        </>
      }
    >
      <p style={{ margin: 0 }}>{text}</p>
    </Modal>
  );
}
