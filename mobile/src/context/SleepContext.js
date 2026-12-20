import { createContext, useContext, useEffect, useState } from 'react';
import {
  api,
  getFederationStatus,
  grantFederationConsent as grantConsentRequest,
  requestEmailVerification as requestVerificationRequest,
  revokeFederationConsent as revokeConsentRequest,
  sessionFromApi,
  setLocalPassword,
  unlinkFederation as unlinkFederationRequest,
  verifyEmailToken,
} from '../services/api';
import {
  clearAllPartnerSessions,
  clearPartnerSession,
  ensurePartnerSession,
  partnerSessionSnapshot,
  syncPartnerSessions,
} from '../services/federation';

const SleepContext = createContext(null);

function accountFromApi(user, goal, reminder, sessions, federation) {
  return {
    id: user.id,
    name: user.name,
    age: String(user.age),
    city: user.city || '',
    email: user.email,
    emailVerified: Boolean(federation.emailVerified),
    hasPassword: Boolean(federation.hasPassword),
    federationConsents: federation.consents || [],
    federationLinks: federation.links || [],
    settings: {
      targetHours: String(goal.targetHours),
      bedtime: goal.bedtime,
      reminder: reminder.enabled,
      customReminder: reminder.isCustom,
      reminderTime: reminder.time,
    },
    sessions: sessions.map(sessionFromApi),
  };
}

function federationFields(status) {
  return {
    emailVerified: Boolean(status.emailVerified),
    hasPassword: Boolean(status.hasPassword),
    federationConsents: status.consents || [],
    federationLinks: status.links || [],
  };
}

export function SleepProvider({ children }) {
  const [account, setAccount] = useState(null);
  const [token, setToken] = useState(null);
  const [partnerSessions, setPartnerSessions] = useState({});

  async function loadAccount(accessToken) {
    const [user, goal, reminder, firstPage, federation] = await Promise.all([
      api('/api/me', { token: accessToken }),
      api('/api/goal', { token: accessToken }),
      api('/api/reminders', { token: accessToken }),
      api('/api/sleep-sessions?limit=100', { token: accessToken }),
      api('/api/auth/federation/status', { token: accessToken }).catch(() => ({
        emailVerified: false,
        hasPassword: true,
        consents: [],
        links: [],
      })),
    ]);
    const remainingPages = await Promise.all(Array.from(
      { length: Math.ceil(Math.max(0, firstPage.total - firstPage.items.length) / 100) },
      (_, index) => api(`/api/sleep-sessions?limit=100&offset=${(index + 1) * 100}`, { token: accessToken }),
    ));
    const sessions = [...firstPage.items, ...remainingPages.flatMap(page => page.items)];
    setToken(accessToken);
    setAccount(accountFromApi(user, goal, reminder, sessions, federation));
    // Federasi adalah jalur tambahan: kegagalan partner tidak boleh
    // menghalangi pengguna memakai TidurKu.
    syncPartnerSessions(accessToken, federation.consents)
      .then(snapshot => setPartnerSessions(snapshot))
      .catch(() => setPartnerSessions(partnerSessionSnapshot()));
  }

  useEffect(() => {
    if (!token || !account?.federationConsents?.length) return undefined;
    // Perbarui sesi partner secara berkala; ensurePartnerSession hanya
    // menukar token lagi saat cache mendekati/melewati kedaluwarsa.
    const timer = setInterval(() => {
      syncPartnerSessions(token, account.federationConsents)
        .then(snapshot => setPartnerSessions(snapshot))
        .catch(() => {});
    }, 60_000);
    return () => clearInterval(timer);
  }, [token, account?.federationConsents]);

  async function refreshFederationStatus() {
    const status = await getFederationStatus(token);
    setAccount(current => current ? { ...current, ...federationFields(status) } : current);
    return status;
  }

  async function requestEmailVerification() {
    return requestVerificationRequest(token);
  }

  async function verifyEmail(verificationToken) {
    const result = await verifyEmailToken(verificationToken.trim());
    await refreshFederationStatus();
    return result;
  }

  async function setPassword({ password, currentPassword }) {
    const result = await setLocalPassword(token, password, currentPassword);
    await refreshFederationStatus();
    return result;
  }

  async function grantFederationConsent(provider) {
    const status = await grantConsentRequest(token, provider);
    setAccount(current => current ? { ...current, ...federationFields(status) } : current);
    syncPartnerSessions(token, status.consents)
      .then(snapshot => setPartnerSessions(snapshot))
      .catch(() => {});
    return status;
  }

  async function revokeFederationConsent(provider) {
    const status = await revokeConsentRequest(token, provider);
    clearPartnerSession(provider);
    setAccount(current => current ? { ...current, ...federationFields(status) } : current);
    setPartnerSessions(partnerSessionSnapshot());
    return status;
  }

  async function unlinkFederation(provider) {
    const result = await unlinkFederationRequest(token, provider);
    if (provider) clearPartnerSession(provider);
    const status = await refreshFederationStatus();
    setPartnerSessions(partnerSessionSnapshot());
    return { ...result, status };
  }

  async function openPartner(provider, password) {
    const session = await ensurePartnerSession(token, provider, { password });
    setPartnerSessions(partnerSessionSnapshot());
    return session;
  }

  async function connectFederatedData(provider) {
    if (!account?.federationConsents?.includes(provider)) {
      const error = new Error(`Setujui tautan ke ${provider} terlebih dahulu.`);
      error.code = 'NOT_LINKED';
      throw error;
    }
    const session = await ensurePartnerSession(token, provider);
    if (!session.user?.id) {
      throw new Error(`ID akun ${provider} tidak diterima dari layanan partner.`);
    }
    if (provider === 'teduh') {
      await api('/api/integrations/teduh', {
        token,
        method: 'PUT',
        body: { teduh_user_id: String(session.user.id) },
      });
    } else if (provider === 'healthify') {
      await api('/api/integrations/healthify', {
        token,
        method: 'PUT',
        body: { access_token: session.accessToken },
      });
    } else {
      throw new Error('Penyedia federasi tidak dikenal.');
    }
    setPartnerSessions(partnerSessionSnapshot());
    return session;
  }

  async function login({ email, password }) {
    const result = await api('/api/auth/login', { method: 'POST', body: { email: email.trim(), password } });
    await loadAccount(result.accessToken);
  }

  async function register(values) {
    const result = await api('/api/auth/register', {
      method: 'POST',
      body: { name: values.name.trim(), email: values.email.trim(), password: values.password, age: Number(values.age) },
    });
    await loadAccount(result.accessToken);
  }

  async function saveSession(session) {
    const body = {
      startAt: new Date(session.start).toISOString(),
      endAt: new Date(session.end).toISOString(),
      quality: session.quality,
      stress: session.stress || null,
      caffeine: Number(session.caffeine) || 0,
      screenMinutes: Number(session.screenMinutes) || 0,
      notes: session.notes?.trim() || null,
    };
    const saved = await api(session.id ? `/api/sleep-sessions/${session.id}` : '/api/sleep-sessions', {
      token, method: session.id ? 'PUT' : 'POST', body,
    });
    const mapped = sessionFromApi(saved);
    setAccount(current => ({ ...current, sessions: [mapped, ...current.sessions.filter(item => item.id !== mapped.id)].sort((a, b) => b.start - a.start) }));
    return mapped;
  }

  async function deleteSession(id) {
    await api(`/api/sleep-sessions/${id}`, { token, method: 'DELETE' });
    setAccount(current => ({ ...current, sessions: current.sessions.filter(item => item.id !== id) }));
  }

  async function saveSettings(settings) {
    const [goal, reminder] = await Promise.all([
      api('/api/goal', { token, method: 'PUT', body: {
        targetHours: Number(String(settings.targetHours).replace(',', '.')),
        bedtime: settings.bedtime,
        confirmOutOfRange: true,
      } }),
      api('/api/reminders', { token, method: 'PUT', body: {
        enabled: Boolean(settings.reminder),
        time: settings.customReminder ? settings.reminderTime : null,
      } }),
    ]);
    setAccount(current => ({ ...current, settings: {
      targetHours: String(goal.targetHours), bedtime: goal.bedtime,
      reminder: reminder.enabled, customReminder: reminder.isCustom, reminderTime: reminder.time,
    } }));
  }

  async function saveProfile(profile) {
    const user = await api('/api/me', { token, method: 'PATCH', body: { name: profile.name.trim(), age: Number(profile.age) } });
    setAccount(current => ({ ...current, name: user.name, age: String(user.age), city: user.city || '' }));
  }

  function logout() {
    clearAllPartnerSessions();
    setPartnerSessions({});
    setAccount(null);
    setToken(null);
  }

  return (
    <SleepContext.Provider value={{
      account,
      token,
      partnerSessions,
      login,
      register,
      logout,
      saveSession,
      deleteSession,
      saveSettings,
      saveProfile,
      requestEmailVerification,
      verifyEmail,
      setPassword,
      grantFederationConsent,
      revokeFederationConsent,
      unlinkFederation,
      openPartner,
      connectFederatedData,
      refreshFederationStatus,
    }}>
      {children}
    </SleepContext.Provider>
  );
}

export function useSleep() {
  return useContext(SleepContext);
}
