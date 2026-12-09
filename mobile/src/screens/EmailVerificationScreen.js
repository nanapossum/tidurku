import { useState } from 'react';
import { Text, View } from 'react-native';
import Screen from '../components/Screen';
import Button from '../components/Button';
import CustomInput from '../components/CustomInput';
import { useSleep } from '../context/SleepContext';
import { COLORS } from '../theme/colors';

export default function EmailVerificationScreen({ navigation }) {
  const { account, requestEmailVerification, verifyEmail } = useSleep();
  const [token, setToken] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');

  async function run(key, action) {
    setBusy(key);
    setError('');
    setMessage('');
    try {
      const result = await action();
      if (result?.message) setMessage(result.message);
    } catch (caught) {
      setError(caught.message);
    } finally {
      setBusy('');
    }
  }

  return <Screen title="Verifikasi email" subtitle="Status email akun TidurKu" onBack={() => navigation.goBack()}>
    <View style={{ backgroundColor: 'white', borderRadius: 18, padding: 18, gap: 10 }}>
      <Text style={{ fontFamily: 'Nunito', fontSize: 18, color: COLORS.text }}>
        {account.emailVerified ? 'Email sudah terverifikasi' : 'Email belum terverifikasi'}
      </Text>
      <Text style={{ color: COLORS.muted, fontFamily: 'Inter', lineHeight: 20 }}>
        {account.emailVerified
          ? 'TidurKu boleh mengirim email_verified: true ke aplikasi partner saat kamu menautkan akun.'
          : 'Kamu tetap bisa memakai TidurKu. Verifikasi email diperlukan agar penyambungan otomatis ke Teduh/Healthify aman.'}
      </Text>
      {!!message && <Text accessibilityRole="alert" style={{ backgroundColor: '#E7F7EF', color: '#237B69', padding: 12, borderRadius: 12 }}>{message}</Text>}
      {!!error && <Text accessibilityRole="alert" style={{ backgroundColor: '#FFE5F0', color: COLORS.danger, padding: 12, borderRadius: 12 }}>{error}</Text>}
      {!account.emailVerified && <Button
        title={busy === 'request' ? 'Memproses…' : 'Kirim tautan verifikasi'}
        onPress={() => run('request', requestEmailVerification)}
        disabled={Boolean(busy)}
      />}
    </View>

    {!account.emailVerified && <View style={{ backgroundColor: 'white', borderRadius: 18, padding: 18, gap: 12 }}>
      <Text style={{ fontFamily: 'Nunito', fontSize: 17, color: COLORS.text }}>Punya kode verifikasi?</Text>
      <Text style={{ color: COLORS.muted, fontFamily: 'Inter', lineHeight: 19 }}>
        Di mode pengembangan, tautan dan token juga tercetak di log server. Tempel token di bawah bila kamu tidak membuka tautan email.
      </Text>
      <CustomInput
        label="Token verifikasi"
        placeholder="Tempel token dari email"
        autoCapitalize="none"
        autoCorrect={false}
        value={token}
        onChangeText={setToken}
      />
      <Button
        title={busy === 'verify' ? 'Memverifikasi…' : 'Verifikasi email'}
        variant="outline"
        disabled={Boolean(busy) || !token.trim()}
        onPress={() => run('verify', () => verifyEmail(token))}
      />
    </View>}
  </Screen>;
}
