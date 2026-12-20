// Parent · Log in and Create account share this form.
import { useRef, useState } from 'react';
import { Pressable, StyleSheet, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from './api';
import { finishLogin } from './auth';
import { AppText, Button, Logo, Screen, TopBar } from './components';
import { colors, fonts } from './theme';

const MIN_PASSWORD = 8;

const TEXT = {
  login: {
    title: 'Log in',
    intro: 'Welcome back! Log in to see your children.',
    button: 'Log in',
    switchQuestion: 'New to Berri?',
    switchLabel: 'Create an account',
    switchTo: '/signup',
  },
  signup: {
    title: 'Create an account',
    intro: 'For grown-ups. Your account keeps your children’s progress private to you.',
    button: 'Create account',
    switchQuestion: 'Already have an account?',
    switchLabel: 'Log in',
    switchTo: '/login',
  },
};

export default function AuthForm({ mode }) {
  const t = TEXT[mode];
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const passwordRef = useRef(null);

  const edit = (setter) => (value) => {
    setter(value);
    setMessage('');
  };

  const submit = async () => {
    const cleanEmail = email.trim();
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setMessage('Please write your email address.');
      return;
    }
    if (!password) {
      setMessage('Please write your password.');
      return;
    }
    if (mode === 'signup' && password.length < MIN_PASSWORD) {
      setMessage(`Your password needs at least ${MIN_PASSWORD} characters.`);
      return;
    }
    setBusy(true);
    setMessage('');
    try {
      const result = mode === 'signup' ? await api.signup(cleanEmail, password) : await api.login(cleanEmail, password);
      await finishLogin(result);
    } catch (e) {
      setMessage(e.offline ? 'No connection. Check the Wi-Fi and try again.' : e.message);
      setBusy(false);
    }
  };

  return (
    <Screen scroll keyboard>
      <TopBar onExit={() => (router.canGoBack() ? router.back() : router.replace('/'))} exitIcon="arrow-left" exitLabel="Back" />
      <View style={{ alignItems: 'center', marginBottom: 16 }}>
        <Logo size={72} />
      </View>
      <AppText variant="display">{t.title}</AppText>
      <AppText variant="body" color={colors.inkMuted} style={{ marginTop: 8 }}>
        {t.intro}
      </AppText>

      <AppText variant="label" style={styles.label}>
        Email
      </AppText>
      <TextInput
        value={email}
        onChangeText={edit(setEmail)}
        placeholder="name@example.com"
        placeholderTextColor={colors.inkMuted}
        keyboardType="email-address"
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="email"
        textContentType={mode === 'signup' ? 'emailAddress' : 'username'}
        returnKeyType="next"
        onSubmitEditing={() => passwordRef.current && passwordRef.current.focus()}
        submitBehavior="submit"
        maxLength={254}
        accessibilityLabel="Email"
        style={styles.input}
      />

      <AppText variant="label" style={styles.label}>
        Password
      </AppText>
      <View>
        <TextInput
          ref={passwordRef}
          value={password}
          onChangeText={edit(setPassword)}
          placeholder={mode === 'signup' ? `At least ${MIN_PASSWORD} characters` : 'Your password'}
          placeholderTextColor={colors.inkMuted}
          secureTextEntry={!showPassword}
          autoCapitalize="none"
          autoCorrect={false}
          autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
          textContentType={mode === 'signup' ? 'newPassword' : 'password'}
          returnKeyType="done"
          onSubmitEditing={submit}
          maxLength={200}
          accessibilityLabel="Password"
          style={[styles.input, { paddingRight: 60 }]}
        />
        <Pressable
          onPress={() => setShowPassword((s) => !s)}
          accessibilityRole="button"
          accessibilityLabel={showPassword ? 'Hide password' : 'Show password'}
          hitSlop={6}
          style={styles.eye}
        >
          <Feather name={showPassword ? 'eye-off' : 'eye'} size={24} color={colors.primaryDark} />
        </Pressable>
      </View>

      {message ? (
        <View style={styles.message} accessibilityLiveRegion="polite">
          <Feather name="alert-circle" size={18} color={colors.primaryDark} style={{ marginTop: 3, marginRight: 8 }} />
          <AppText variant="small" color={colors.primaryDark} style={{ flex: 1 }}>
            {message}
          </AppText>
        </View>
      ) : null}

      <View style={{ marginTop: 28 }}>
        <Button title={t.button} icon={mode === 'signup' ? 'user-plus' : 'log-in'} onPress={submit} loading={busy} />
      </View>
      <View style={styles.switchRow}>
        <AppText variant="small" color={colors.inkMuted}>
          {t.switchQuestion}
        </AppText>
        <Button title={t.switchLabel} variant="text" onPress={() => router.replace(t.switchTo)} style={{ alignSelf: 'center' }} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  label: { marginTop: 24, marginBottom: 8 },
  input: {
    backgroundColor: colors.surface,
    borderWidth: 2,
    borderColor: colors.ink400,
    borderRadius: 18,
    minHeight: 56,
    paddingHorizontal: 16,
    fontFamily: fonts.regular,
    fontSize: 20,
    color: colors.ink,
  },
  eye: { position: 'absolute', right: 4, top: 4, width: 48, height: 48, alignItems: 'center', justifyContent: 'center' },
  message: { flexDirection: 'row', marginTop: 12 },
  switchRow: { alignItems: 'center', marginTop: 16 },
});
