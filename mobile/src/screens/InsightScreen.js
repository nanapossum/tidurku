import { useEffect, useState } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import Screen from '../components/Screen';
import Card from '../components/Card';
import TabBar from '../components/TabBar';
import { useSleep } from '../context/SleepContext';
import { api } from '../services/api';

const FACTORS = [['caffeine', 'Kafein', 'Pada sesi dengan kafein.'], ['screen', 'Waktu layar', 'Pada sesi dengan waktu layar lebih lama.'], ['temperature', 'Suhu malam', 'Sumber: Open-Meteo']];
export default function InsightScreen({ navigation }) {
  const { token } = useSleep();
  const [insight, setInsight] = useState(null), [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    api('/api/insights/environment', { token }).then(value => { if (active) setInsight(value); }).catch(reason => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [token]);
  return <View style={{ flex: 1 }}><Screen title="Wawasan tidur" onBack={navigation.goBack} tabs>
    {error ? <Card title="Wawasan belum dapat dimuat" subtitle={error}/> : !insight ? <Card title="Memuat wawasan…"/> : <>
      <Text style={styles.subtitle}>Ringkasan dari {insight.sampleSize} sesi dengan catatan faktor.</Text>
      <View style={styles.hero}>
        <Image source={require('../../assets/design/planet.png')} style={styles.planet} resizeMode="contain"/>
        <Text style={styles.heroLabel}>FAKTOR YANG TERCATAT</Text>
        <Text style={styles.heroValue}>{insight.sampleSize} sesi</Text>
        <Text style={styles.heroDetail}>Sampel yang dianalisis</Text>
      </View>
      {!insight.available && <Card title="Data belum cukup" subtitle={`Tambahkan catatan tidur sampai terkumpul ${insight.minRequired} sesi untuk melihat kecenderungan.`}/>}
      <View style={{ gap: 10 }}>{FACTORS.map(([key, title, detail]) => {
        const finding = insight.findings?.find(item => item.factor === key);
        return <View key={key} style={styles.factor}>
          <View style={styles.stat}><Text style={styles.statValue}>{key === 'temperature' ? '°C' : key === 'caffeine' ? 'K' : 'L'}</Text><Text style={styles.statLabel}>{key === 'temperature' ? 'suhu' : 'faktor'}</Text></View>
          <View style={{ flex: 1, gap: 3 }}><Text style={styles.factorTitle}>{title}</Text><Text style={styles.message}>{finding?.message || 'Belum tersedia cukup data.'}</Text><Text style={styles.detail}>{detail}</Text></View>
        </View>;
      })}</View>
      <View style={styles.explanation}><Text style={styles.explanationTitle}>Cara membaca hasil</Text><Text style={styles.explanationText}>{insight.disclaimer || 'Hasil menunjukkan kecenderungan dalam data.\nPola ini tidak membuktikan sebab-akibat.'}</Text></View>
    </>}
  </Screen><TabBar state={{ index: 1, routes: ['Catat', 'Dashboard', 'Profil'].map(name => ({ key: name, name })) }} navigation={{ navigate: name => navigation.navigate('Main', { screen: name }) }}/></View>;
}
const styles = StyleSheet.create({
  subtitle: { color: '#62536F', fontFamily: 'Inter', fontSize: 13, lineHeight: 19 },
  hero: { minHeight: 126, borderRadius: 24, backgroundColor: '#30185A', experimental_backgroundImage: 'linear-gradient(120deg, #1C103D 0%, #542184 68%, #6632BC 100%)', padding: 18, justifyContent: 'space-between', overflow: 'hidden' },
  planet: { position: 'absolute', right: 8, top: 10, width: 125, height: 105 },
  heroLabel: { color: '#59DCE8', fontFamily: 'Nunito', fontSize: 11 }, heroValue: { color: '#FFFFFF', fontFamily: 'Nunito', fontSize: 32 }, heroDetail: { color: '#CDB6FF', fontFamily: 'Inter', fontSize: 13 },
  factor: { minHeight: 76, flexDirection: 'row', alignItems: 'center', gap: 14, borderRadius: 18, borderWidth: 1, borderColor: '#E7DDF1', backgroundColor: '#FFFFFF', padding: 9 },
  stat: { width: 72, minHeight: 58, borderRadius: 13, backgroundColor: '#6632BC', alignItems: 'center', justifyContent: 'center' }, statValue: { color: '#FFFFFF', fontFamily: 'Nunito', fontSize: 23 }, statLabel: { color: '#F2EAFF', fontFamily: 'Inter', fontSize: 10 },
  factorTitle: { color: '#25183C', fontFamily: 'Nunito', fontSize: 16 }, message: { color: '#443453', fontFamily: 'Inter', fontSize: 12, lineHeight: 16 }, detail: { color: '#62536F', fontFamily: 'Inter', fontSize: 11, lineHeight: 15 },
  explanation: { padding: 16, gap: 8, backgroundColor: '#E2F5FF', borderRadius: 18 }, explanationTitle: { color: '#235579', fontFamily: 'Nunito', fontSize: 15 }, explanationText: { color: '#235579', fontFamily: 'Inter', fontSize: 12, lineHeight: 18 },
});
