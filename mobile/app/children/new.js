// Parent · Add a child
import { useRef, useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../src/api';
import { AppText, Button, Screen, TopBar } from '../../src/components';
import { colors, fonts } from '../../src/theme';

export default function AddChild() {
  const { setup } = useLocalSearchParams();
  const nameInput = useRef(null);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const save = async () => {
    if (busy) return;
    if (!name.trim()) {
      setMessage('Please write a name or nickname.');
      nameInput.current?.focus();
      return;
    }
    setBusy(true);
    setMessage('');
    try {
      const child = await api.createChild(name.trim());
      router.replace(`/child/${child.id}`);
    } catch (e) {
      setMessage(e.offline ? 'No connection. Check the Wi-Fi and try again.' : e.message);
      setBusy(false);
    }
  };

  return (
    <Screen scroll keyboard>
      <TopBar onExit={setup ? undefined : () => router.back()} exitIcon="arrow-left" exitLabel="Back" />
      <AppText variant="display">Add a child</AppText>
      <AppText variant="body" color={colors.inkMuted} style={{ marginTop: 8 }}>
        A first name or nickname is enough. We don’t ask for surnames.
      </AppText>
      <AppText variant="label" style={{ marginTop: 28, marginBottom: 8 }}>
        Name or nickname
      </AppText>
      <TextInput
        ref={nameInput}
        value={name}
        onChangeText={(t) => {
          setName(t);
          setMessage('');
        }}
        placeholder="For example: Yara"
        placeholderTextColor={colors.inkMuted}
        maxLength={30}
        autoFocus
        returnKeyType="done"
        onSubmitEditing={save}
        accessibilityLabel="Name or nickname"
        aria-describedby={message ? 'child-name-error' : undefined}
        style={styles.input}
      />
      {message ? (
        <AppText nativeID="child-name-error" accessibilityLiveRegion="polite" variant="small"
          color={colors.primaryDark} style={{ marginTop: 8 }}>
          {message}
        </AppText>
      ) : null}
      <View style={{ marginTop: 28 }}>
        <Button title="Create child profile" icon="check" onPress={save} loading={busy} />
        {setup ? <Button title="Set up later" variant="text" disabled={busy}
          onPress={() => router.replace('/children')} /> : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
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
});
