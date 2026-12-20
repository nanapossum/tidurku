import { useState } from 'react';
import { Text, View } from 'react-native';
import Screen from '../components/Screen';
import Button from '../components/Button';
import CustomInput from '../components/CustomInput';
import { useSleep } from '../context/SleepContext';
import { FEDERATION_DATA_NOTE, PARTNER_LABELS } from '../services/federation';
import { COLORS } from '../theme/colors';

const PROVIDERS = ['teduh', 'healthify'];

function ProviderCard({
  provider,
  account,
  partnerSessions,
  busy,
  onConsent,
  onOpen,
  onUnlink,
  compact = false,
  expanded = false,
}) {
  const label = PARTNER_LABELS[provider];
  const consentActive = account.federationConsents.includes(provider);
  const inbound = account.federationLinks.find(link => link.issuer === provider);
  const partner = partnerSessions[provider];

  return <View style={compact ? { gap: 10 } : { backgroundColor: 'white', borderRadius: 18, padding: 18, gap: 10 }}>
    {!compact && <Text style={{ fontFamily: 'Nunito', fontSize: 16, color: COLORS.text }}>Akun bersama · {label}</Text>}
    {!compact || !consentActive ? <>
    <Text style={{ color: COLORS.muted, fontFamily: 'Inter', lineHeight: 19 }}>
      {compact ? `Izinkan akun TidurKu dipakai untuk masuk ke ${label}.` : `TidurKu akan membuat token jaminan EdDSA berumur 120 detik agar kamu masuk ke ${label} tanpa mengetik email dan kata sandi lagi.`}
    </Text>
    </> : null}
    {!compact ? <Text style={{ backgroundColor: COLORS.surface, color: COLORS.text, borderRadius: 12, padding: 12, fontFamily: 'Inter', fontSize: 12, lineHeight: 18 }}>
      {FEDERATION_DATA_NOTE}
    </Text> : null}
    {inbound && (!compact || expanded) ? <Text style={{ color: '#237B69', fontFamily: 'Nunito' }}>Tautan akun {label} aktif.</Text> : null}
    {partner?.connected && (!compact || expanded) ? <Text style={{ color: '#237B69', fontFamily: 'Nunito' }}>
      Sesi {label} aktif sampai {new Date(partner.expiresAt).toLocaleTimeString()}.
    </Text> : null}

    {!consentActive ? <Button
      title={busy === `consent-${provider}` ? 'Menyimpan…' : `Tautkan ke ${label}`}
      disabled={Boolean(busy)}
      onPress={() => onConsent(provider)}
    /> : <>
      <Button
        title={busy === `open-${provider}` ? `Membuka ${label}…` : `Buka ${label}`}
        variant="outline"
        disabled={Boolean(busy)}
        onPress={() => onOpen(provider)}
      />
      {(!compact || expanded) && <Button
        title={busy === `unlink-${provider}` ? 'Memutuskan…' : 'Putuskan Tautan'}
        variant="danger"
        disabled={Boolean(busy)}
        onPress={() => onUnlink(provider)}
      />}
    </>}
  </View>;
}

export function FederationContent({ navigation, provider: selectedProvider, expanded = false }) {
  const {
    account,
    partnerSessions,
    grantFederationConsent,
    unlinkFederation,
    openPartner,
  } = useSleep();
  const [busy, setBusy] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [passwordProvider, setPasswordProvider] = useState('');
  const [password, setPassword] = useState('');

  function resetFeedback() {
    setMessage('');
    setError('');
  }

  async function run(key, action) {
    setBusy(key);
    resetFeedback();
    try {
      await action();
    } catch (caught) {
      setError(caught.message);
    } finally {
      setBusy('');
    }
  }

  async function attemptOpen(provider, suppliedPassword) {
    try {
      const session = await openPartner(provider, suppliedPassword);
      setPasswordProvider('');
      setPassword('');
      setMessage(`Token masuk ${PARTNER_LABELS[provider]} berhasil diperoleh dan berlaku sampai ${new Date(session.expiresAt).toLocaleTimeString()}. TidurKu tetap berjalan normal.`);
    } catch (caught) {
      if (caught.code === 'LINK_REQUIRES_PASSWORD') {
        setPasswordProvider(provider);
        setError(`Akun ${PARTNER_LABELS[provider]} memakai email yang sama. Masukkan kata sandi akun ${PARTNER_LABELS[provider]} sekali untuk menyambungkan.`);
        return;
      }
      setError(caught.message || `Federasi ke ${PARTNER_LABELS[provider]} gagal. Kamu tetap bisa memakai TidurKu.`);
    }
  }

  return <>
    {!selectedProvider ? <View style={{ backgroundColor: 'white', borderRadius: 18, padding: 18, gap: 8 }}>
      <Text style={{ fontFamily: 'Nunito', fontSize: 18, color: COLORS.text }}>Satu akun, tiga aplikasi</Text>
      <Text style={{ color: COLORS.muted, fontFamily: 'Inter', lineHeight: 20 }}>
        Persetujuan di bawah bersifat eksplisit. Tanpa persetujuanmu, TidurKu tidak menerbitkan token jaminan ke aplikasi mana pun.
      </Text>
      <Text style={{ color: account.emailVerified ? '#237B69' : COLORS.danger, fontFamily: 'Nunito' }}>
        Email {account.emailVerified ? 'sudah terverifikasi' : 'belum terverifikasi'}.
      </Text>
      {!account.emailVerified ? <Button title="Verifikasi email dulu" variant="outline" onPress={() => navigation.navigate('EmailVerification')} /> : null}
    </View> : null}

    {!!message && <Text accessibilityRole="alert" style={{ backgroundColor: '#E7F7EF', color: '#237B69', padding: 12, borderRadius: 12 }}>{message}</Text>}
    {!!error && <Text accessibilityRole="alert" style={{ backgroundColor: '#FFE5F0', color: COLORS.danger, padding: 12, borderRadius: 12 }}>{error}</Text>}

    {(selectedProvider ? [selectedProvider] : PROVIDERS).map(provider => <ProviderCard
      key={provider}
      provider={provider}
      account={account}
      partnerSessions={partnerSessions}
      busy={busy}
      compact={Boolean(selectedProvider)}
      expanded={expanded}
      onConsent={target => run(`consent-${target}`, async () => {
        await grantFederationConsent(target);
        setMessage(`Persetujuan "Tautkan ke ${PARTNER_LABELS[target]}" tersimpan.`);
      })}
      onOpen={target => {
        setBusy(`open-${target}`);
        resetFeedback();
        attemptOpen(target).finally(() => setBusy(''));
      }}
      onUnlink={target => run(`unlink-${target}`, async () => {
        await unlinkFederation(target);
        setMessage(`Tautan dan persetujuan ${PARTNER_LABELS[target]} sudah diputuskan.`);
      })}
    />)}

    {!!passwordProvider && <View style={{ backgroundColor: 'white', borderRadius: 18, padding: 18, gap: 12 }}>
      <Text style={{ fontFamily: 'Nunito', fontSize: 17, color: COLORS.text }}>Kata sandi {PARTNER_LABELS[passwordProvider]}</Text>
      <Text style={{ color: COLORS.muted, fontFamily: 'Inter', lineHeight: 19 }}>
        Kata sandi hanya dipakai sekali untuk menyambungkan akun yang sudah ada di {PARTNER_LABELS[passwordProvider]}. Kata sandi tidak disimpan TidurKu.
      </Text>
      <CustomInput
        label="Kata sandi akun partner"
        placeholder="Masukkan kata sandi"
        secureTextEntry
        autoCapitalize="none"
        value={password}
        onChangeText={setPassword}
      />
      <Button
        title={busy === `password-${passwordProvider}` ? 'Menyambungkan…' : 'Sambungkan sekali'}
        disabled={Boolean(busy) || !password}
        onPress={() => {
          const target = passwordProvider;
          setBusy(`password-${target}`);
          resetFeedback();
          attemptOpen(target, password).finally(() => setBusy(''));
        }}
      />
    </View>}
  </>;
}

export default function FederationScreen({ navigation }) {
  return <Screen title="Koneksi aplikasi" subtitle="Teduh · Healthify" onBack={() => navigation.goBack()}>
    <FederationContent navigation={navigation} />
  </Screen>;
}
