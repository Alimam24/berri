// The card that shows a sticker the child has just found.
import { useEffect, useRef } from 'react';
import { Animated, StyleSheet, View } from 'react-native';
import AppText from '../components/AppText';
import { colors } from '../theme';
import Sticker, { STICKER_NAME } from './Sticker';
import { buzz, play } from './sound';
import { useReducedMotion } from './useReducedMotion';

export function NewSticker({ id }) {
  const reduced = useReducedMotion();
  const scale = useRef(new Animated.Value(0.4)).current;
  useEffect(() => {
    play('sticker');
    buzz('light');
  }, []);
  useEffect(() => {
    if (reduced) scale.setValue(1);
    else Animated.spring(scale, { toValue: 1, friction: 5, useNativeDriver: true }).start();
  }, [reduced]);
  return (
    <View style={styles.card} accessible accessibilityLiveRegion="polite" accessibilityLabel={`New sticker! ${STICKER_NAME[id] || 'Sticker'}`}>
      <Animated.View style={{ transform: [{ rotate: '-6deg' }, { scale }] }}>
        <Sticker id={id} size={84} />
      </Animated.View>
      <View style={{ flex: 1 }}>
        <AppText variant="label">New sticker!</AppText>
        <AppText variant="small" color={colors.inkMuted}>
          {STICKER_NAME[id] ? `“${STICKER_NAME[id]}” is in your book.` : 'It is in your book.'}
        </AppText>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', alignSelf: 'stretch', backgroundColor: colors.surface, borderRadius: 26, padding: 14, gap: 14 },
});
