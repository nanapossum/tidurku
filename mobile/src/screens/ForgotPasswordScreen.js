import { useState } from 'react';
import { View, Text, ScrollView, ImageBackground, Pressable, KeyboardAvoidingView, Platform } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { Ionicons } from '@expo/vector-icons';
import Button from '../components/Button';
import CustomInput from '../components/CustomInput';
import { api } from '../services/api';
import { COLORS } from '../theme/colors';

export default function ForgotPasswordScreen({ navigation, route }) {
  const { top, bottom } = useSafeAreaInsets();
  const [email, setEmail] = useState(route.params?.email || '');
  const [step, setStep] = useState('email');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const normalizedEmail = email.trim().toLowerCase();

  async function submit() {
    if (busy) return;
    setError('');
    setMessage('');
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalizedEmail)) {
      setError('Masukkan alamat email yang valid.');
      return;
    }
    if (step === 'reset') {
      if (!code.trim()) return setError('Masukkan kode reset dari email.');
      if (password.length < 8) return setError('Kata sandi minimal 8 karakter.');
      if (password !== confirmation) return setError('Konfirmasi kata sandi belum sama.');
    }
    setBusy(true);
    try {
      if (step === 'email') {
        await api('/api/auth/password/reset/request', { method: 'POST', body: { email: normalizedEmail } });
        setStep('reset');
        setMessage('Jika email terdaftar, kode reset akan dikirim. Periksa juga folder spam.');
      } else {
        await api('/api/auth/password/reset', { method: 'POST', body: { email: normalizedEmail, token: code.trim(), password } });
        setPassword('');
        setConfirmation('');
        setCode('');
        setStep('success');
      }
    } catch (caught) {
      setError([404, 405, 501].includes(caught.status)
        ? 'Fitur reset sandi belum tersedia di server. Silakan coba setelah layanan diperbarui.'
        : caught.message || 'Permintaan belum berhasil. Coba lagi.');
    } finally {
      setBusy(false);
    }
  }

  function changeStep(next) {
    setStep(next);
    setError('');
    setMessage('');
    setCode('');
    setPassword('');
    setConfirmation('');
  }

  return <KeyboardAvoidingView style={{ flex: 1, backgroundColor: 'white' }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
    <StatusBar style="light" />
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexGrow: 1, paddingBottom: bottom + 20 }}>
      <ImageBackground source={require('../../assets/design/auth.png')} resizeMode="stretch" style={{ paddingTop: top + 12, height: top + 255, alignItems: 'center' }}>
        <Pressable accessibilityLabel="Kembali" accessibilityRole="button" disabled={busy} hitSlop={12} onPress={() => navigation.goBack()} style={{ position: 'absolute', left: 24, top: top + 12 }}><Ionicons name="arrow-back" color="white" size={22} /></Pressable>
        <Text style={{ fontFamily: 'Nunito', color: 'white', fontSize: 19 }}>TidurKu</Text>
      </ImageBackground>
      <View style={{ borderTopLeftRadius: 32, borderTopRightRadius: 32, marginTop: -18, backgroundColor: 'white', padding: 24, gap: 14 }}>
        <View style={{ width: 48, height: 48, borderRadius: 16, backgroundColor: COLORS.surface, alignItems: 'center', justifyContent: 'center' }}><Ionicons name={step === 'success' ? 'checkmark-circle-outline' : 'lock-closed-outline'} size={26} color={COLORS.primary} /></View>
        <Text style={{ fontFamily: 'Nunito', fontSize: 26, color: COLORS.text }}>{step === 'email' ? 'Lupa kata sandi?' : step === 'reset' ? 'Buat kata sandi baru' : 'Kata sandi diperbarui'}</Text>
        <Text style={{ fontFamily: 'Inter', color: COLORS.muted, lineHeight: 21 }}>{step === 'email' ? 'Masukkan email akunmu untuk menerima kode reset.' : step === 'reset' ? 'Tempel kode dari email, lalu buat kata sandi baru.' : 'Kamu bisa masuk dengan kata sandi yang baru.'}</Text>
        {!!error && <Text accessibilityRole="alert" style={{ backgroundColor: '#FFE5F0', color: COLORS.danger, padding: 12, borderRadius: 12 }}>{error}</Text>}
        {!!message && <Text accessibilityRole="alert" style={{ backgroundColor: '#E7F7EF', color: '#237B69', padding: 12, borderRadius: 12 }}>{message}</Text>}
        {step !== 'success' ? <>
          <CustomInput label="Email" placeholder="nama@contoh.id" autoCapitalize="none" autoCorrect={false} keyboardType="email-address" value={email} onChangeText={setEmail} editable={!busy && step === 'email'} />
          {step === 'reset' && <>
            <CustomInput label="Kode reset" placeholder="Tempel kode dari email" autoCapitalize="none" autoCorrect={false} value={code} onChangeText={setCode} editable={!busy} />
            <CustomInput label="Kata sandi baru" placeholder="Minimal 8 karakter" secureTextEntry={!visible} autoCapitalize="none" autoCorrect={false} value={password} onChangeText={setPassword} editable={!busy} />
            <CustomInput label="Ulangi kata sandi baru" placeholder="Ulangi kata sandi" secureTextEntry={!visible} autoCapitalize="none" autoCorrect={false} value={confirmation} onChangeText={setConfirmation} editable={!busy} />
            <Pressable accessibilityRole="button" onPress={() => setVisible(value => !value)} style={{ flexDirection: 'row', gap: 8, paddingVertical: 8 }}><Ionicons name={visible ? 'eye-off-outline' : 'eye-outline'} size={18} color={COLORS.primary} /><Text style={{ color: COLORS.primary }}>{visible ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi'}</Text></Pressable>
          </>}
          <Button title={busy ? 'Memproses…' : step === 'email' ? 'Kirim kode reset' : 'Simpan kata sandi baru'} disabled={busy} onPress={submit} />
          <Button variant="outline" title={step === 'email' ? 'Sudah punya kode reset' : 'Ubah email / kirim ulang kode'} disabled={busy} onPress={() => changeStep(step === 'email' ? 'reset' : 'email')} />
        </> : <Button title="Kembali masuk" onPress={() => navigation.navigate('Login')} />}
      </View>
    </ScrollView>
  </KeyboardAvoidingView>;
}
