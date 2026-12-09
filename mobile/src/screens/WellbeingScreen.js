import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, Share, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import * as Clipboard from 'expo-clipboard';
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
  const message = status === 'not_configured' ? `Belum ditautkan ke ${service}.`
    : status === 'token_expired' ? 'Token kedaluwarsa. Hubungkan ulang akun untuk melanjutkan.'
      : status === 'consent_revoked' ? 'Izin akses dicabut di aplikasi partner. Tautan lokal sudah dilepas.'
        : status === 'unavailable' ? `Data ${service} belum tersedia. Coba muat ulang beberapa saat lagi.` : null;
  return message ? <Text style={muted}>{message}</Text> : null;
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
  const latest = list[0] || payload || {};
  return latest.score ?? latest.readiness_score ?? latest.readinessScore ?? latest.value ?? null;
}
function stockFrom(item) {
  return item.remaining_stock ?? item.remainingStock ?? item.stock ?? item.quantity ?? item.remaining ?? null;
}

export default function WellbeingScreen({ navigation }) {
  const { token } = useSleep();
  const [user, setUser] = useState(null);
  const [wellbeing, setWellbeing] = useState(null);
  const [teduhId, setTeduhId] = useState('');
  const [healthifyToken, setHealthifyToken] = useState('');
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
      ...(personal.teduhPersonal?.status === 'consent_revoked' ? { teduhUserId: null } : {}),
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
          ...(personal.teduhPersonal?.status === 'consent_revoked' ? { teduhUserId: null } : {}),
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
      Alert.alert('ID disalin', 'User ID TidurKu siap ditempel di aplikasi partner.');
    } catch {
      await Share.share({ message: user.id });
    }
  }
  const linkTeduh = () => run(async () => {
    if (user?.teduhUserId) await api('/api/integrations/teduh', { token, method: 'DELETE' });
    else {
      if (!teduhId.trim()) throw new Error('Masukkan Teduh User ID terlebih dahulu.');
      await api('/api/integrations/teduh', { token, method: 'PUT', body: { teduhUserId: teduhId.trim() } });
    }
    await refresh();
  });
  const linkHealthify = () => run(async () => {
    if (user?.hasHealthifyLinked) await api('/api/integrations/healthify', { token, method: 'DELETE' });
    else {
      if (!healthifyToken.trim()) throw new Error('Tempel access_token Healthify terlebih dahulu.');
      await api('/api/integrations/healthify', { token, method: 'PUT', body: { accessToken: healthifyToken.trim() } });
      setHealthifyToken('');
    }
    await refresh();
  });
  const saveLocation = () => run(async () => {
    const latitude = Number(lat.replace(',', '.')), longitude = Number(lon.replace(',', '.'));
    if (!lat.trim() || !lon.trim() || !Number.isFinite(latitude) || !Number.isFinite(longitude) || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) throw new Error('Masukkan latitude dan longitude yang valid.');
    await api('/api/me', { token, method: 'PATCH', body: { lat: latitude, lon: longitude } });
    await refresh();
  });
  const toggleSharing = value => run(async () => {
    const profile = await api('/api/me', { token, method: 'PATCH', body: { shareSleepData: value } });
    setUser(profile);
  });

  const personal = wellbeing || {};
  const healthify = personal.healthify || { status: 'not_configured' };
  const medicinesData = healthify.medicines || { status: healthify.status };
  const readinessData = healthify.readiness || { status: healthify.status };
  const medicines = valuesFrom(medicinesData, 'medicines');
  const readiness = valuesFrom(readinessData, 'readiness', 'scores');
  const mood = personal.teduhPersonal || { status: 'not_configured' };
  const sleep = personal.sleep || {};

  return <View style={{ flex: 1 }}><Screen title="Wellbeing & Koneksi" subtitle="Insight pribadi lintas aplikasi" onBack={navigation.goBack} tabs>
    {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
    {loading ? <ActivityIndicator color={COLORS.primary} /> : null}
    <View style={panel}>
      <Text style={title}>Identitas TidurKu</Text>
      <Text style={muted}>Bagikan ID ini di aplikasi partner untuk menautkan akun per pengguna.</Text>
      <Text selectable style={styles.userId}>{user?.id || 'Memuat ID…'}</Text>
      <Action label="Salin ID" onPress={copyUserId} disabled={!user?.id || busy} secondary />
      <View style={styles.toggleRow}><View style={{ flex: 1, gap: 4 }}><Text style={styles.label}>Izinkan berbagi ringkasan tidur</Text><Text style={muted}>{user?.shareSleepData ? 'Healthify dan Teduh dapat meminta ringkasan tidur.' : 'Akses partner ditolak sampai izin dinyalakan kembali.'}</Text></View><Switch accessibilityLabel="Izin berbagi data tidur" value={Boolean(user?.shareSleepData)} onValueChange={toggleSharing} disabled={busy || !user} /></View>
    </View>

    <View style={panel}>
      <Text style={title}>Koneksi Teduh</Text>
      {user?.teduhUserId ? <Text style={muted}>Terhubung · {user.teduhUserId}</Text> : <TextInput accessibilityLabel="Teduh User ID" value={teduhId} onChangeText={setTeduhId} autoCapitalize="none" placeholder="Teduh User ID" placeholderTextColor={COLORS.muted} style={input} />}
      <Action label={busy ? 'Menyimpan…' : user?.teduhUserId ? 'Putuskan Teduh' : 'Hubungkan Teduh'} onPress={linkTeduh} disabled={busy || loading} secondary={Boolean(user?.teduhUserId)} />
      <StatusText status={mood.status} service="Teduh" />
    </View>

    <View style={panel}>
      <Text style={title}>Koneksi Healthify</Text>
      {user?.hasHealthifyLinked ? <Text style={muted}>Token tersimpan dengan aman · tidak ditampilkan kembali.</Text> : <>
        <Text style={muted}>Login di Healthify lalu tempel access_token JWT Anda di sini untuk melihat korelasi obat & kesiapan fisik dengan tidur.</Text>
        <TextInput accessibilityLabel="Token Healthify" value={healthifyToken} onChangeText={setHealthifyToken} autoCapitalize="none" autoCorrect={false} secureTextEntry placeholder="access_token JWT" placeholderTextColor={COLORS.muted} style={input} />
      </>}
      <Action label={busy ? 'Menyimpan…' : user?.hasHealthifyLinked ? 'Putuskan Healthify' : 'Hubungkan Healthify'} onPress={linkHealthify} disabled={busy || loading} secondary={Boolean(user?.hasHealthifyLinked)} />
      <StatusText status={healthify.status} service="Healthify" />
    </View>

    <View style={panel}>
      <Text style={title}>Lokasi & risiko cuaca</Text>
      <Text style={muted}>Koordinat digunakan untuk prakiraan risiko lokasi, tidak mengubah skor cuaca menjadi diagnosis.</Text>
      <View style={styles.row}><TextInput accessibilityLabel="Latitude" value={lat} onChangeText={setLat} keyboardType="numbers-and-punctuation" placeholder="Latitude" placeholderTextColor={COLORS.muted} style={[input, { flex: 1 }]} /><TextInput accessibilityLabel="Longitude" value={lon} onChangeText={setLon} keyboardType="numbers-and-punctuation" placeholder="Longitude" placeholderTextColor={COLORS.muted} style={[input, { flex: 1 }]} /></View>
      <View style={styles.row}><Action label="Isi Bandung" onPress={() => { setLat('-6.8915'); setLon('107.6107'); }} secondary /><View style={{ flex: 1 }}><Action label="Simpan koordinat" onPress={saveLocation} disabled={busy} /></View></View>
    </View>

    <View style={panel}>
      <Text style={title}>Dampak lintas aplikasi terhadap tidur</Text>
      {(personal.sleepImpacts || []).length ? personal.sleepImpacts.map((impact, index) => <View key={`${impact.source}-${index}`} style={styles.impact}><Text style={styles.label}>{impact.title}</Text><Text style={muted}>{impact.message}</Text></View>) : <Text style={muted}>Tautkan Healthify atau Teduh dan isi riwayat tidur untuk melihat konteks personal.</Text>}
    </View>

    <View style={panel}>
      <Text style={title}>Lemari obat & kesiapan · Healthify</Text>
      <StatusText status={healthify.status} service="Healthify" />
      <StatusText status={medicinesData.status} service="lemari obat" />
      {medicines.length ? medicines.map((item, index) => <View key={String(item.id || item.name || index)} style={styles.listRow}><Text style={[muted, { flex: 1 }]}>{item.name || item.medicine_name || item.medicineName || 'Obat'}</Text><Text style={styles.label}>Stok: {stockFrom(item) ?? '—'}</Text></View>) : medicinesData.status === 'ok' ? <Text style={muted}>Belum ada obat aktif yang tercatat.</Text> : null}
      <Text style={styles.label}>Kesiapan 7 hari</Text>
      {readiness.length ? readiness.slice(0, 7).map((item, index) => <Text key={String(item.date || item.id || index)} style={muted}>{item.date || item.recorded_at || `Hari ${index + 1}`} · skor {item.score ?? item.readiness_score ?? item.readinessScore ?? item.value ?? '—'}</Text>) : readinessData.status === 'ok' ? <Text style={muted}>{metricFrom(readinessData) ?? 'Belum ada skor readiness.'}</Text> : <StatusText status={readinessData.status} service="readiness" />}
    </View>

    <View style={panel}>
      <Text style={title}>Mood & WHO-5 · Teduh</Text>
      <StatusText status={mood.status} service="Teduh" />
      {mood.status === 'ok' ? <>
        <View style={styles.listRow}><Text style={muted}>Rata-rata mood 7 hari</Text><Text style={styles.metric}>{mood.average_mood_7d ?? mood.averageMood7d ?? mood.mood_average ?? mood.averageMood ?? mood.mood ?? '—'}</Text></View>
        <View style={styles.listRow}><Text style={muted}>Emosi dominan</Text><Text style={styles.metric}>{mood.dominant_emotion ?? mood.dominantEmotion ?? mood.dominant_mood ?? mood.dominantMood ?? '—'}</Text></View>
        <View style={styles.listRow}><Text style={muted}>Skor WHO-5</Text><Text style={styles.metric}>{mood.who5_score ?? mood.who5Score ?? mood.wellbeing_score ?? mood.wellbeingScore ?? '—'}</Text></View>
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
  toggleRow: { flexDirection: 'row', alignItems: 'center', gap: 8, borderTopWidth: 1, borderColor: COLORS.border, paddingTop: 10 },
  label: { color: COLORS.text, fontFamily: 'Nunito', fontSize: 14 },
  row: { flexDirection: 'row', gap: 9, alignItems: 'center' },
  impact: { gap: 5, padding: 12, borderRadius: 14, backgroundColor: COLORS.surface },
  listRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, borderBottomWidth: 1, borderColor: '#F0EAF5', paddingVertical: 7 },
  metric: { color: COLORS.primary, fontFamily: 'Nunito', fontSize: 16 },
  metrics: { flexDirection: 'row', gap: 9 },
  metricCard: { flex: 1, borderRadius: 14, padding: 12, backgroundColor: COLORS.surface, gap: 5 },
  error: { backgroundColor: '#FFE5F0', color: COLORS.danger, padding: 12, borderRadius: 12, fontFamily: 'Inter', fontSize: 12 },
});
