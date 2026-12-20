import { Platform } from 'react-native';

// Set EXPO_PUBLIC_API_URL in mobile/.env when testing on a physical device.
const API_URL = (process.env.EXPO_PUBLIC_API_URL ||
  (Platform.OS === 'android' ? 'http://10.0.2.2:8080' : 'http://localhost:8080')).replace(/\/$/, '');

export async function api(path, { token, method = 'GET', body } = {}) {
  let response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
  } catch {
    throw new Error(`Tidak dapat terhubung ke backend (${API_URL}). Periksa server dan alamat API.`);
  }

  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    // Galat federasi memakai amplop { error: { code, message, details } }.
    const federationError = data?.error;
    const detail = data?.detail;
    const code = federationError?.code || data?.code;
    const friendlyMessages = {
      LINK_REQUIRES_PASSWORD: 'Masukkan kata sandi akun partner sekali untuk menyambungkan akun.',
      LINK_CONFLICT: 'Akun partner sudah tertaut ke identitas lain.',
      NOT_LINKED: 'Setujui tautan ke aplikasi ini terlebih dahulu.',
      VERIFICATION_INVALID: 'Kode verifikasi tidak valid atau sudah kedaluwarsa.',
      RATE_LIMITED: 'Terlalu banyak percobaan. Coba lagi beberapa saat lagi.',
      ISSUER_UNAVAILABLE: 'Layanan partner sedang tidak tersedia. Kamu tetap bisa memakai TidurKu.',
    };
    const message = federationError?.message
      || (typeof detail === 'string' ? detail : detail?.message || detail?.fields?.[0]?.message)
      || data?.message
      || friendlyMessages[code];
    const error = new Error(message || `Permintaan gagal (${response.status}).`);
    error.status = response.status;
    error.code = code;
    error.details = federationError?.details ?? detail;
    throw error;
  }
  return data;
}

export function getFederationStatus(token) {
  return api('/api/auth/federation/status', { token });
}

export function grantFederationConsent(token, audience) {
  return api('/api/auth/federation/consent', {
    token,
    method: 'POST',
    body: { provider: audience },
  });
}

export function revokeFederationConsent(token, audience) {
  return api(`/api/auth/federation/consent?provider=${encodeURIComponent(audience)}`, {
    token,
    method: 'DELETE',
  });
}

export function issueFederationToken(token, audience) {
  return api('/api/auth/federation-token', {
    token,
    method: 'POST',
    body: { audience },
  });
}

export async function exchangeFederatedToken(targetBaseUrl, token, password) {
  const baseUrl = targetBaseUrl.replace(/\/$/, '');
  let response;
  try {
    response = await fetch(`${baseUrl}/auth/federated`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({ token, ...(password ? { password } : {}) }),
    });
  } catch {
    const error = new Error('Layanan partner sedang tidak tersedia. TidurKu tetap bisa dipakai.');
    error.code = 'ISSUER_UNAVAILABLE';
    error.status = 503;
    throw error;
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const envelope = data?.error;
    const detail = data?.detail;
    const error = new Error(envelope?.message
      || (typeof detail === 'string' ? detail : detail?.message)
      || data?.message
      || 'Federasi ke layanan partner gagal.');
    error.status = response.status;
    error.code = envelope?.code || data?.code;
    error.details = envelope?.details ?? detail;
    throw error;
  }
  return data;
}

export function unlinkFederation(token, provider) {
  const query = provider ? `?provider=${encodeURIComponent(provider)}` : '';
  return api(`/api/auth/federation/link${query}`, { token, method: 'DELETE' });
}

export function requestEmailVerification(token) {
  return api('/api/auth/email/verify/request', { token, method: 'POST' });
}

export function verifyEmailToken(token) {
  return api('/api/auth/email/verify', { method: 'POST', body: { token } });
}

export function setLocalPassword(token, newPassword, currentPassword) {
  return api('/api/auth/set-password', {
    token,
    method: 'POST',
    body: { password: newPassword, ...(currentPassword ? { currentPassword } : {}) },
  });
}

export function sessionFromApi(item) {
  return {
    id: item.id,
    start: new Date(item.startAt).getTime(),
    end: new Date(item.endAt).getTime(),
    quality: item.quality,
    stress: item.stress || '',
    caffeine: item.caffeine ?? 0,
    screenMinutes: item.screenMinutes ?? 0,
    notes: item.notes || '',
    score: item.score,
  };
}
