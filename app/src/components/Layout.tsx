import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ClipboardList, HeartPulse, Inbox, LayoutDashboard, LogOut, Menu, Settings, Shield, Users, UsersRound, Wallet, Zap } from 'lucide-react';
import { useAuth } from '../lib/auth';
import { useI18n } from '../lib/i18n';
import { api, API_URL } from '../lib/api';
import { Logo } from './ui';
import { MethodLink } from './Method';
import { Welcome } from './Welcome';

export default function Layout() {
  const { me, logout, can } = useAuth();
  const { t, lang, setLang } = useI18n();
  const [open, setOpen] = useState(false);
  const [resent, setResent] = useState(false);
  const loc = useLocation();
  const org = me!.organization;
  const reqs = useQuery({ queryKey: ['requests'], queryFn: () => api<any[]>('org/data-requests'), enabled: can('data_requests'), staleTime: 60000 });
  const openReqs = (reqs.data || []).filter((r) => r.status === 'open').length;

  const links = [
    { to: '/app', icon: LayoutDashboard, label: t('nav.dashboard'), end: true },
    { to: '/app/campaigns', icon: ClipboardList, label: t('nav.campaigns') },
    { to: '/app/pool', icon: UsersRound, label: t('nav.pool') },
    { to: '/app/team', icon: Users, label: t('nav.team') },
    // «Пульс команды» видят, когда он включён; владельцу и администратору — всегда, чтобы его можно было включить
    ...(org?.pulse_access && (org?.health_enabled && can('health_view') || can('manage_org')) ? [{ to: '/app/health', icon: HeartPulse, label: t('nav.health') }] : []),
    ...(can('data_requests') ? [{ to: '/app/requests', icon: Inbox, label: t('nav.requests'), count: openReqs }] : []),
    ...(can('manage_org') ? [{ to: '/app/billing', icon: Wallet, label: t('nav.billing') }] : []),
    { to: '/app/settings', icon: Settings, label: t('nav.settings') },
  ];

  const changeLang = (l: 'ru' | 'en') => {
    setLang(l);
    api('auth/me', { method: 'PATCH', body: { language: l } }).catch(() => {});
  };

  const banner = (() => {
    if (!org) return null;
    if (me!.user.verification_required && !['trial_expired', 'paid_expired', 'suspended'].includes(org.access_state))
      return (
        <div className="banner">
          {t('verify.banner', { email: me!.user.email })}
          <span className="spacer" />
          {resent ? (
            <b className="small">{t('verify.sent')}</b>
          ) : (
            <button
              className="btn sm"
              style={{ background: 'var(--navy-800)', color: '#fff' }}
              onClick={() =>
                api('auth/resend-verification', { method: 'POST' })
                  .then(() => setResent(true))
                  .catch(() => setResent(true))
              }
            >
              {t('verify.resend')}
            </button>
          )}
        </div>
      );
    const bal = org.billing.balance;
    if (org.access_state === 'no_credits')
      return (
        <div className="banner danger">
          {t('bl.bannerOut', { q: bal.queued })}
          <span className="spacer" />
          <NavLink className="btn sm danger" to="/app/billing">
            {t('bl.open')}
          </NavLink>
        </div>
      );
    if (org.billing.is_free || (org.access_state === 'active' && bal.available <= Math.max(5, bal.granted * 0.05)))
      return (
        <div className="banner">
          {org.billing.is_free ? t('bl.bannerFree', { n: bal.available }) : t('bl.banner', { n: bal.available })}
          <span className="spacer" />
          <NavLink className="btn sm yellow" style={{ background: 'var(--navy-800)', color: '#fff' }} to="/app/billing">
            {t('bl.open')}
          </NavLink>
        </div>
      );
    if (['trial_expired', 'paid_expired', 'suspended'].includes(org.access_state))
      return (
        <div className="banner danger">
          {t(`plan.${org.access_state}`)}
          <span className="spacer" />
          <NavLink className="btn sm danger" to="/app/settings?tab=plan">
            {t('plan.contact')}
          </NavLink>
        </div>
      );
    return null;
  })();

  const initials = (me!.user.full_name || me!.user.email)
    .split(/\s+/)
    .map((s) => s[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();

  return (
    <div className="shell">
      <div className="topbar-mobile">
        <button className="icon-btn" onClick={() => setOpen(true)} aria-label={t("nav.menu")}>
          <Menu size={22} />
        </button>
        <Logo size={22} />
        <span className="spacer" />
        <CreditsWidget compact />
      </div>
      {open && <div className="scrim" onClick={() => setOpen(false)} />}
      <aside className={`sidebar ${open ? 'open' : ''}`} onClick={(e) => (e.target as HTMLElement).closest('a') && setOpen(false)}>
        <div className="sidebar__logo">
          <Logo size={26} />
        </div>
        {org && (
          <div className="sidebar__org">
            <b>{org.name}</b>
            <span>
              {org.billing.is_free ? t('bl.free') : org.plan.name} · {t(`role.${me!.role}`)}
            </span>
            <CreditsWidget />
          </div>
        )}
        {links.map((l) => (
          <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => `nav-link ${isActive || (l.to !== '/app' && loc.pathname.startsWith(l.to)) ? 'active' : ''}`}>
            <l.icon size={18} />
            {l.label}
            {'count' in l && l.count ? <span className="count">{l.count}</span> : null}
          </NavLink>
        ))}
        <div className="sidebar__bottom">
          {me!.user.is_platform_admin && (
            <a className="nav-link" href={`${API_URL}/admin/`} target="_blank" rel="noreferrer">
              <Shield size={18} />
              {t('nav.platform')}
            </a>
          )}
          <div className="sidebar__user">
            <span className="avatar">{initials}</span>
            <span style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', flex: 1 }}>{me!.user.full_name || me!.user.email}</span>
          </div>
          <div className="row" style={{ padding: '0 8px' }}>
            <div className="lang-switch">
              <button className={lang === 'ru' ? 'on' : ''} onClick={() => changeLang('ru')}>
                RU
              </button>
              <button className={lang === 'en' ? 'on' : ''} onClick={() => changeLang('en')}>
                EN
              </button>
            </div>
            <span className="spacer" />
            <button className="nav-link" style={{ border: 0, background: 'none', cursor: 'pointer', padding: '8px 10px' }} onClick={logout}>
              <LogOut size={16} />
              {t('nav.logout')}
            </button>
          </div>
        </div>
      </aside>
      <main className="main">
        {banner}
        <Outlet />
        <MethodLink />
      </main>
      <Welcome />
    </div>
  );
}

/** Плашка с кредитами: видна всегда — сколько анализов доступно и сколько можно распределить по вакансиям. */
function CreditsWidget({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n();
  const { me, can } = useAuth();
  const b = me?.organization?.billing?.balance;
  if (!b) return null;
  const pct = b.granted ? Math.min(100, ((b.used + b.reserved) / b.granted) * 100) : 100;
  const tone = b.available === 0 ? 'out' : b.available <= Math.max(5, b.granted * 0.1) ? 'low' : 'ok';
  const body = compact ? (
    <span className={`cw-chip ${tone}`} title={t('cw.available')}>
      <Zap size={13} />
      {b.available.toLocaleString('ru-RU')}
    </span>
  ) : (
    <span className={`cw ${tone}`}>
      <span className="cw__row">
        <span className="cw__label">
          <Zap size={13} />
          {t('cw.available')}
        </span>
        <b>{b.available.toLocaleString('ru-RU')}</b>
      </span>
      <span className="cw__bar">
        <i style={{ width: `${100 - pct}%` }} />
      </span>
      <span className="cw__sub">
        {t('cw.free', { n: b.free.toLocaleString('ru-RU') })}
        {b.queued > 0 && ` · ${t('cw.queued', { n: b.queued })}`}
      </span>
    </span>
  );
  return can('manage_org') ? (
    <NavLink to="/app/billing" className="cw-link">
      {body}
    </NavLink>
  ) : (
    body
  );
}

