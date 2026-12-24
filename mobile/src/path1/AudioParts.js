// The Listen button and the Record controls, shared by the quiz and the stories.
import { ActivityIndicator, Pressable, StyleSheet, View } from 'react-native';
import { Feather } from '@expo/vector-icons';
import { AppText, Button } from '../components';
import { colors } from '../theme';

// part: 'story' or 'question'. Pressing it again stops the voice.
export function ListenButton({ audio, part, disabled }) {
  const mine = audio.part === part;
  const loading = mine && audio.state === 'buffering';
  const on = mine && !!audio.state;
  const off = disabled || audio.micBusy;
  const fg = off ? colors.inkMuted : on ? '#FFFFFF' : colors.primaryDark;
  const label = part === 'story' ? 'Listen to the story' : 'Listen to the question';
  return (
    <Pressable
      onPress={off ? undefined : () => audio.listen(part)}
      accessibilityRole="button"
      accessibilityLabel={on ? 'Stop reading' : label}
      accessibilityState={{ disabled: off, busy: loading }}
      style={({ pressed }) => [
        styles.pill, styles.listen,
        on && { backgroundColor: colors.primary },
        pressed && !off && { backgroundColor: on ? colors.primaryDark : colors.secondary },
        off && { borderColor: colors.disabled },
      ]}
    >
      {loading ? <ActivityIndicator size="small" color="#FFFFFF" /> : <Feather name={on ? 'square' : 'volume-2'} size={20} color={fg} />}
      <AppText variant="caption" color={fg}>{on ? 'Stop' : label}</AppText>
    </Pressable>
  );
}

export function RecordButton({ audio, title = 'Record my answer', disabled }) {
  return (
    <Pressable
      onPress={disabled ? undefined : audio.record}
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityState={{ disabled: !!disabled }}
      style={({ pressed }) => [styles.pill, { backgroundColor: pressed && !disabled ? colors.blush200 : colors.secondary }]}
    >
      <Feather name="mic" size={20} color={disabled ? colors.inkMuted : colors.primaryDark} />
      <AppText variant="caption" color={disabled ? colors.inkMuted : colors.primaryDark}>{title}</AppText>
    </Pressable>
  );
}

// Takes the answer box's place while the microphone is on.
export function RecordingPanel({ audio }) {
  if (audio.state === 'transcribing') {
    return (
      <View style={styles.panel} accessibilityLiveRegion="polite">
        <ActivityIndicator size="large" color={colors.primary} />
        <AppText variant="label" center style={{ marginTop: 12 }}>Writing down your words…</AppText>
        <Button title="Cancel" variant="text" onPress={audio.cancel} />
      </View>
    );
  }
  const recording = audio.state === 'recording';
  const time = Math.floor(audio.seconds / 60) + ':' + String(audio.seconds % 60).padStart(2, '0');
  return (
    <View style={styles.panel}>
      <View style={styles.micRing}>
        <View style={styles.mic}><Feather name="mic" size={34} color="#FFFFFF" /></View>
      </View>
      <View accessible accessibilityLiveRegion="polite" accessibilityLabel={recording ? 'Recording' : 'Getting ready'}>
        <AppText variant="label" style={{ marginTop: 10 }}>{recording ? 'Recording… ' + time : 'Getting ready…'}</AppText>
      </View>
      <View style={{ flexDirection: 'row', gap: 12, marginTop: 12, alignSelf: 'stretch' }}>
        <Button title="Cancel" variant="secondary" onPress={audio.cancel} style={{ flex: 1, paddingHorizontal: 12 }} />
        <Button title="Stop" icon="square" onPress={audio.finish} disabled={!recording} style={{ flex: 1, paddingHorizontal: 12 }} />
      </View>
    </View>
  );
}

// Said the same way to every child. Typing always still works.
const MESSAGES = {
  listen: ['The voice isn’t working right now', 'You can still read it yourself, or try again.'],
  silent: ['I couldn’t hear you', 'Try again a little closer to the device, or type your answer.'],
  denied: ['The microphone is off', 'You can type your answer. A grown-up can turn the microphone on in the settings.'],
  failed: ['That recording didn’t work', 'Try again, or type your answer.'],
};
export const audioMessage = (error) => (error ? MESSAGES[error] || MESSAGES.failed : null);

export function Notice({ title, children, icon = 'info' }) {
  return (
    <View style={styles.notice} accessibilityLiveRegion="polite">
      <Feather name={icon} size={22} color={colors.primaryDark} style={{ marginTop: 1 }} />
      <View style={{ flex: 1 }}>
        {title ? <AppText variant="label">{title}</AppText> : null}
        <AppText variant="small">{children}</AppText>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  pill: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', borderRadius: 999, paddingHorizontal: 16, minHeight: 48, gap: 8 },
  listen: { backgroundColor: colors.surface, borderWidth: 2, borderColor: colors.primary },
  panel: { backgroundColor: colors.surface, borderWidth: 2, borderColor: colors.primary, borderRadius: 20, padding: 16, alignItems: 'center', minHeight: 130, justifyContent: 'center' },
  micRing: { width: 104, height: 104, borderRadius: 52, backgroundColor: colors.secondary, alignItems: 'center', justifyContent: 'center' },
  mic: { width: 72, height: 72, borderRadius: 36, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  notice: { flexDirection: 'row', gap: 10, backgroundColor: colors.secondary, borderRadius: 18, padding: 14 },
});
