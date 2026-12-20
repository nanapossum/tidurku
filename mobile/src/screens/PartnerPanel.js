import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';
import { useSleep } from '../context/SleepContext';
import { api } from '../services/api';
import { EnvironmentReadiness, PartnerInsightSections } from './WellbeingScreen';
import { COLORS } from '../theme/colors';
import { Ionicons } from '@expo/vector-icons';

const card = { backgroundColor: '#FFFFFF', borderRadius: 18, padding: 18, gap: 10 };
const title = { fontFamily: 'Nunito', fontSize: 18, color: COLORS.text };
const detail = { fontFamily: 'Inter', fontSize: 12, lineHeight: 18, color: COLORS.muted };

export default function PartnerPanel() {
  const { token } = useSleep();
  const [personal, setPersonal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try { setPersonal(await api('/api/wellbeing', { token })); }
    catch (caught) { setError(caught.message); }
    finally { setLoading(false); }
  }, [token]);
  useEffect(() => { refresh(); }, [refresh]);

  const weather = personal?.weatherRisk;
  const risk = weather?.data;
  return <>
    <Text style={{ color: '#F2EAFF', fontFamily: 'Inter', fontSize: 13 }}>Insight dari aplikasi partner untuk tidurmu.</Text>
    {loading && <ActivityIndicator color="#FFFFFF" />}
    {!!error && <Text accessibilityRole="alert" style={{ color: COLORS.danger, backgroundColor: '#FFE5F0', padding: 12, borderRadius: 12 }}>{error}</Text>}
    <View style={card}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}><View style={{ width: 36, height: 36, borderRadius: 12, backgroundColor: '#E2F5FF', alignItems: 'center', justifyContent: 'center' }}><Ionicons name="cloud-outline" size={20} color="#235579" /></View><Text style={[title, { flex: 1 }]}>Lingkungan tidur · Healthify</Text></View>
      {weather?.status === 'ok' && risk ? <>
        <View style={{ flexDirection: 'row', gap: 9 }}>
          <View style={{ flex: 1, borderRadius: 13, padding: 12, backgroundColor: '#E2F5FF', gap: 4 }}><Ionicons name="rainy-outline" size={20} color="#235579" /><Text style={{ fontFamily: 'Nunito', fontSize: 22, color: '#235579' }}>{risk.rainyDays ?? '—'} hari</Text><Text style={detail}>Hujan</Text></View>
          <View style={{ flex: 1, borderRadius: 13, padding: 12, backgroundColor: COLORS.surface, gap: 4 }}><Ionicons name="water-outline" size={20} color={COLORS.primary} /><Text style={{ fontFamily: 'Nunito', fontSize: 22, color: COLORS.primary }}>{risk.humidDays ?? '—'} hari</Text><Text style={detail}>Lembap</Text></View>
        </View>
        <View style={{ borderRadius: 12, padding: 12, backgroundColor: risk.riskLevel === 'tinggi' ? '#FFF1F5' : COLORS.surface, flexDirection: 'row', alignItems: 'center', gap: 8 }}><Ionicons name="alert-circle-outline" size={20} color={risk.riskLevel === 'tinggi' ? '#9F2358' : COLORS.primary} /><Text style={[detail, { flex: 1 }]}>Risiko lokasi: <Text style={{ fontFamily: 'Nunito', color: risk.riskLevel === 'tinggi' ? '#9F2358' : COLORS.primary }}>{risk.riskLevel ?? '—'} · skor {risk.riskScore ?? '—'}</Text></Text></View>
        <Text style={detail}>Prakiraan luar bisa berbeda dari kondisi kamar.</Text>
      </> : <Text style={detail}>{weather?.status === 'missing_location' ? 'Atur lokasi di Koneksi aplikasi untuk melihat prakiraan.' : 'Prakiraan lingkungan belum tersedia.'}</Text>}
      {personal ? <EnvironmentReadiness readinessData={personal.healthify?.readiness || {}} /> : null}
    </View>
    <PartnerInsightSections personal={personal || {}} onRefresh={refresh} refreshing={loading} />
  </>;
}
