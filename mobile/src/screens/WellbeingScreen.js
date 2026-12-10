import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import * as Location from 'expo-location';
import { useSleep } from '../context/SleepContext';
import { api } from '../services/api';
import Screen from '../components/Screen';
import TabBar from '../components/TabBar';
import { COLORS } from '../theme/colors';
import { Ionicons } from '@expo/vector-icons';
import { FederationContent } from './FederationScreen';

const panel = { backgroundColor: '#FFFFFF', borderRadius: 20, padding: 17, gap: 11, borderWidth: 1, borderColor: COLORS.border };
const title = { fontFamily: 'Nunito', fontSize: 18, color: COLORS.text };
const muted = { fontFamily: 'Inter', fontSize: 12, lineHeight: 18, color: COLORS.muted };
const input = { minHeight: 44, borderRadius: 12, borderWidth: 1, borderColor: COLORS.border, paddingHorizontal: 12, color: COLORS.text, fontFamily: 'Inter', fontSize: 13, backgroundColor: '#FBF8FF' };

function InsightHeading({ icon, children, tint = COLORS.primary }) {
  return <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
    <View style={{ width: 36, height: 36, borderRadius: 12, backgroundColor: tint === COLORS.primary ? COLORS.surface : '#E2F5FF', alignItems: 'center', justifyContent: 'center' }}><Ionicons name={icon} size={20} color={tint} /></View>
    <Text style={[title, { flex: 1 }]}>{children}</Text>
  </View>;
}

function Action({ label, onPress, secondary = false, disabled = false }) {
  return <Pressable accessibilityRole="button" onPress={onPress} disabled={disabled} style={({ pressed }) => [styles.action, secondary && styles.secondary, (pressed || disabled) && { opacity: 0.6 }]}><Text style={[styles.actionText, secondary && { color: COLORS.primary }]}>{label}</Text></Pressable>;
}
function StatusText({ status, service }) {
  const message = status === 'not_linked' || status === 'not_configured' ? `Belum terhubung ke ${service}.`
    : status === 'token_expired' ? 'Token Healthify kedaluwarsa (berlaku 24 jam). Login ulang di Healthify lalu tempel access_token baru.'
      : status === 'consent_revoked' ? 'Izin Dicabut / Consent Revoked. Aktifkan izin TidurKu di pengaturan consent Teduh lalu hubungkan kembali.'
        : status === 'unavailable' ? `Layanan Tidak Tersedia: data ${service} belum dapat dimuat. Coba lagi nanti.`
          : status === 'missing_location' ? 'Lokasi belum disimpan.' : null;
  return message ? <Text style={muted}>{message}</Text> : null;
}
function StatusBadge({ status, linked }) {
  const label = status === 'consent_revoked' ? 'Izin Dicabut / Consent Revoked'
    : status === 'unavailable' ? 'Layanan Tidak Tersedia'
      : status === 'token_expired' ? 'Token kedaluwarsa'
        : linked ? 'Terhubung' : 'Belum Terhubung';
  const color = status === 'consent_revoked' || status === 'token_expired' || status === 'unavailable' ? '#9F2358' : linked ? '#237B69' : COLORS.muted;
  return <Text style={[styles.badge, { color, backgroundColor: color === '#237B69' ? '#E4F5EE' : color === '#9F2358' ? '#FFE5F0' : COLORS.surface }]}>{label}</Text>;
}
function valuesFrom(payload, ...keys) {
  if (Array.isArray(payload)) return payload;
  if (!payload || typeof payload !== 'object') return [];
  for (const key of [...keys, 'items', 'data', 'results']) {
    const value = payload[key];
    if (Array.isArray(value)) return value;
    if (value && typeof value === 'object') {
      const nested = valuesFrom(value, ...keys);
      if (nested.length) return nested;
    }
  }
  return [];
}
function metricFrom(payload) {
  const list = valuesFrom(payload, 'readiness', 'scores');
  const latest = list[0] || payload?.readiness || payload?.data || payload || {};
  return latest.score ?? latest.readiness_score ?? latest.readinessScore ?? latest.value
    ?? latest.average_score_7d ?? latest.averageScore7d ?? latest.averageScore7D ?? null;
}
function stockFrom(item) {
  return item.stock_units ?? item.stockUnits ?? item.remaining_stock ?? item.remainingStock ?? item.stock ?? item.quantity ?? item.remaining ?? null;
}

export function EnvironmentReadiness({ readinessData = {} }) {
  const readiness = valuesFrom(readinessData, 'readiness', 'scores', 'items');
  const days = Array.isArray(readinessData.days) ? readinessData.days : [];
  const risk = readinessData.risk_score ?? readinessData.riskScore ?? null;
  const level = readinessData.risk_level ?? readinessData.riskLevel ?? null;
  return <View style={{ gap: 9, borderTopWidth: 1, borderColor: COLORS.border, paddingTop: 12 }}>
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 7 }}><Ionicons name="calendar-outline" size={18} color={COLORS.primary} /><Text style={styles.label}>Kesiapan 7 hari</Text></View>
    {readiness.length ? readiness.slice(0, 7).map((item, index) => <Text key={String(item.date || item.id || index)} style={muted}>{item.date || item.recorded_at || `Hari ${index + 1}`} · skor {item.score ?? item.readiness_score ?? item.readinessScore ?? item.value ?? '—'}</Text>) : null}
    {days.length ? <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 7 }}>{days.slice(0, 7).map((item, index) => <View key={String(item.date || index)} style={{ minWidth: '47%', flexGrow: 1, borderRadius: 11, backgroundColor: item.rainy ? '#E2F5FF' : COLORS.surface, padding: 9, flexDirection: 'row', gap: 6, alignItems: 'center' }}><Ionicons name={item.rainy ? 'rainy-outline' : item.humid ? 'water-outline' : 'sunny-outline'} size={17} color={item.rainy ? '#235579' : COLORS.primary} /><Text style={[muted, { flex: 1 }]}>{item.date || `Hari ${index + 1}`} · {item.humid ? 'lembap' : 'tidak lembap'}{item.rainy ? ' · hujan' : ''}</Text></View>)}</View> : null}
    {risk != null || level ? <View style={[styles.metricCard, { backgroundColor: '#FFF1F5' }]}><Ionicons name="alert-circle-outline" size={20} color="#9F2358" /><Text style={[styles.metric, { color: '#9F2358', fontSize: 23 }]}>{risk ?? '—'}{level ? ` · ${level}` : ''}</Text><Text style={muted}>Risiko kesiapan</Text></View> : null}
    {!readiness.length && !days.length && risk == null && !level ? <Text style={muted}>{metricFrom(readinessData) ?? 'Belum ada data kesiapan.'}</Text> : null}
  </View>;
}

function displaySleepImpacts(impacts = []) {
  const generic = impacts.filter(item => item.source === 'healthify' && item.description?.includes('Data ini belum cukup untuk menyimpulkan efek obat terhadap tidur.'));
  if (!generic.length) return impacts;
  const names = generic.map(item => item.title?.replace(/^Obat dan tidur:\s*/, '')).filter(Boolean);
  const context = generic[0].description.split(' Rata-rata tidur 7 hari ')[1]?.split(' Data ini belum cukup')[0];
  const summary = {
    source: 'healthify', severity: 'info', title: 'Catatan obat dan tidur',
    description: `Lemari obat Healthify: ${[...new Set(names)].join(', ')}. ${context ? `Rata-rata tidur 7 hari ${context}` : 'Catatan tidur belum tersedia untuk periode yang sama.'}`,
  };
  const firstIndex = impacts.indexOf(generic[0]);
  return impacts.flatMap((item, index) => index === firstIndex ? [summary] : generic.includes(item) ? [] : [item]);
}

export function PartnerInsightSections({ personal = {}, onRefresh, refreshing = false }) {
  const healthify = personal.healthify || { status: 'not_configured' };
  const medicinesData = { status: healthify.status, medicines: healthify.medicines || [] };
  const readinessData = healthify.readiness || {};
  const medicines = valuesFrom(medicinesData, 'medicines');
  const teduh = personal.teduh || { status: 'not_linked', data: null };
  const mood = teduh.data || {};
  const stockDaysLeft = readinessData.stock_days_left ?? readinessData.stockDaysLeft ?? null;
  const stockRunsOutOn = readinessData.stock_runs_out_on ?? readinessData.stockRunsOutOn ?? null;
  const readinessAdvice = readinessData.advice ?? null;
  const impacts = displaySleepImpacts(personal.sleepImpacts || []);
  return <>
    <View style={panel}>
      <InsightHeading icon="medkit-outline" tint="#235579">Lemari obat · Healthify</InsightHeading>
      <StatusText status={healthify.status} service="Healthify" />
      {medicines.length ? medicines.map((item, index) => <View key={String(item.id || item.name || index)} style={styles.listRow}><Ionicons name="medical-outline" size={18} color="#235579" /><Text style={[muted, { flex: 1 }]}>{item.name || item.medicine_name || item.medicineName || 'Obat'}</Text><Text style={[styles.label, { color: '#235579', backgroundColor: '#E2F5FF', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 9 }]}>Stok: {stockFrom(item) ?? '—'}</Text></View>) : medicinesData.status === 'ok' ? <Text style={muted}>Belum ada obat aktif yang tercatat.</Text> : null}
      {stockDaysLeft != null ? <View style={[styles.metricCard, { backgroundColor: '#E7F7EF' }]}><Ionicons name="medkit-outline" size={20} color="#237B69" /><Text style={[styles.metric, { color: '#237B69', fontSize: 23 }]}>{stockDaysLeft} hari</Text><Text style={muted}>Stok obat cukup</Text></View> : null}
      {stockRunsOutOn ? <Text style={muted}><Ionicons name="calendar-outline" size={15} color={COLORS.primary} /> Perkiraan stok habis: {stockRunsOutOn}</Text> : null}
      {readinessAdvice ? <View style={{ backgroundColor: '#FFF1F5', borderRadius: 12, padding: 12, flexDirection: 'row', gap: 8 }}><Ionicons name="bulb-outline" size={19} color="#9F2358" /><Text style={[muted, { flex: 1, color: COLORS.text }]}>{readinessAdvice}</Text></View> : null}
    </View>

    <View style={panel}>
      <InsightHeading icon="heart-outline">Mood & WHO-5 · Teduh</InsightHeading>
      <StatusText status={teduh.status} service="Teduh" />
      {teduh.status === 'ok' ? <>
        <View style={styles.listRow}><Ionicons name="happy-outline" size={19} color={COLORS.primary} /><Text style={[muted, { flex: 1 }]}>Rata-rata mood 7 hari</Text><Text style={[styles.metric, { fontSize: 21 }]}>{mood.averageMood7d ?? mood.averageMood7Days ?? mood.average_mood_7d ?? mood.mood_average ?? mood.averageMood ?? mood.mood ?? '—'}</Text></View>
        <View style={styles.listRow}><Ionicons name="heart-outline" size={19} color={COLORS.primary} /><Text style={[muted, { flex: 1 }]}>Emosi dominan</Text><Text style={styles.metric}>{mood.dominantEmotion ?? mood.dominant_emotion ?? mood.dominant_mood ?? mood.dominantMood ?? '—'}</Text></View>
        <View style={styles.listRow}><Ionicons name="pulse-outline" size={19} color={COLORS.primary} /><Text style={[muted, { flex: 1 }]}>Skor WHO-5</Text><Text style={[styles.metric, { fontSize: 21 }]}>{mood.who5Score ?? mood.latestWho5Score ?? mood.who5_score ?? mood.wellbeing_score ?? mood.wellbeingScore ?? '—'}</Text></View>
      </> : null}
    </View>

    <View style={panel}>
      <InsightHeading icon="sparkles-outline">Insight Healthify dan Teduh terhadap Tidur</InsightHeading>
      {impacts.length ? impacts.map((impact, index) => <View key={`${impact.source}-${index}`} style={[styles.impact, impact.severity === 'warning' && { backgroundColor: '#FFF1F5', borderLeftColor: '#9F2358' }, impact.severity === 'positive' && { backgroundColor: '#EAF8F0', borderLeftColor: '#237B69' }]}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><Ionicons name={impact.severity === 'warning' ? 'alert-circle-outline' : impact.severity === 'positive' ? 'checkmark-circle-outline' : 'information-circle-outline'} size={20} color={impact.severity === 'warning' ? '#9F2358' : impact.severity === 'positive' ? '#237B69' : COLORS.primary} /><Text style={[styles.label, { flex: 1 }]}>{impact.title}</Text></View>
        <Text style={[styles.severity, impact.severity === 'warning' && styles.warning, impact.severity === 'positive' && styles.positive]}>{impact.severity === 'warning' ? 'Perhatian' : impact.severity === 'positive' ? 'Positif' : 'Info'}</Text>
        <Text style={muted}>{impact.description}</Text>
      </View>) : <Text style={muted}>Tautkan Healthify atau Teduh dan isi riwayat tidur untuk melihat konteks personal.</Text>}
    </View>
    <Action label={refreshing ? 'Memuat…' : 'Muat ulang insight'} onPress={onRefresh} disabled={refreshing} secondary />
  </>;
}

export default function WellbeingScreen({ navigation }) {
  const { token, account, connectFederatedData } = useSleep();
  const [user, setUser] = useState(null);
  const [wellbeing, setWellbeing] = useState(null);
  const [expandedPartner, setExpandedPartner] = useState('');
  const [teduhId, setTeduhId] = useState('');
  const [healthifyToken, setHealthifyToken] = useState('');
  const [showHealthifyToken, setShowHealthifyToken] = useState(false);
  const [tokenVisible, setTokenVisible] = useState(false);
  const [copied, setCopied] = useState(false);
  const [lat, setLat] = useState('');
  const [lon, setLon] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    const [profile, personal] = await Promise.all([
      api('/api/me', { token }),
      api('/api/wellbeing', { token }),
    ]);
    const currentProfile = {
      ...profile,
      ...(personal.healthify?.status === 'token_expired' ? { hasHealthifyLinked: false } : {}),
      ...(personal.teduh?.status === 'consent_revoked' ? { teduhUserId: null } : {}),
    };
    setUser(currentProfile);
    setTeduhId(currentProfile.teduhUserId || '');
    setLat(currentProfile.lat == null ? '' : String(currentProfile.lat));
    setLon(currentProfile.lon == null ? '' : String(currentProfile.lon));
    setWellbeing(personal);
  }, [token]);

  useEffect(() => {
    let active = true;
    Promise.all([api('/api/me', { token }), api('/api/wellbeing', { token })])
      .then(([profile, personal]) => {
        if (!active) return;
        const currentProfile = {
          ...profile,
          ...(personal.healthify?.status === 'token_expired' ? { hasHealthifyLinked: false } : {}),
          ...(personal.teduh?.status === 'consent_revoked' ? { teduhUserId: null } : {}),
        };
        setUser(currentProfile); setTeduhId(currentProfile.teduhUserId || '');
        setLat(currentProfile.lat == null ? '' : String(currentProfile.lat)); setLon(currentProfile.lon == null ? '' : String(currentProfile.lon));
        setWellbeing(personal);
      })
      .catch(reason => { if (active) setError(reason.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token]);

  async function run(action) {
    setBusy(true); setError('');
    try { await action(); } catch (reason) { setError(reason.message); }
    finally { setBusy(false); }
  }
  async function copyUserId() {
    if (!user?.id) return;
    try {
      await Clipboard.setStringAsync(user.id);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch (reason) {
      setError(`User ID gagal disalin: ${reason.message}`);
    }
  }
  const linkTeduh = () => run(async () => {
    if (user?.teduhUserId) await api('/api/integrations/teduh', { token, method: 'DELETE' });
    else {
      if (!teduhId.trim()) throw new Error('Masukkan Teduh User ID terlebih dahulu.');
      await api('/api/integrations/teduh', { token, method: 'PUT', body: { teduh_user_id: teduhId.trim() } });
    }
    await refresh();
  });
  const loadFederatedPartner = provider => run(async () => {
    await connectFederatedData(provider);
    await refresh();
  });
  const saveHealthifyToken = () => run(async () => {
    const cleaned = healthifyToken.replace(/^Bearer\s+/i, '').trim();
    if (!cleaned) throw new Error('Tempel access_token Healthify terlebih dahulu.');
    if (!/^[^.]+\.[^.]+\.[^.]+$/.test(cleaned)) throw new Error('Token tidak tampak seperti JWT. Salin access_token dari respons login Healthify (tiga bagian dipisah titik).');
    await api('/api/integrations/healthify', { token, method: 'PUT', body: { access_token: cleaned } });
    setHealthifyToken(''); setShowHealthifyToken(false); setTokenVisible(false);
    await refresh();
  });
  const unlinkHealthify = () => run(async () => {
    await api('/api/integrations/healthify', { token, method: 'DELETE' });
    setHealthifyToken(''); setShowHealthifyToken(false); setTokenVisible(false);
    await refresh();
  });
  const saveLocation = () => run(async () => {
    const latitude = Number(lat.replace(',', '.')), longitude = Number(lon.replace(',', '.'));
    if (!lat.trim() || !lon.trim() || !Number.isFinite(latitude) || !Number.isFinite(longitude) || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) throw new Error('Masukkan latitude dan longitude yang valid.');
    await api('/api/me', { token, method: 'PATCH', body: { lat: latitude, lon: longitude } });
    await refresh();
  });
  const toggleSharing = async value => {
    setBusy(true); setError('');
    try {
      const profile = await api('/api/me', { token, method: 'PATCH', body: { shareSleepData: value } });
      setUser(profile);
      Alert.alert('Izin diperbarui', value ? 'Berbagi data tidur telah diizinkan.' : 'Berbagi data tidur telah dimatikan.');
    } catch (reason) {
      setError(reason.message);
      Alert.alert('Izin gagal disimpan', reason.message);
    } finally { setBusy(false); }
  };
  const useDeviceLocation = () => run(async () => {
    const permission = await Location.requestForegroundPermissionsAsync();
    if (permission.status !== 'granted') throw new Error('Izin lokasi tidak diberikan. Isi koordinat secara manual atau gunakan lokasi demo.');
    const result = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
    setLat(result.coords.latitude.toFixed(5)); setLon(result.coords.longitude.toFixed(5));
  });

  const personal = wellbeing || {};
  const healthify = personal.healthify || { status: 'not_configured' };
  const medicinesData = { status: healthify.status, medicines: healthify.medicines || [] };
  const readinessData = healthify.readiness || {};
  const medicines = valuesFrom(medicinesData, 'medicines');
  const readiness = valuesFrom(readinessData, 'readiness', 'scores', 'items');
  const teduh = personal.teduh || { status: 'not_linked', data: null };
  const mood = teduh.data || {};
  const sleep = personal.tidurku || {};
  const readinessDays = Array.isArray(readinessData.days) ? readinessData.days : [];
  const readinessRisk = readinessData.risk_score ?? readinessData.riskScore ?? null;
  const readinessLevel = readinessData.risk_level ?? readinessData.riskLevel ?? null;
  const stockDaysLeft = readinessData.stock_days_left ?? readinessData.stockDaysLeft ?? null;
  const stockRunsOutOn = readinessData.stock_runs_out_on ?? readinessData.stockRunsOutOn ?? null;
  const readinessAdvice = readinessData.advice ?? null;

  return <View style={{ flex: 1 }}><Screen title="Koneksi aplikasi" subtitle="Kelola akun, izin, dan data partner" onBack={navigation.goBack} tabs>
    {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
    {loading ? <ActivityIndicator color={COLORS.primary} /> : null}
    <View style={panel}>
      <InsightHeading icon="link-outline">Akun Teduh & Healthify</InsightHeading>
      <Text style={muted}>Tautkan akun bersama, lalu hubungkan sumber data agar insight partner muncul di Dashboard.</Text>
      <Text style={[styles.label, { color: account?.emailVerified ? '#237B69' : COLORS.danger }]}>{account?.emailVerified ? 'Email terverifikasi' : 'Email belum terverifikasi'}</Text>
      {!account?.emailVerified ? <Action label="Verifikasi email" onPress={() => navigation.navigate('EmailVerification')} secondary /> : null}
    </View>
    <View style={panel}>
      <Text style={title}>Identitas TidurKu</Text>
      <Text style={muted}>Bagikan ID ini ke Teduh atau Healthify jika ingin mengirim ringkasan tidur.</Text>
      <Text selectable style={styles.userId}>{user?.id || 'Memuat ID…'}</Text>
      <Action label={copied ? 'Tersalin!' : 'Salin User ID'} onPress={copyUserId} disabled={!user?.id || busy} secondary />
      <View style={styles.toggleRow}><View style={{ flex: 1, gap: 4 }}><Text style={styles.label}>Izinkan Berbagi Data Tidur</Text><Text style={muted}>{user?.shareSleepData ? 'Healthify dan Teduh dapat meminta ringkasan tidur.' : 'Akses partner ditolak sampai izin dinyalakan kembali.'}</Text></View><Switch accessibilityLabel="Izinkan Berbagi Data Tidur" value={Boolean(user?.shareSleepData)} onValueChange={toggleSharing} disabled={busy || !user} /></View>
    </View>

    <View style={panel}>
      <InsightHeading icon="heart-outline">Teduh</InsightHeading>
      <Text style={muted}>Mood dan kesejahteraan</Text>
      <StatusBadge status={teduh.status} linked={Boolean(user?.teduhUserId)} />
      <FederationContent navigation={navigation} provider="teduh" expanded={expandedPartner === 'teduh'} />
      {account?.federationConsents?.includes('teduh') ? <Action label={busy ? 'Menghubungkan dan memuat…' : 'Muat ulang data Teduh'} onPress={() => loadFederatedPartner('teduh')} disabled={busy || loading} /> : null}
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: expandedPartner === 'teduh' }} onPress={() => setExpandedPartner(value => value === 'teduh' ? '' : 'teduh')} style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 12, borderTopWidth: 1, borderColor: COLORS.border }}><Text style={styles.inlineAction}>Kelola koneksi</Text><Ionicons name={expandedPartner === 'teduh' ? 'chevron-up' : 'chevron-down'} size={18} color={COLORS.primary} /></Pressable>
      {expandedPartner === 'teduh' ? <View style={{ gap: 12, padding: 12, borderRadius: 14, backgroundColor: COLORS.surface }}>
      {!user?.teduhUserId ? <View style={{ gap: 5 }}><Text style={styles.label}>Jika menghubungkan manual:</Text><Text style={muted}>1. Masuk ke Teduh.</Text><Text style={muted}>2. Aktifkan izin TidurKu di Pengaturan → Consents.</Text><Text style={muted}>3. Salin User ID Teduh, lalu tempel di bawah.</Text></View> : null}
      {user?.teduhUserId ? <Text style={muted}>Teduh User ID: {user.teduhUserId}</Text> : <TextInput accessibilityLabel="Teduh User ID" value={teduhId} onChangeText={setTeduhId} autoCapitalize="none" autoCorrect={false} placeholder="Tempel Teduh User ID" placeholderTextColor={COLORS.muted} style={input} />}
      <Action label={busy ? 'Menghubungkan…' : user?.teduhUserId ? 'Putuskan Koneksi' : 'Hubungkan Teduh'} onPress={linkTeduh} disabled={busy || loading} secondary={Boolean(user?.teduhUserId)} />
      </View> : null}
      <StatusText status={teduh.status} service="Teduh" />
    </View>

    <View style={panel}>
      <InsightHeading icon="medkit-outline">Healthify</InsightHeading>
      <Text style={muted}>Obat dan kesiapan lingkungan</Text>
      <StatusBadge status={healthify.status} linked={Boolean(user?.hasHealthifyLinked)} />
      <FederationContent navigation={navigation} provider="healthify" expanded={expandedPartner === 'healthify'} />
      {account?.federationConsents?.includes('healthify') ? <Action label={busy ? 'Menghubungkan dan memuat…' : 'Muat ulang data Healthify'} onPress={() => loadFederatedPartner('healthify')} disabled={busy || loading} /> : null}
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: expandedPartner === 'healthify' }} onPress={() => setExpandedPartner(value => value === 'healthify' ? '' : 'healthify')} style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 12, borderTopWidth: 1, borderColor: COLORS.border }}><Text style={styles.inlineAction}>Kelola koneksi</Text><Ionicons name={expandedPartner === 'healthify' ? 'chevron-up' : 'chevron-down'} size={18} color={COLORS.primary} /></Pressable>
      {expandedPartner === 'healthify' ? <View style={{ gap: 12, padding: 12, borderRadius: 14, backgroundColor: COLORS.surface }}>
      {!user?.hasHealthifyLinked || showHealthifyToken ? <View style={{ gap: 5 }}><Text style={styles.label}>Jika menghubungkan manual:</Text><Text style={muted}>1. Masuk ke Healthify dan ambil access_token.</Text><Text style={muted}>2. Tempel token di bawah, lalu hubungkan.</Text><Text style={muted}>Token berlaku 24 jam.</Text></View> : null}
      {user?.hasHealthifyLinked && !showHealthifyToken ? <Text style={muted}>Token tersimpan dan tidak ditampilkan kembali.</Text> : <View style={styles.tokenRow}><TextInput accessibilityLabel="Token Healthify" value={healthifyToken} onChangeText={setHealthifyToken} autoCapitalize="none" autoCorrect={false} secureTextEntry={!tokenVisible} placeholder="access_token JWT" placeholderTextColor={COLORS.muted} style={[input, { flex: 1 }]} /><Pressable accessibilityRole="button" onPress={() => setTokenVisible(value => !value)}><Text style={styles.inlineAction}>{tokenVisible ? 'Sembunyikan' : 'Tampilkan'}</Text></Pressable></View>}
      {user?.hasHealthifyLinked && !showHealthifyToken ? <View style={styles.row}><View style={{ flex: 1 }}><Action label="Perbarui Token" onPress={() => setShowHealthifyToken(true)} disabled={busy || loading} secondary /></View><View style={{ flex: 1 }}><Action label={busy ? 'Memutuskan…' : 'Putuskan Koneksi'} onPress={unlinkHealthify} disabled={busy || loading} /></View></View> : <View style={styles.row}><View style={{ flex: 1 }}><Action label={busy ? 'Menyimpan…' : user?.hasHealthifyLinked ? 'Simpan Token Baru' : 'Hubungkan Healthify'} onPress={saveHealthifyToken} disabled={busy || loading} /></View>{user?.hasHealthifyLinked ? <View style={{ flex: 1 }}><Action label="Batal" onPress={() => { setShowHealthifyToken(false); setHealthifyToken(''); }} secondary /></View> : null}</View>}
      </View> : null}
      <StatusText status={healthify.status} service="Healthify" />
    </View>

    <View style={panel}>
      <Text style={title}>Lokasi & risiko cuaca</Text>
      <Text style={muted}>Lokasi dipakai untuk prakiraan cuaca sekitar tempat tidurmu.</Text>
      <View style={styles.row}><TextInput accessibilityLabel="Latitude" value={lat} onChangeText={setLat} keyboardType="numbers-and-punctuation" placeholder="Latitude" placeholderTextColor={COLORS.muted} style={[input, { flex: 1 }]} /><TextInput accessibilityLabel="Longitude" value={lon} onChangeText={setLon} keyboardType="numbers-and-punctuation" placeholder="Longitude" placeholderTextColor={COLORS.muted} style={[input, { flex: 1 }]} /></View>
      <Action label="Gunakan Lokasi Saya" onPress={useDeviceLocation} disabled={busy} secondary />
      <Action label="Simpan koordinat" onPress={saveLocation} disabled={busy} />
      {personal.weatherRisk ? <StatusBadge status={personal.weatherRisk.status} linked={personal.weatherRisk.status === 'ok'} /> : null}
      <StatusText status={personal.weatherRisk?.status} service="risiko cuaca" />
    </View>

  </Screen><TabBar state={{ index: 2, routes: ['Catat', 'Dashboard', 'Profil'].map(name => ({ key: name, name })) }} navigation={{ navigate: name => navigation.navigate('Main', { screen: name }) }} /></View>;
}

const styles = StyleSheet.create({
  action: { minHeight: 42, borderRadius: 22, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 14 },
  secondary: { backgroundColor: COLORS.surface, borderWidth: 1, borderColor: COLORS.border },
  actionText: { color: '#FFFFFF', fontFamily: 'Nunito', fontSize: 14 },
  userId: { fontFamily: 'Inter', fontSize: 12, color: COLORS.primary, backgroundColor: COLORS.surface, padding: 12, borderRadius: 12 },
  badge: { alignSelf: 'flex-start', borderRadius: 14, paddingHorizontal: 10, paddingVertical: 6, fontFamily: 'Nunito', fontSize: 12 },
  toggleRow: { flexDirection: 'row', alignItems: 'center', gap: 8, borderTopWidth: 1, borderColor: COLORS.border, paddingTop: 10 },
  tokenRow: { flexDirection: 'row', alignItems: 'center', gap: 9 },
  inlineAction: { color: COLORS.primary, fontFamily: 'Nunito', fontSize: 12 },
  label: { color: COLORS.text, fontFamily: 'Nunito', fontSize: 14 },
  row: { flexDirection: 'row', gap: 9, alignItems: 'center' },
  impact: { gap: 7, padding: 12, borderRadius: 14, backgroundColor: COLORS.surface, borderLeftWidth: 3, borderLeftColor: COLORS.primary },
  severity: { alignSelf: 'flex-start', backgroundColor: '#E2F5FF', color: '#235579', borderRadius: 10, paddingHorizontal: 8, paddingVertical: 3, fontFamily: 'Nunito', fontSize: 11 },
  warning: { backgroundColor: '#FFE5F0', color: '#9F2358' },
  positive: { backgroundColor: '#E4F5EE', color: '#237B69' },
  listRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, borderBottomWidth: 1, borderColor: '#F0EAF5', paddingVertical: 7 },
  metric: { color: COLORS.primary, fontFamily: 'Nunito', fontSize: 16 },
  metrics: { flexDirection: 'row', gap: 9 },
  metricCard: { flex: 1, borderRadius: 14, padding: 12, backgroundColor: COLORS.surface, gap: 5 },
  error: { backgroundColor: '#FFE5F0', color: COLORS.danger, padding: 12, borderRadius: 12, fontFamily: 'Inter', fontSize: 12 },
});
