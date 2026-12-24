// Berri, the character: the "Gumdrop" design chosen on 23 December 2026.
// One soft raspberry, narrow at the top and wide at the bottom, with a leaf, small arms and feet.
// Rays appear above the leaf only while Berri thinks (pale) or has an idea (sunny).
// The logo in src/components/Logo.js is separate and does not change.
// mood: hello | read | think | idea | cheer | sleep
import { useEffect, useRef } from 'react';
import { Animated, Easing } from 'react-native';
import Svg, { Circle, Ellipse, G, Path } from 'react-native-svg';
import { colors } from '../theme';
import { useReducedMotion } from './useReducedMotion';

const CHEEK = '#F58BAA';
// The bumps sit around the edge only. Bumps across the front look like muscles.
const BUMPS = [
  [101.9, 88.5], [98.3, 101.0], [89.2, 110.5], [77.5, 115.3], [65.0, 115.7], [52.8, 111.7],
  [42.9, 102.9], [38.4, 91.4], [39.0, 78.4], [43.6, 66.6], [51.4, 56.3], [62.5, 49.3],
  [75.2, 48.6], [86.5, 54.5], [95.2, 64.5], [100.4, 76.1],
];
const BODY = 'M 102.3 82.0 L 102.5 85.6 L 102.5 89.2 L 102.0 92.7 L 101.1 96.1 L 99.9 99.3 L 98.2 102.4 L 96.2 105.2 L 93.8 107.8 L 91.1 110.1 L 88.1 112.0 L 84.8 113.7 L 81.3 115.0 L 77.6 115.9 L 73.8 116.5 L 70.0 116.7 L 66.2 116.5 L 62.4 115.9 L 58.7 115.0 L 55.2 113.7 L 51.9 112.0 L 48.9 110.1 L 46.2 107.8 L 43.8 105.2 L 41.8 102.4 L 40.1 99.3 L 38.9 96.1 L 38.0 92.7 L 37.5 89.2 L 37.5 85.6 L 37.7 82.0 L 38.4 78.4 L 39.4 74.8 L 40.7 71.3 L 42.2 67.9 L 44.0 64.7 L 46.1 61.6 L 48.3 58.8 L 50.7 56.2 L 53.2 53.9 L 55.8 52.0 L 58.6 50.3 L 61.4 49.0 L 64.2 48.1 L 67.1 47.5 L 70.0 47.3 L 72.9 47.5 L 75.8 48.1 L 78.6 49.0 L 81.4 50.3 L 84.2 52.0 L 86.8 53.9 L 89.3 56.2 L 91.7 58.8 L 93.9 61.6 L 96.0 64.7 L 97.8 67.9 L 99.3 71.3 L 100.6 74.8 L 101.6 78.4 Z';
const LEAF = 'M 70 47.5 Q 56.4 48.7 51.4 40 Q 61.3 36.3 66.9 42.5 Q 63.8 32.6 70 28.9 Q 76.2 32.6 73.1 42.5 Q 78.7 36.3 88.6 40 Q 83.6 48.7 70 47.5 Z';

// [left, right]. Kept short, thin and low so they never look flexed.
const DOWN_LEFT = 'M 33 92 Q 24 95 23 103';
const ARMS = {
  hello: [DOWN_LEFT, 'M 107 92 Q 116 89 118 80'],
  read: [null, null],
  think: [DOWN_LEFT, null],
  idea: [DOWN_LEFT, 'M 106 88 Q 115 82 115 70'],
  cheer: ['M 34 88 Q 25 82 25 70', 'M 106 88 Q 115 82 115 70'],
  sleep: ['M 33 94 Q 25 98 26 106', 'M 107 94 Q 115 98 114 106'],
};
const LABEL = {
  hello: 'Berri waves', read: 'Berri reads a book', think: 'Berri is thinking',
  idea: 'Berri has an idea', cheer: 'Berri cheers', sleep: 'Berri is asleep',
};

function Eyes({ mood }) {
  if (mood === 'cheer' || mood === 'sleep') {
    const bend = mood === 'cheer' ? [87, 79] : [84, 91];
    return (
      <G stroke={colors.ink} strokeWidth="3.2" strokeLinecap="round" fill="none">
        {[56, 84].map((x) => <Path key={x} d={`M ${x - 5.5} ${bend[0]} Q ${x} ${bend[1]} ${x + 5.5} ${bend[0]}`} />)}
      </G>
    );
  }
  const [dx, dy] = mood === 'think' ? [1.8, -2.4] : mood === 'read' ? [0, 1] : [0, 0];
  return (
    <G>
      {[56, 84].map((x) => (
        <G key={x}>
          <Ellipse cx={x + dx} cy={85 + dy} rx="5" ry="7" fill={colors.ink} />
          <Circle cx={x + dx + 1.6} cy={82.2 + dy} r="2.1" fill="#FFFFFF" />
          <Circle cx={x + dx - 1.5} cy={87.8 + dy} r="1.1" fill="#FFFFFF" />
        </G>
      ))}
    </G>
  );
}

function Mouth({ mood }) {
  if (mood === 'cheer' || mood === 'idea') {
    return (
      <G>
        <Path d="M 65 91 H 75 Q 74.5 99 70 99 Q 65.5 99 65 91 Z" fill={colors.ink} stroke={colors.ink} strokeWidth="1.5" strokeLinejoin="round" />
        <Ellipse cx="70" cy="97" rx="2.8" ry="1.7" fill={CHEEK} />
      </G>
    );
  }
  const d = mood === 'think' ? 'M 66.5 93.2 L 73.5 92' : mood === 'sleep' ? 'M 67 92 Q 70 94.5 73 92' : 'M 65.5 91 Q 70 95.5 74.5 91';
  return <Path d={d} stroke={colors.ink} strokeWidth="2.8" strokeLinecap="round" fill="none" />;
}

function Above({ mood }) {
  if (mood === 'sleep') {
    return (
      <G stroke={colors.primaryDark} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" fill="none">
        <Path d="M 97 36 h 8 l -8 9 h 8" />
        <Path d="M 112 21 h 6 l -6 7 h 6" />
      </G>
    );
  }
  if (mood !== 'think' && mood !== 'idea' && mood !== 'cheer') return null;
  const lit = mood !== 'think';
  return (
    <Path
      d="M 70 21 V 11 M 47 29 L 40 21 M 93 29 L 100 21"
      stroke={lit ? colors.sun : colors.blush200}
      strokeWidth={lit ? 6 : 5}
      strokeLinecap="round"
      fill="none"
    />
  );
}

const Limb = ({ d }) => (d ? <Path d={d} stroke={colors.primaryDark} strokeWidth="5" strokeLinecap="round" fill="none" /> : null);

export function BerriArt({ mood = 'hello', size = 120 }) {
  const arms = ARMS[mood] || ARMS.hello;
  return (
    <Svg width={size} height={size * 1.08} viewBox="12 5 116 125">
      <Limb d={arms[0]} />
      <Limb d={arms[1]} />
      <Ellipse cx="57" cy="124" rx="7.5" ry="4.6" fill={colors.primaryDark} />
      <Ellipse cx="83" cy="124" rx="7.5" ry="4.6" fill={colors.primaryDark} />
      {BUMPS.map(([x, y]) => (
        <Circle key={`${x},${y}`} cx={x} cy={y} r="8.6" fill={colors.primary} stroke={colors.primaryDark} strokeOpacity="0.28" strokeWidth="1.2" />
      ))}
      <Path d={BODY} fill={colors.primary} />
      <Path
        d="M 48 64 A 6.5 6.5 0 0 0 60 64 M 64 60 A 6.5 6.5 0 0 0 76 60 M 80 64 A 6.5 6.5 0 0 0 92 64"
        stroke={colors.primaryDark} strokeOpacity="0.32" strokeWidth="1.8" strokeLinecap="round" fill="none"
      />
      <Ellipse cx="49" cy="60" rx="4" ry="2.8" fill="#FFFFFF" opacity="0.7" transform="rotate(-35 49 60)" />
      <Path d={LEAF} fill={colors.leaf} />
      <Above mood={mood} />
      <Eyes mood={mood} />
      <Ellipse cx="47" cy="92.5" rx="4.6" ry="3.4" fill={CHEEK} />
      <Ellipse cx="93" cy="92.5" rx="4.6" ry="3.4" fill={CHEEK} />
      <Mouth mood={mood} />
      {mood === 'think' ? <Limb d="M 104 108 Q 94 108 84 100" /> : null}
      {mood === 'read' ? (
        <G>
          <Path d="M 70 104 Q 60 98 48 101 L 48 120 Q 60 117 70 123 Q 80 117 92 120 L 92 101 Q 80 98 70 104 Z" fill="#FFFFFF" stroke={colors.primaryDark} strokeWidth="2.4" strokeLinejoin="round" />
          <Path d="M 70 104 V 123" stroke={colors.primaryDark} strokeWidth="2" />
          <Path d="M 53 107 q 6 -1.5 12 1 M 53 112.5 q 6 -1.5 12 1 M 75 108 q 6 -2.5 12 -1 M 75 113.5 q 6 -2.5 12 -1" stroke={colors.blush200} strokeWidth="2.2" strokeLinecap="round" fill="none" />
          <Limb d="M 33 96 Q 34 110 47 111" />
          <Limb d="M 107 96 Q 106 110 93 111" />
        </G>
      ) : null}
    </Svg>
  );
}

// Moves only as a whole: one hop when the mood changes, then a slow breath.
export default function Berri({ mood = 'hello', size = 120, style }) {
  const reduced = useReducedMotion();
  const hop = useRef(new Animated.Value(0)).current;
  const breath = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (reduced) return undefined;
    hop.setValue(0);
    const height = mood === 'cheer' ? 1 : mood === 'sleep' || mood === 'think' ? 0 : 0.5;
    const once = Animated.sequence([
      Animated.timing(hop, { toValue: height, duration: 180, easing: Easing.out(Easing.quad), useNativeDriver: true }),
      Animated.spring(hop, { toValue: 0, friction: 4, tension: 90, useNativeDriver: true }),
    ]);
    once.start();
    return () => once.stop();
  }, [mood, reduced]);

  useEffect(() => {
    if (reduced) {
      breath.setValue(0);
      return undefined;
    }
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(breath, { toValue: 1, duration: 1600, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
        Animated.timing(breath, { toValue: 0, duration: 1600, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
      ])
    );
    loop.start();
    return () => loop.stop();
  }, [reduced]);

  const translateY = Animated.add(
    hop.interpolate({ inputRange: [0, 1], outputRange: [0, -size * 0.22] }),
    breath.interpolate({ inputRange: [0, 1], outputRange: [0, -size * 0.02] })
  );
  return (
    <Animated.View accessible accessibilityRole="image" accessibilityLabel={LABEL[mood]} style={[{ transform: [{ translateY }] }, style]}>
      <BerriArt mood={mood} size={size} />
    </Animated.View>
  );
}
