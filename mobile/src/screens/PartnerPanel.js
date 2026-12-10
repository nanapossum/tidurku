import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import * as Location from 'expo-location';
import { useSleep } from '../context/SleepContext';
import { api } from '../services/api';

function Action({ title, onPress, secondary, disabled }) {
  return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={({ pressed }) => [styles.button, secondary && styles.secondary, { opacity: disabled || pressed ? .55 : 1 }]}><Text style={[styles.buttonText, secondary && { color: '#6632BC' }]}>{title}</Text></Pressable>;
}
function Heading({ name, subtitle, letter }) {
  return <View style={styles.heading}><View style={[styles.icon, name === 'Healthify' && { backgroundColor: '#E2F5FF' }]}><Text style={[styles.letter, name === 'Healthify' && { color: '#235579' }]}>{letter}</Text></View><View style={{ flex: 1 }}><Text style={styles.title}>{name}</Text><Text style={styles.small}>{subtitle}</Text></View></View>;
}
export default function PartnerPanel() {
  const { token } = useSleep();
  const [code, setCode] = useState(''), [linked, setLinked] = useState(false);
  const [lat, setLat] = useState(''), [lon, setLon] = useState('');
  const [saved, setSaved] = useState(false), [weather, setWeather] = useState(null), [wellbeing, setWellbeing] = useState(null);
  const [showWeatherDetails, setShowWeatherDetails] = useState(false);
  const [busy, setBusy] = useState(''), [error, setError] = useState(''), [loading, setLoading] = useState(true);
  async function insights() {
    const results = await Promise.allSettled([api('/api/insights/environment', { token }), api('/api/wellbeing', { token })]);
    setWeather(results[0].status === 'fulfilled' ? results[0].value.weatherRisk : { status: 'unavailable' });
    const personal = results[1].status === 'fulfilled' ? results[1].value.teduhPersonal : { status: 'unavailable' };
    setWellbeing(personal);
    if (personal?.status === 'consent_revoked') setLinked(false);
  }
  useEffect(() => {
    let active = true;
    api('/api/me', { token }).then(user => {
      if (!active) return;
      setCode(user.teduhUserId || ''); setLinked(Boolean(user.teduhUserId));
      setLat(user.lat == null ? '' : String(user.lat)); setLon(user.lon == null ? '' : String(user.lon));
      setSaved(user.lat != null && user.lon != null);
    }).catch(e => { if (active) setError(e.message); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token]);
  useEffect(() => { if (linked || saved) insights(); }, [linked, saved, token]);
  async function run(key, action) { setBusy(key); setError(''); try { await action(); } catch (e) { setError(e.message); } finally { setBusy(''); } }
  const link = () => run('teduh', async () => {
    if (!linked && !code.trim()) throw new Error('Masukkan Kode / User ID Teduh.');
    const user = await api('/api/integrations/teduh', { token, method: linked ? 'DELETE' : 'PUT', ...(!linked && { body: { teduhUserId: code.trim() } }) });
    setLinked(user.linked); setCode(user.teduhUserId || ''); setWellbeing(null);
  });
  const save = () => run('lokasi', async () => {
    const latitude = Number(lat.replace(',', '.')), longitude = Number(lon.replace(',', '.'));
    if (!lat.trim() || !lon.trim() || !Number.isFinite(latitude) || !Number.isFinite(longitude) || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) throw new Error('Isi latitude (-90–90) dan longitude (-180–180) yang valid.');
    await api('/api/me', { token, method: 'PATCH', body: { lat: latitude, lon: longitude } });
    setSaved(true); await insights();
  });
  const locate = () => run('gps', async () => {
    const permission = await Location.requestForegroundPermissionsAsync();
    if (permission.status !== 'granted') throw new Error('Izin lokasi belum diberikan. Kamu bisa mengisi koordinat manual.');
    const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
    setLat(position.coords.latitude.toFixed(5)); setLon(position.coords.longitude.toFixed(5));
  });
  return <>
    <Text style={styles.intro}>Dari aplikasi partner, untuk keseharianmu.</Text>
    {loading && <ActivityIndicator color="#FFFFFF"/>}
    {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
    <View style={styles.card}>
      <Heading name="Teduh" letter="T" subtitle="Ringkasan wellbeing personal"/>
      {linked ? <Text style={styles.connected}>Terhubung</Text> : <View style={styles.field}><Text style={styles.label}>Kode / User ID Teduh</Text><TextInput accessibilityLabel="Kode / User ID Teduh" value={code} onChangeText={setCode} autoCapitalize="none" autoCorrect={false} placeholder="Masukkan kode akun Teduh" placeholderTextColor="#8A7C98" style={styles.input}/></View>}
      <Action title={busy === 'teduh' ? 'Memproses…' : linked ? 'Putuskan' : 'Hubungkan Teduh'} onPress={link} disabled={!!busy || loading} secondary={linked}/>
      {!linked ? <Text style={styles.note}>Hubungkan untuk melihat insight dari Teduh.</Text> : <View style={styles.insight}><Text style={styles.insightTitle}>Insight wellbeing</Text>{wellbeing?.status === 'ok' && (wellbeing.who5Score ?? wellbeing.latestWho5Score ?? wellbeing.wellbeingScore) != null ? <Text style={styles.score}>{wellbeing.who5Score ?? wellbeing.latestWho5Score ?? wellbeing.wellbeingScore}</Text> : <Text style={styles.small}>{wellbeing?.status === 'unavailable' ? 'Layanan Teduh tidak tersedia.' : 'Ringkasan Teduh belum tersedia.'}</Text>}<Pressable onPress={() => run('refresh', insights)} disabled={!!busy}><Text style={styles.link}>Muat ulang</Text></Pressable></View>}
    </View>
    <View style={styles.card}>
      <Heading name="Healthify" letter="H" subtitle="Lingkungan untuk persiapan tidur"/>
      {saved ? <><Text style={styles.small}>Lokasi: {lat}, {lon}</Text><Action title="Ubah lokasi" secondary onPress={() => setSaved(false)} disabled={!!busy}/></> : <>
        <Action title={busy === 'gps' ? 'Mencari lokasi…' : 'Gunakan lokasi saya'} secondary onPress={locate} disabled={!!busy || loading}/>
        <View style={styles.coordinates}>{[['Latitude', lat, setLat, 'Contoh: -6.8915'], ['Longitude', lon, setLon, '107.6107']].map(([label, value, change, placeholder]) => <View key={label} style={{ flex: 1, gap: 7 }}><Text style={styles.small}>{label}</Text><TextInput accessibilityLabel={label} value={value} onChangeText={change} placeholder={placeholder} placeholderTextColor="#8A7C98" keyboardType="numbers-and-punctuation" style={styles.input}/></View>)}</View>
        <Action title={busy === 'lokasi' ? 'Menyimpan…' : 'Simpan lokasi'} onPress={save} disabled={!!busy || loading}/>
      </>}
      {!saved ? <Text style={styles.note}>Atur lokasi untuk menyiapkan lingkungan tidur.</Text> : <View style={styles.insight}><Text style={styles.insightTitle}>Lingkungan tidurmu</Text>
        {weather?.status === 'ok' ? <>
          <Text style={styles.small}>{weather.horizonDays ? `Prakiraan ${weather.horizonDays} hari` : 'Prakiraan cuaca'}</Text>
          <Text style={styles.summary}>{weather.humidDays > 0
            ? `Diperkirakan ada ${weather.humidDays} hari lembap di lokasimu.`
            : weather.rainyDays > 0 ? `Diperkirakan ada ${weather.rainyDays} hari hujan di lokasimu.`
            : 'Periksa kenyamanan kamar saat menyiapkan waktu tidur.'}</Text>
          <View style={styles.preparation}><Text style={styles.insightTitle}>Persiapan sebelum tidur</Text><Text style={styles.small}>{weather.humidDays > 0
            ? 'Cek apakah kamar terasa lembap atau pengap. Sesuaikan ventilasi atau pengaturan ruangan dengan kondisi kamar.'
            : weather.rainyDays > 0 ? 'Periksa jendela dan pastikan area tempat tidur tetap kering jika hujan turun.'
            : 'Periksa kenyamanan suhu dan sirkulasi udara kamar sebelum tidur.'}</Text></View>
          <Text style={styles.small}>Hujan: {weather.rainyDays ?? '—'} hari · Lembap: {weather.humidDays ?? '—'} hari</Text>
          <Pressable accessibilityRole="button" accessibilityState={{ expanded: showWeatherDetails }} onPress={() => setShowWeatherDetails(value => !value)}><Text style={styles.link}>{showWeatherDetails ? 'Sembunyikan detail Healthify −' : 'Detail dari Healthify +'}</Text></Pressable>
          {showWeatherDetails && <Text style={styles.small}>Skor risiko lokasi: {weather.riskScore ?? '—'} · Level: {weather.riskLevel ?? '—'}. Ini bukan skor risiko gangguan tidur.</Text>}
        </> : <Text style={styles.small}>Informasi cuaca belum tersedia. Coba muat ulang.</Text>}
        <Text style={styles.small}>Cuaca luar belum tentu mencerminkan kondisi kamar. Saran persiapan disusun oleh TidurKu dari data Healthify.</Text><Pressable onPress={() => run('refresh', insights)} disabled={!!busy}><Text style={styles.link}>Muat ulang</Text></Pressable></View>}
    </View>
  </>;
}
const styles = StyleSheet.create({
  intro: { fontFamily: 'Inter', fontSize: 13, color: '#F2EAFF' },
  card: { backgroundColor: '#FFFFFF', borderRadius: 18, borderWidth: 1, borderColor: '#E7DDF1', padding: 16, gap: 10 },
  heading: { flexDirection: 'row', gap: 12, alignItems: 'center', marginBottom: 2 },
  icon: { width: 38, height: 38, borderRadius: 12, backgroundColor: '#F2EAFF', alignItems: 'center', justifyContent: 'center' },
  letter: { fontFamily: 'Nunito', fontSize: 24, color: '#6632BC' },
  title: { fontFamily: 'Nunito', fontSize: 20, color: '#25183C' },
  small: { fontFamily: 'Inter', fontSize: 12, lineHeight: 17, color: '#62536F' },
  label: { fontFamily: 'Nunito', fontSize: 12, color: '#25183C' }, field: { gap: 7 },
  input: { height: 40, borderRadius: 12, borderWidth: 1, borderColor: '#E7DDF1', backgroundColor: '#FBF8FF', paddingHorizontal: 12, fontFamily: 'Inter', fontSize: 12, color: '#25183C' },
  button: { minHeight: 38, borderRadius: 19, backgroundColor: '#6632BC', justifyContent: 'center', paddingHorizontal: 14 },
  secondary: { backgroundColor: '#F2EAFF', borderWidth: 1, borderColor: '#E7DDF1' },
  buttonText: { fontFamily: 'Nunito', fontSize: 13, color: '#FFFFFF' },
  note: { fontFamily: 'Inter', fontSize: 12, lineHeight: 18, color: '#62536F', marginTop: 10, marginBottom: 4 },
  coordinates: { flexDirection: 'row', gap: 12 }, connected: { color: '#237B69', fontFamily: 'Nunito', fontSize: 13 },
  insight: { borderTopWidth: 1, borderColor: '#E7DDF1', marginTop: 4, paddingTop: 14, gap: 10 },
  insightTitle: { fontFamily: 'Nunito', fontSize: 16, color: '#25183C' }, scoreRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  score: { fontFamily: 'Nunito', fontSize: 43, color: '#6632BC' }, badge: { backgroundColor: '#FFE5F0', color: '#9F2358', padding: 8, borderRadius: 15, fontFamily: 'Nunito', fontSize: 12 },
  summary: { fontFamily: 'Nunito', fontSize: 16, lineHeight: 23, color: '#25183C' },
  preparation: { padding: 14, borderRadius: 14, backgroundColor: '#F2EAFF', gap: 8 },
  metric: { flex: 1, padding: 14, borderRadius: 12, backgroundColor: '#F2EAFF', gap: 5 },
  link: { color: '#6632BC', fontFamily: 'Nunito', fontSize: 13 }, error: { backgroundColor: '#FFE5F0', color: '#9F2358', padding: 12, borderRadius: 12, fontFamily: 'Inter', fontSize: 12 },
});
