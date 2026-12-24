// Child · Pick a fruit friend. Kept on this device only.
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { AppText, Button, Screen, TopBar } from '../../../src/components';
import { colors } from '../../../src/theme';
import { useLayout } from '../../../src/useLayout';
import Avatar, { FRUITS, FRUIT_NAME } from '../../../src/play/Avatar';
import SoundButton from '../../../src/play/SoundButton';
import { buzz, play } from '../../../src/play/sound';
import { prefs } from '../../../src/storage';

export default function PickFriend() {
  const { childId } = useLocalSearchParams();
  const { isLandscape } = useLayout();
  const [fruit, setFruit] = useState(null);
  useEffect(() => {
    prefs.avatar(childId).then((saved) => setFruit((now) => now || saved));
  }, [childId]);

  const choose = async () => {
    await prefs.setAvatar(childId, fruit);
    router.back();
  };

  return (
    <Screen zone="play" scroll wide={isLandscape} hills={!isLandscape}>
      <TopBar onExit={() => router.back()} right={<SoundButton />} />
      <AppText variant="display" center>Pick your fruit friend</AppText>
      <AppText variant="small" color={colors.inkMuted} center style={{ marginTop: 6 }}>You can change it any time.</AppText>
      <View style={styles.grid} accessibilityRole="radiogroup">
        {FRUITS.map((f) => (
          <Pressable
            key={f}
            onPress={() => { play('pop'); buzz('select'); setFruit(f); }}
            accessibilityRole="radio"
            accessibilityLabel={FRUIT_NAME[f]}
            accessibilityState={{ checked: f === fruit }}
            style={[styles.card, f === fruit && { borderColor: colors.primary }]}
          >
            <Avatar fruit={f} size={88} />
            <AppText variant="label" style={{ marginTop: 6 }}>{FRUIT_NAME[f]}</AppText>
          </Pressable>
        ))}
      </View>
      <View style={{ flex: 1, minHeight: 20 }} />
      <Button title="That’s me!" icon="check" disabled={!fruit} onPress={choose} style={{ marginBottom: 16 }} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: 14, marginTop: 24 },
  card: { width: 148, alignItems: 'center', padding: 12, borderRadius: 26, borderWidth: 3, borderColor: 'transparent', backgroundColor: colors.surface },
});
