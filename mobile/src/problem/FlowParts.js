// Pieces used by the Path 2 flow screen: intro collage, processing animation, confetti, badges.
import { useEffect, useRef } from 'react';
import { Animated, Easing, StyleSheet, View } from 'react-native';
import { MaterialCommunityIcons } from '@expo/vector-icons';
import { DrawingPreview } from './DrawingCanvas';
import { colors } from '../theme';

const line = (x1, y1, x2, y2, n = 12) =>
  Array.from({ length: n + 1 }, (_, i) => [x1 + ((x2 - x1) * i) / n, y1 + ((y2 - y1) * i) / n]);
const arc = (cx, cy, r, from, to, n = 18) =>
  Array.from({ length: n + 1 }, (_, i) => {
    const a = from + ((to - from) * i) / n;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  });

// Three example solutions for the intro screen.
export const EXAMPLES = [
  { scene: 'river', strokes: [line(128, 160, 272, 160), line(128, 174, 272, 174), line(160, 160, 160, 174, 2), line(200, 160, 200, 174, 2), line(240, 160, 240, 174, 2)] },
  { scene: 'kite', strokes: [line(244, 232, 262, 120), line(268, 232, 286, 120), ...[210, 185, 160, 135].map((y) => {
    const left = 244 + ((232 - y) * 18) / 112; // x of the left rail at this height
    return line(left, y, left + 24, y, 3);
  })] },
  { scene: 'rain', strokes: [arc(205, 200, 55, Math.PI, 2 * Math.PI), line(150, 200, 260, 200), line(205, 200, 205, 238, 4)] },
];

export function ExampleCollage({ width }) {
  const small = (width - 16) / 2;
  return (
    <View style={{ width, alignSelf: 'center' }}>
      <View style={{ transform: [{ rotate: '-2deg' }] }}>
        <DrawingPreview {...EXAMPLES[0]} width={width} />
      </View>
      <View style={{ flexDirection: 'row', gap: 16, marginTop: 12 }}>
        <View style={{ transform: [{ rotate: '2deg' }] }}>
          <DrawingPreview {...EXAMPLES[1]} width={small} />
        </View>
        <View style={{ transform: [{ rotate: '-1deg' }] }}>
          <DrawingPreview {...EXAMPLES[2]} width={small} />
        </View>
      </View>
    </View>
  );
}

// A magnifying glass gliding gently over the child's drawing (no flashing).
export function Magnifier({ travel }) {
  const x = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const anim = Animated.loop(
      Animated.sequence([
        Animated.timing(x, { toValue: 1, duration: 1800, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
        Animated.timing(x, { toValue: 0, duration: 1800, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
      ])
    );
    anim.start();
    return () => anim.stop();
  }, []);
  const translateX = x.interpolate({ inputRange: [0, 1], outputRange: [travel * 0.1, travel * 0.75] });
  const translateY = x.interpolate({ inputRange: [0, 0.5, 1], outputRange: [10, -14, 10] });
  return (
    <Animated.View pointerEvents="none" style={[styles.magnifier, { transform: [{ translateX }, { translateY }] }]}>
      <MaterialCommunityIcons name="magnify" size={64} color={colors.primary} />
    </Animated.View>
  );
}

export function PulsingDots() {
  const vals = [useRef(new Animated.Value(0.3)).current, useRef(new Animated.Value(0.3)).current, useRef(new Animated.Value(0.3)).current];
  useEffect(() => {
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
  }, []);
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
  const scale = useRef(new Animated.Value(0.4)).current;
  useEffect(() => {
    Animated.spring(scale, { toValue: 1, friction: 5, useNativeDriver: true }).start();
  }, [icon]);
  return (
    <Animated.View style={[styles.badge, { width: size, height: size, borderRadius: size / 2, transform: [{ scale }] }]}>
      <MaterialCommunityIcons name={icon} size={size * 0.5} color={colors.primary} />
    </Animated.View>
  );
}

// Gentle confetti in brand colours. Plays once (about 1.5 s), then nothing moves.
export function Confetti({ width }) {
  const pieces = useRef(
    Array.from({ length: 22 }, (_, i) => ({
      x: (i * 97) % Math.max(width, 1),
      delay: (i % 6) * 60,
      color: [colors.primary, colors.blush200, colors.primaryDark, colors.secondary][i % 4],
      v: new Animated.Value(0),
    }))
  ).current;
  useEffect(() => {
    Animated.parallel(
      pieces.map((p) => Animated.timing(p.v, { toValue: 1, duration: 1300, delay: p.delay, easing: Easing.out(Easing.quad), useNativeDriver: true }))
    ).start();
  }, []);
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill}>
      {pieces.map((p, i) => (
        <Animated.View
          key={i}
          style={[
            styles.piece,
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
});
