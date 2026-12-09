import { api } from './api';

const DEFAULT_PARTNER_URLS = {
  teduh: 'https://teduh.stei.site/api',
  healthify: 'https://healthify.stei.site/api',
};

export const PARTNER_LABELS = {
  teduh: 'Teduh',
  healthify: 'Healthify',
};

export const FEDERATION_DATA_NOTE =
  'Yang dibagikan hanya identitas akun: ID pengguna, email, status verifikasi email, dan nama tampilan. '
  + 'Data tidur, mood, atau kesehatan tidak ikut dikirim.';

const partnerSessions = new Map();
const partnerErrors = new Map();

function configuredUrl(provider) {
  const envValue = provider === 'teduh'
    ? process.env.EXPO_PUBLIC_TEDUH_API_URL
    : process.env.EXPO_PUBLIC_HEALTHIFY_API_URL;
  return (envValue || DEFAULT_PARTNER_URLS[provider] || '').replace(/\/$/, '');
}

export function partnerBaseUrl(provider) {
  return configuredUrl(provider);
}

function partnerError(provider, response, data) {
  const federationError = data?.error;
  const message = federationError?.message
    || (typeof data?.detail === 'string' ? data.detail : data?.detail?.message)
    || (response.status === 409
      ? `Akun di ${PARTNER_LABELS[provider]} memerlukan kata sandi sekali untuk ditautkan.`
      : `Layanan ${PARTNER_LABELS[provider]} sedang tidak dapat dihubungi.`);
  const error = new Error(message);
  error.status = response.status;
  error.code = federationError?.code;
  error.details = federationError?.details;
  return error;
}

export function getPartnerSession(provider) {
  return partnerSessions.get(provider) || null;
}

export function clearPartnerSession(provider) {
  partnerSessions.delete(provider);
}

export function clearAllPartnerSessions() {
  partnerSessions.clear();
  partnerErrors.clear();
}

export function partnerSessionSnapshot() {
  return Object.fromEntries([...partnerSessions.entries()].map(([provider, session]) => [
    provider,
    {
      connected: Boolean(session?.accessToken),
      expiresAt: session?.expiresAt || null,
      user: session?.user || null,
    },
  ]));
}

export function getPartnerError(provider) {
  return partnerErrors.get(provider) || '';
}

async function requestPartnerToken(localToken, provider, password) {
  const guarantee = await api('/api/auth/federation-token', {
    token: localToken,
    method: 'POST',
    body: { audience: provider },
  });
  const base = configuredUrl(provider);
  if (!base) throw new Error(`Alamat API ${PARTNER_LABELS[provider]} belum diatur.`);
  let response;
  try {
    response = await fetch(`${base}/auth/federated`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({
        token: guarantee.token,
        ...(password ? { password } : {}),
      }),
    });
  } catch {
    throw new Error(`Layanan ${PARTNER_LABELS[provider]} sedang tidak tersedia. TidurKu tetap bisa dipakai.`);
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = partnerError(provider, response, data);
    if (!error.code && response.status === 409) error.code = 'LINK_REQUIRES_PASSWORD';
    throw error;
  }
  return data;
}

export async function ensurePartnerSession(localToken, provider, { password, force = false } = {}) {
  const cached = partnerSessions.get(provider);
  if (!force && cached?.accessToken && cached.expiresAt - Date.now() > 30_000) {
    return cached;
  }

  const result = await requestPartnerToken(localToken, provider, password);
  const session = {
    provider,
    accessToken: result.accessToken,
    tokenType: result.tokenType || 'bearer',
    expiresIn: result.expiresIn || 86400,
    expiresAt: Date.now() + (result.expiresIn || 86400) * 1000,
    user: result.user || null,
    created: Boolean(result.created),
    linked: Boolean(result.linked),
  };
  partnerSessions.set(provider, session);
  partnerErrors.delete(provider);
  return session;
}

export async function syncPartnerSessions(localToken, consents = []) {
  const providers = consents.filter(provider => provider === 'teduh' || provider === 'healthify');
  const results = await Promise.allSettled(
    providers.map(provider => ensurePartnerSession(localToken, provider)),
  );
  results.forEach((result, index) => {
    const provider = providers[index];
    if (result.status === 'rejected') {
      partnerErrors.set(provider, result.reason?.message || 'Layanan partner tidak tersedia.');
      clearPartnerSession(provider);
    }
  });
  return partnerSessionSnapshot();
}
