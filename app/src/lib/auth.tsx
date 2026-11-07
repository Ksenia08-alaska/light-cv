import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, tokens } from './api';
import { useI18n } from './i18n';

export type Org = {
  id: number;
  name: string;
  status: string;
  access_state: 'trial' | 'active' | 'suspended' | 'trial_expired' | 'paid_expired' | 'no_credits';
  billing: {
    balance: { granted: number; used: number; reserved: number; available: number; allocated: number; free: number; expiring: number; queued: number; period_start: string; period_end: string | null };
    plan: { code: string; name: string; credits_per_month: number; vacancies: number; users: number; price_month: number; price_year: number; is_trial: boolean };
    subscription: { cycle: 'month' | 'year'; started_at: string; paid_until: string; status: string } | null;
    renews_soon: boolean;
    is_free: boolean;
  };
  pulse_access: boolean;
  can_operate: boolean;
  trial_ends_at: string | null;
  paid_until: string | null;
  country: string;
  website: string;
  data_retention_days: number;
  ai_enabled: boolean;
  notify_new_applications: boolean;
  reply_to_email: string;
  health_enabled?: boolean;
  plan: { code: string; name: string; is_trial: boolean; max_active_campaigns: number; max_candidates_per_month: number; max_users: number; ai_enabled: boolean };
  usage: { active_campaigns: number; candidates_this_month: number; users: number };
};

export type Me = {
  user: { id: number; email: string; full_name: string; language: 'ru' | 'en' | 'id'; is_platform_admin: boolean; email_verified: boolean; verification_required: boolean };
  role: string | null;
  caps: string[];
  organization: Org | null;
};

type Ctx = {
  me: Me | null;
  loading: boolean;
  can: (cap: string) => boolean;
  applyAuth: (data: any) => void;
  refresh: () => Promise<void>;
  logout: () => void;
};

const AuthCtx = createContext<Ctx>(null as unknown as Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const { setLang } = useI18n();

  const refresh = useCallback(async () => {
    if (!tokens.access) {
      setMe(null);
      setLoading(false);
      return;
    }
    try {
      const data = await api<Me>('auth/me');
      setMe(data);
    } catch {
      setMe(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const onLogout = () => setMe(null);
    window.addEventListener('lcv:logout', onLogout);
    return () => window.removeEventListener('lcv:logout', onLogout);
  }, [refresh]);

  const applyAuth = useCallback(
    (data: any) => {
      if (data.access) tokens.set(data.access, data.refresh);
      const { access: _a, refresh: _r, ...rest } = data;
      setMe(rest as Me);
      if (rest.user?.language) setLang(rest.user.language);
    },
    [setLang],
  );

  const logout = useCallback(() => {
    // токены этого устройства перестают действовать на сервере; само устройство остаётся знакомым
    const refreshToken = tokens.refresh;
    if (refreshToken) api('auth/logout', { method: 'POST', body: { refresh: refreshToken }, auth: false }).catch(() => undefined);
    tokens.clear();
    setMe(null);
  }, []);

  const can = useCallback((cap: string) => !!me?.caps.includes(cap), [me]);

  return <AuthCtx.Provider value={{ me, loading, can, applyAuth, refresh, logout }}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
