import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import * as Location from 'expo-location';
import { useSleep } from '../context/SleepContext';
import { api } from '../services/api';
import Screen from '../components/Screen';
import TabBar from '../components/TabBar';
import { COLORS } from '../theme/colors';

const panel = { backgroundColor: '#FFFFFF', borderRadius: 20, padding: 17, gap: 11, borderWidth: 1, borderColor: COLORS.border };
const title = { fontFamily: 'Nunito', fontSize: 18, color: COLORS.text };
const muted = { fontFamily: 'Inter', fontSize: 12, lineHeight: 18, color: COLORS.muted };
const input = { minHeight: 44, borderRadius: 12, borderWidth: 1, borderColor: COLORS.border, paddingHorizontal: 12, color: COLORS.text, fontFamily: 'Inter', fontSize: 13, backgroundColor: '#FBF8FF' };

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

export default function WellbeingScreen({ navigation }) {
  const { token, account, connectFederatedData } = useSleep();
  const [user, setUser] = useState(null);
  const [wellbeing, setWellbeing] = useState(null);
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

  return <View style={{ flex: 1 }}><Screen title="Wellbeing & Koneksi" subtitle="Insight pribadi lintas aplikasi" onBack={navigation.goBack} tabs>
    {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
    {loading ? <ActivityIndicator color={COLORS.primary} /> : null}
    <View style={panel}>
      <Text style={title}>Identitas TidurKu</Text>
      <Text style={muted}>Salin ID ini dan tempelkan ke aplikasi Teduh atau Healthify jika ingin membagikan ringkasan tidur Anda ke sana.</Text>
      <Text selectable style={styles.userId}>{user?.id || 'Memuat ID…'}</Text>
      <Action label={copied ? 'Tersalin!' : 'Salin User ID'} onPress={copyUserId} disabled={!user?.id || busy} secondary />
      <View style={styles.toggleRow}><View style={{ flex: 1, gap: 4 }}><Text style={styles.label}>Izinkan Berbagi Data Tidur</Text><Text style={muted}>{user?.shareSleepData ? 'Healthify dan Teduh dapat meminta ringkasan tidur.' : 'Akses partner ditolak sampai izin dinyalakan kembali.'}</Text></View><Switch accessibilityLabel="Izinkan Berbagi Data Tidur" value={Boolean(user?.shareSleepData)} onValueChange={toggleSharing} disabled={busy || !user} /></View>
    </View>

    <View style={panel}>
      <Text style={title}>Koneksi Teduh</Text>
      <Text style={muted}>1. Login ke Teduh. 2. Buka Pengaturan → Consents dan aktifkan izin untuk TidurKu. 3. Salin Teduh User ID dari profil Teduh, lalu tempelkan di bawah.</Text>
      <Text style={muted}>Persetujuan akun bersama saja belum menautkan sumber data ke insight TidurKu. Tombol berikut menyimpan ID akun Teduh hasil federasi agar ringkasan mood dapat dimuat.</Text>
      <StatusBadge status={teduh.status} linked={Boolean(user?.teduhUserId)} />
      {account?.federationConsents?.includes('teduh') ? <Action label={busy ? 'Menghubungkan dan memuat…' : 'Muat data Teduh lewat akun bersama'} onPress={() => loadFederatedPartner('teduh')} disabled={busy || loading} /> : null}
      {user?.teduhUserId ? <Text style={muted}>Teduh User ID: {user.teduhUserId}</Text> : <TextInput accessibilityLabel="Teduh User ID" value={teduhId} onChangeText={setTeduhId} autoCapitalize="none" autoCorrect={false} placeholder="Tempel Teduh User ID" placeholderTextColor={COLORS.muted} style={input} />}
      <Action label={busy ? 'Menghubungkan…' : user?.teduhUserId ? 'Putuskan Koneksi' : 'Hubungkan Teduh'} onPress={linkTeduh} disabled={busy || loading} secondary={Boolean(user?.teduhUserId)} />
      <StatusText status={teduh.status} service="Teduh" />
    </View>

    <View style={panel}>
      <Text style={title}>Koneksi Healthify</Text>
      <Text style={muted}>1. Login di Healthify melalui POST /api/auth/login. 2. Salin nilai access_token dari respons login (berlaku 24 jam). 3. Tempel JWT di sini. Jangan tempel User ID atau seluruh respons JSON.</Text>
      <Text style={muted}>Persetujuan akun bersama saja belum menautkan sumber data ke insight TidurKu. Tombol berikut menyimpan sesi Healthify hasil federasi agar data obat dan readiness dapat dimuat.</Text>
      <StatusBadge status={healthify.status} linked={Boolean(user?.hasHealthifyLinked)} />
      {account?.federationConsents?.includes('healthify') ? <Action label={busy ? 'Menghubungkan dan memuat…' : 'Muat data Healthify lewat akun bersama'} onPress={() => loadFederatedPartner('healthify')} disabled={busy || loading} /> : null}
      {user?.hasHealthifyLinked && !showHealthifyToken ? <Text style={muted}>Token tersimpan dan tidak ditampilkan kembali.</Text> : <View style={styles.tokenRow}><TextInput accessibilityLabel="Token Healthify" value={healthifyToken} onChangeText={setHealthifyToken} autoCapitalize="none" autoCorrect={false} secureTextEntry={!tokenVisible} placeholder="access_token JWT" placeholderTextColor={COLORS.muted} style={[input, { flex: 1 }]} /><Pressable accessibilityRole="button" onPress={() => setTokenVisible(value => !value)}><Text style={styles.inlineAction}>{tokenVisible ? 'Sembunyikan' : 'Tampilkan'}</Text></Pressable></View>}
      {user?.hasHealthifyLinked && !showHealthifyToken ? <View style={styles.row}><View style={{ flex: 1 }}><Action label="Perbarui Token" onPress={() => setShowHealthifyToken(true)} disabled={busy || loading} secondary /></View><View style={{ flex: 1 }}><Action label={busy ? 'Memutuskan…' : 'Putuskan Koneksi'} onPress={unlinkHealthify} disabled={busy || loading} /></View></View> : <View style={styles.row}><View style={{ flex: 1 }}><Action label={busy ? 'Menyimpan…' : user?.hasHealthifyLinked ? 'Simpan Token Baru' : 'Hubungkan Healthify'} onPress={saveHealthifyToken} disabled={busy || loading} /></View>{user?.hasHealthifyLinked ? <View style={{ flex: 1 }}><Action label="Batal" onPress={() => { setShowHealthifyToken(false); setHealthifyToken(''); }} secondary /></View> : null}</View>}
      <StatusText status={healthify.status} service="Healthify" />
    </View>

    <View style={panel}>
      <Text style={title}>Lokasi & risiko cuaca</Text>
      <Text style={muted}>Koordinat digunakan untuk prakiraan risiko lokasi, tidak mengubah skor cuaca menjadi diagnosis.</Text>
      <View style={styles.row}><TextInput accessibilityLabel="Latitude" value={lat} onChangeText={setLat} keyboardType="numbers-and-punctuation" placeholder="Latitude" placeholderTextColor={COLORS.muted} style={[input, { flex: 1 }]} /><TextInput accessibilityLabel="Longitude" value={lon} onChangeText={setLon} keyboardType="numbers-and-punctuation" placeholder="Longitude" placeholderTextColor={COLORS.muted} style={[input, { flex: 1 }]} /></View>
      <View style={styles.row}><View style={{ flex: 1 }}><Action label="Gunakan Lokasi Saya" onPress={useDeviceLocation} disabled={busy} secondary /></View><View style={{ flex: 1 }}><Action label="Lokasi Demo (Bandung)" onPress={() => { setLat('-6.8915'); setLon('107.6107'); }} secondary /></View></View>
      <Action label="Simpan koordinat" onPress={saveLocation} disabled={busy} />
      {personal.weatherRisk ? <StatusBadge status={personal.weatherRisk.status} linked={personal.weatherRisk.status === 'ok'} /> : null}
      <StatusText status={personal.weatherRisk?.status} service="risiko cuaca" />
    </View>

    <View style={panel}>
      <Text style={title}>Dampak lintas aplikasi terhadap tidur</Text>
      {(personal.sleepImpacts || []).length ? personal.sleepImpacts.map((impact, index) => <View key={`${impact.source}-${index}`} style={styles.impact}><Text style={styles.label}>{impact.title}</Text><Text style={[styles.severity, impact.severity === 'warning' && styles.warning, impact.severity === 'positive' && styles.positive]}>{impact.severity === 'warning' ? 'Perhatian' : impact.severity === 'positive' ? 'Positif' : 'Info'}</Text><Text style={muted}>{impact.description}</Text></View>) : <Text style={muted}>Tautkan Healthify atau Teduh dan isi riwayat tidur untuk melihat konteks personal.</Text>}
    </View>

    <View style={panel}>
      <Text style={title}>Lemari obat & kesiapan · Healthify</Text>
      <StatusText status={healthify.status} service="Healthify" />
      {medicines.length ? medicines.map((item, index) => <View key={String(item.id || item.name || index)} style={styles.listRow}><Text style={[muted, { flex: 1 }]}>{item.name || item.medicine_name || item.medicineName || 'Obat'}</Text><Text style={styles.label}>Stok: {stockFrom(item) ?? '—'}</Text></View>) : medicinesData.status === 'ok' ? <Text style={muted}>Belum ada obat aktif yang tercatat.</Text> : null}
      <Text style={styles.label}>Kesiapan 7 hari</Text>
      {readiness.length ? readiness.slice(0, 7).map((item, index) => <Text key={String(item.date || item.id || index)} style={muted}>{item.date || item.recorded_at || `Hari ${index + 1}`} · skor {item.score ?? item.readiness_score ?? item.readinessScore ?? item.value ?? '—'}</Text>) : null}
      {readinessDays.length ? readinessDays.slice(0, 7).map((item, index) => <Text key={String(item.date || index)} style={muted}>{item.date || `Hari ${index + 1}`} · {item.humid ? 'lembap' : 'tidak lembap'}{item.rainy ? ' · hujan' : ''}</Text>) : null}
      {readinessRisk != null || readinessLevel ? <View style={styles.listRow}><Text style={muted}>Risiko kesiapan</Text><Text style={styles.metric}>{readinessRisk ?? '—'}{readinessLevel ? ` · ${readinessLevel}` : ''}</Text></View> : null}
      {stockDaysLeft != null ? <View style={styles.listRow}><Text style={muted}>Stok obat cukup</Text><Text style={styles.metric}>{stockDaysLeft} hari</Text></View> : null}
      {stockRunsOutOn ? <Text style={muted}>Perkiraan stok habis: {stockRunsOutOn}</Text> : null}
      {readinessAdvice ? <Text style={muted}>{readinessAdvice}</Text> : null}
      {!readiness.length && !readinessDays.length && readinessRisk == null && !readinessAdvice && healthify.status === 'ok' ? <Text style={muted}>{metricFrom(readinessData) ?? 'Belum ada data kesiapan.'}</Text> : null}
    </View>

    <View style={panel}>
      <Text style={title}>Mood & WHO-5 · Teduh</Text>
      <StatusText status={teduh.status} service="Teduh" />
      {teduh.status === 'ok' ? <>
        <View style={styles.listRow}><Text style={muted}>Rata-rata mood 7 hari</Text><Text style={styles.metric}>{mood.averageMood7d ?? mood.averageMood7Days ?? mood.average_mood_7d ?? mood.mood_average ?? mood.averageMood ?? mood.mood ?? '—'}</Text></View>
        <View style={styles.listRow}><Text style={muted}>Emosi dominan</Text><Text style={styles.metric}>{mood.dominantEmotion ?? mood.dominant_emotion ?? mood.dominant_mood ?? mood.dominantMood ?? '—'}</Text></View>
        <View style={styles.listRow}><Text style={muted}>Skor WHO-5</Text><Text style={styles.metric}>{mood.who5Score ?? mood.latestWho5Score ?? mood.who5_score ?? mood.wellbeing_score ?? mood.wellbeingScore ?? '—'}</Text></View>
      </> : null}
    </View>

    <View style={panel}>
      <Text style={title}>Ringkasan tidur · TidurKu</Text>
      <View style={styles.metrics}>
        <View style={styles.metricCard}><Text style={styles.metric}>{sleep.latestSleepScore ?? '—'}</Text><Text style={muted}>Skor terbaru</Text></View>
        <View style={styles.metricCard}><Text style={styles.metric}>{sleep.averageDurationHours7d == null ? '—' : `${sleep.averageDurationHours7d} jam`}</Text><Text style={muted}>Rata-rata durasi 7 hari</Text></View>
      </View>
      <Text style={muted}>Target {sleep.goalHours ?? '—'} jam · selisih {sleep.sleepDurationDeltaHours == null ? '—' : `${sleep.sleepDurationDeltaHours} jam`}</Text>
      {sleep.latestSession ? <Text style={muted}>Sesi terbaru {String(sleep.latestSession.date)} · {sleep.latestSession.durationHours} jam · kualitas {sleep.latestSession.quality ?? '—'}</Text> : <Text style={muted}>Belum ada sesi tidur.</Text>}
      <Action label={busy ? 'Memuat…' : 'Muat ulang insight'} onPress={() => run(refresh)} disabled={busy} secondary />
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
  impact: { gap: 5, padding: 12, borderRadius: 14, backgroundColor: COLORS.surface },
  severity: { alignSelf: 'flex-start', backgroundColor: '#E2F5FF', color: '#235579', borderRadius: 10, paddingHorizontal: 8, paddingVertical: 3, fontFamily: 'Nunito', fontSize: 11 },
  warning: { backgroundColor: '#FFE5F0', color: '#9F2358' },
  positive: { backgroundColor: '#E4F5EE', color: '#237B69' },
  listRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, borderBottomWidth: 1, borderColor: '#F0EAF5', paddingVertical: 7 },
  metric: { color: COLORS.primary, fontFamily: 'Nunito', fontSize: 16 },
  metrics: { flexDirection: 'row', gap: 9 },
  metricCard: { flex: 1, borderRadius: 14, padding: 12, backgroundColor: COLORS.surface, gap: 5 },
  error: { backgroundColor: '#FFE5F0', color: COLORS.danger, padding: 12, borderRadius: 12, fontFamily: 'Inter', fontSize: 12 },
});
