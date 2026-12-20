import { useState } from 'react';
import { Text, View } from 'react-native';
import Screen from '../components/Screen';
import Button from '../components/Button';
import CustomInput from '../components/CustomInput';
import { useSleep } from '../context/SleepContext';
import { COLORS } from '../theme/colors';

export default function SetPasswordScreen({ navigation }) {
  const { account, setPassword: saveLocalPassword } = useSleep();
  const [currentPassword, setCurrentPassword] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError('');
    setMessage('');
    if (password.length < 8) {
      setError('Kata sandi minimal 8 karakter.');
      return;
    }
    if (password !== confirmation) {
      setError('Konfirmasi kata sandi belum sama.');
      return;
    }
    setBusy(true);
    try {
      const result = await saveLocalPassword({ password, currentPassword });
      setMessage(result.message || 'Kata sandi berhasil diperbarui.');
      setCurrentPassword('');
      setPassword('');
      setConfirmation('');
    } catch (caught) {
      setError(caught.message);
    } finally {
      setBusy(false);
    }
  }

  return <Screen title={account.hasPassword ? 'Ubah Kata Sandi' : 'Atur Kata Sandi'} subtitle="Kata sandi lokal TidurKu" onBack={() => navigation.goBack()}>
    <View style={{ backgroundColor: 'white', borderRadius: 18, padding: 18, gap: 12 }}>
      <Text style={{ color: COLORS.muted, fontFamily: 'Inter', lineHeight: 20 }}>
        {account.hasPassword
          ? 'Masukkan kata sandi saat ini lalu kata sandi baru. Kata sandi tidak pernah dikirim ke Teduh atau Healthify.'
          : 'Akunmu lahir lewat federasi dan belum punya kata sandi lokal. Atur kata sandi agar kamu juga bisa masuk langsung ke TidurKu.'}
      </Text>
      {account.hasPassword ? <CustomInput
        label="Kata sandi saat ini"
        placeholder="Kata sandi saat ini"
        secureTextEntry
        autoCapitalize="none"
        value={currentPassword}
        onChangeText={setCurrentPassword}
      /> : null}
      <CustomInput
        label="Kata sandi baru"
        placeholder="Minimal 8 karakter"
        secureTextEntry
        autoCapitalize="none"
        value={password}
        onChangeText={setPassword}
      />
      <CustomInput
        label="Ulangi kata sandi baru"
        placeholder="Ulangi kata sandi"
        secureTextEntry
        autoCapitalize="none"
        value={confirmation}
        onChangeText={setConfirmation}
      />
      {!!message && <Text accessibilityRole="alert" style={{ backgroundColor: '#E7F7EF', color: '#237B69', padding: 12, borderRadius: 12 }}>{message}</Text>}
      {!!error && <Text accessibilityRole="alert" style={{ backgroundColor: '#FFE5F0', color: COLORS.danger, padding: 12, borderRadius: 12 }}>{error}</Text>}
      <Button title={busy ? 'Menyimpan…' : 'Simpan kata sandi'} disabled={busy} onPress={submit} />
    </View>
  </Screen>;
}
