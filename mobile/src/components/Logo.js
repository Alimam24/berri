import { View } from 'react-native';
import Svg, { Circle, Line, Rect } from 'react-native-svg';
import AppText from './AppText';
import { colors, fonts } from '../theme';

// "Idea Berry": a raspberry made of round drupelets, shaped like a light bulb.
const ROWS = [
  { y: 34, xs: [36, 50, 64] },
  { y: 46, xs: [29, 43, 57, 71] },
  { y: 58, xs: [29, 43, 57, 71] },
  { y: 70, xs: [36, 50, 64] },
  { y: 81, xs: [43, 57] },
];

export function BerryMark({ size = 96 }) {
  return (
    <Svg width={size} height={size * 1.15} viewBox="0 0 100 115" accessibilityLabel="Berri logo">
      <Line x1="50" y1="6" x2="50" y2="16" stroke={colors.primary} strokeWidth="5" strokeLinecap="round" />
      <Line x1="24" y1="14" x2="30" y2="22" stroke={colors.primary} strokeWidth="5" strokeLinecap="round" />
      <Line x1="76" y1="14" x2="70" y2="22" stroke={colors.primary} strokeWidth="5" strokeLinecap="round" />
      {ROWS.map((row) =>
        row.xs.map((x) => (
          <Circle key={`${x}-${row.y}`} cx={x} cy={row.y} r="8.2" fill={colors.primary} />
        ))
      )}
      {ROWS.map((row) =>
        row.xs.map((x) => <Circle key={`h${x}-${row.y}`} cx={x - 2.6} cy={row.y - 2.8} r="1.9" fill="#FFFFFF" opacity="0.85" />)
      )}
      <Rect x="37" y="92" width="26" height="7" rx="3.5" fill={colors.primaryDark} />
      <Rect x="40" y="102" width="20" height="7" rx="3.5" fill={colors.primaryDark} />
    </Svg>
  );
}

export default function Logo({ size = 96, tagline = true }) {
  return (
    <View style={{ alignItems: 'center' }}>
      <BerryMark size={size} />
      <AppText
        variant="display"
        color={colors.primary}
        style={{ fontFamily: fonts.black, fontSize: size * 0.5, lineHeight: size * 0.6, marginTop: 6 }}
      >
        Berri
      </AppText>
      {tagline ? (
        <AppText variant="label" color={colors.inkMuted}>
          A berry of big ideas!
        </AppText>
      ) : null}
    </View>
  );
}
