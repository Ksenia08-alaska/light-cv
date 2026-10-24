import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { Bar, useToast } from '../../components/ui';

const PACKS = [20, 50, 100];

/** Пакеты анкет с кнопкой «Запросить» (оплату подключим позже — пока заявка уходит команде Light CV). */
export function Packages() {
  const { t } = useI18n();
  const toast = useToast();
  const [sent, setSent] = useState<number | null>(null);
  const req = useMutation({
    mutationFn: (n: number) => api('org/package-request', { method: 'POST', body: { size: `${n} анкет` } }),
    onSuccess: (_d, n) => {
      setSent(n);
      toast(t('cr.requested'));
    },
    onError: (e: any) => toast(e.message, 'error'),
  });
  return (
    <div className="packs">
      {PACKS.map((n) => (
        <div key={n} className={`pack ${n === 50 ? 'pack--hot' : ''}`}>
          <b className="pack__n">{n}</b>
          <span className="pack__u">{t('cr.pack', { n }).replace(String(n), '').trim()}</span>
          <span className="tiny muted">{t(`cr.packFor${n}`)}</span>
          <span className="pack__price">{t('cr.price')}</span>
          <button className={`btn sm ${n === 50 ? '' : 'secondary'}`} disabled={req.isPending || sent === n} onClick={() => req.mutate(n)}>
            {sent === n ? '✓' : t('cr.request')}
          </button>
        </div>
      ))}
    </div>
  );
}

export function CreditsMeter() {
  const { t } = useI18n();
  const { me } = useAuth();
  const c = me!.organization!.credits;
  return (
    <div>
      <div className="row between small">
        <span className="strong">{t('cr.used')}</span>
        <span>
          {c.used} / {c.total} · {t('cr.left')}: <b>{c.left}</b>
        </span>
      </div>
      <Bar value={Math.min(100, (c.used / Math.max(1, c.total)) * 100)} yellow={c.left === 0} />
      <p className="tiny muted" style={{ margin: '6px 0 0' }}>
        {t('cr.how')}
      </p>
    </div>
  );
}

/** Экран «анкеты закончились» — показывается на главной кабинета. */
export function CreditsOut() {
  const { t } = useI18n();
  const { me } = useAuth();
  const org = me!.organization!;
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
        <h2>{org.credits.free ? t('cr.outTitleFree') : t('cr.outTitle')}</h2>
        <p>{t('cr.outText')}</p>
        <p className="strong">{t('cr.outNext')}</p>
      </div>
      <Packages />
    </div>
  );
}
