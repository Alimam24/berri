// Processing animation, confetti and badges for Path 2.
import { useEffect, useRef } from 'react';
import { Animated, Easing, StyleSheet, View } from 'react-native';
import { MaterialCommunityIcons } from '@expo/vector-icons';
import { colors } from '../theme';
import { useReducedMotion } from '../play/useReducedMotion';

// The Play tile uses a sample illustration outside the challenge catalog.
const line = (x1, y1, x2, y2, n = 12) =>
  Array.from({ length: n + 1 }, (_, i) => [x1 + ((x2 - x1) * i) / n, y1 + ((y2 - y1) * i) / n]);
export const EXAMPLE = {
  scene: 'example',
  strokes: [line(222, 224, 262, 84), line(246, 224, 286, 84), ...[204, 180, 156, 132, 108].map((y) => {
    const left = 222 + ((224 - y) * 40) / 140;
    return line(left, y, left + 24, y, 3);
  })],
};

// A magnifying glass gliding gently over the child's drawing (no flashing).
export function Magnifier({ travel }) {
  const reduced = useReducedMotion();
  const x = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (reduced) {
      x.setValue(0);
      return;
    }
    const anim = Animated.loop(
      Animated.sequence([
        Animated.timing(x, { toValue: 1, duration: 1800, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
        Animated.timing(x, { toValue: 0, duration: 1800, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
      ])
    );
    anim.start();
    return () => anim.stop();
  }, [reduced, x]);
  const translateX = x.interpolate({ inputRange: [0, 1], outputRange: [travel * 0.1, travel * 0.75] });
  const translateY = x.interpolate({ inputRange: [0, 0.5, 1], outputRange: [10, -14, 10] });
  return (
    <Animated.View pointerEvents="none" style={[styles.magnifier, { transform: [{ translateX }, { translateY }] }]}>
      <MaterialCommunityIcons name="magnify" size={64} color={colors.primary} />
    </Animated.View>
  );
}

export function PulsingDots() {
  const reduced = useReducedMotion();
  const vals = [useRef(new Animated.Value(0.3)).current, useRef(new Animated.Value(0.3)).current, useRef(new Animated.Value(0.3)).current];
  useEffect(() => {
    if (reduced) {
      vals.forEach((value) => value.setValue(0.7));
      return;
    }
    const anim = Animated.loop(
      Animated.stagger(
        250,
        vals.map((v) =>
          Animated.sequence([
            Animated.timing(v, { toValue: 1, duration: 350, useNativeDriver: true }),
            Animated.timing(v, { toValue: 0.3, duration: 350, useNativeDriver: true }),
          ])
        )
      )
    );
    anim.start();
    return () => anim.stop();
  }, [reduced]);
  return (
    <View style={{ flexDirection: 'row', gap: 10, justifyContent: 'center', marginTop: 16 }}>
      {vals.map((v, i) => (
        <Animated.View key={i} style={[styles.dot, { opacity: v }]} />
      ))}
    </View>
  );
}

// Badge that pops in once.
export function PopBadge({ icon, size = 104 }) {
  const reduced = useReducedMotion();
  const scale = useRef(new Animated.Value(0.4)).current;
  useEffect(() => {
    if (reduced) {
      scale.setValue(1);
      return;
    }
    const animation = Animated.spring(scale, { toValue: 1, friction: 5, useNativeDriver: true });
    animation.start();
    return () => animation.stop();
  }, [icon, reduced, scale]);
  return (
    <Animated.View style={[styles.badge, { width: size, height: size, borderRadius: size / 2, transform: [{ scale }] }]}>
      <MaterialCommunityIcons name={icon} size={size * 0.5} color={colors.primary} />
    </Animated.View>
  );
}

// Gentle confetti in brand colours. Plays once (about 1.5 s), then nothing moves.
export function Confetti({ width, subtle = false }) {
  const reduced = useReducedMotion();
  const pieces = useRef(
    Array.from({ length: subtle ? 10 : 22 }, (_, i) => ({
      x: (i * 97) % Math.max(width, 1),
      delay: (i % 6) * 60,
      color: [colors.primary, colors.blush200, subtle ? colors.gold : colors.primaryDark, colors.secondary][i % 4],
      v: new Animated.Value(0),
    }))
  ).current;
  useEffect(() => {
    if (reduced) return;
    const animation = Animated.parallel(
      pieces.map((p) => Animated.timing(p.v, { toValue: 1, duration: 1300, delay: p.delay, easing: Easing.out(Easing.quad), useNativeDriver: true }))
    );
    animation.start();
    return () => animation.stop();
  }, [pieces, reduced]);
  if (reduced) return null;
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill}>
      {pieces.map((p, i) => (
        <Animated.View
          key={i}
          style={[
            styles.piece,
            subtle && styles.smallPiece,
            {
              left: p.x,
              backgroundColor: p.color,
              opacity: p.v.interpolate({ inputRange: [0, 0.8, 1], outputRange: [1, 1, 0] }),
              transform: [
                { translateY: p.v.interpolate({ inputRange: [0, 1], outputRange: [-20, 320] }) },
                { rotate: p.v.interpolate({ inputRange: [0, 1], outputRange: ['0deg', `${(i % 2 ? 1 : -1) * 200}deg`] }) },
              ],
            },
          ]}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  magnifier: { position: 'absolute', top: '25%', left: 0 },
  dot: { width: 12, height: 12, borderRadius: 6, backgroundColor: colors.primary },
  badge: { backgroundColor: colors.secondary, alignItems: 'center', justifyContent: 'center', alignSelf: 'center' },
  piece: { position: 'absolute', top: 0, width: 10, height: 14, borderRadius: 3 },
  smallPiece: { width: 5, height: 8 },
});
