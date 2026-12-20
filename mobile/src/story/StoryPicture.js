// Placeholder scene picture: flat shapes in brand colours on a blush ground.
// The faces and distance between characters follow the scene mood
// (neutral = apart, worried = stuck, idea = closer + light bulb, happy = together).
// Final illustrations can replace this component in the same card size.
import { View } from 'react-native';
import Svg, { Circle, G, Line, Path, Rect, Text as SvgText } from 'react-native-svg';
import { colors, fonts } from '../theme';

const W = 340;
const H = 220;

function Face({ x, y, mood }) {
  const mouth =
    mood === 'worried'
      ? `M ${x - 8} ${y + 12} Q ${x} ${y + 4} ${x + 8} ${y + 12}`
      : mood === 'neutral'
      ? `M ${x - 7} ${y + 9} L ${x + 7} ${y + 9}`
      : `M ${x - 9} ${y + 6} Q ${x} ${y + 16} ${x + 9} ${y + 6}`;
  return (
    <G>
      <Circle cx={x - 7} cy={y - 3} r="2.6" fill={colors.ink} />
      <Circle cx={x + 7} cy={y - 3} r="2.6" fill={colors.ink} />
      {mood === 'worried' ? (
        <>
          <Line x1={x - 11} y1={y - 11} x2={x - 4} y2={y - 9} stroke={colors.ink} strokeWidth="2" strokeLinecap="round" />
          <Line x1={x + 11} y1={y - 11} x2={x + 4} y2={y - 9} stroke={colors.ink} strokeWidth="2" strokeLinecap="round" />
        </>
      ) : null}
      <Path d={mouth} stroke={colors.ink} strokeWidth="2.4" fill="none" strokeLinecap="round" />
    </G>
  );
}

function Person({ x, initial, color, mood }) {
  const headY = 108;
  return (
    <G>
      <Rect x={x - 30} y={headY + 26} width="60" height="70" rx="26" fill={color} />
      <Circle cx={x} cy={headY} r="28" fill="#FFF4F8" stroke={color} strokeWidth="4" />
      <Face x={x} y={headY} mood={mood} />
      <SvgText x={x} y={headY + 72} fontSize="24" fontFamily={fonts.bold} fill="#FFFFFF" textAnchor="middle">
        {initial}
      </SvgText>
    </G>
  );
}

export default function StoryPicture({ characters = [], mood = 'neutral', maxHeight }) {
  const gap = mood === 'happy' ? 70 : mood === 'idea' ? 100 : 160;
  const centre = W / 2;
  const people = characters.slice(0, 2);
  const xs = people.length === 1 ? [centre] : [centre - gap / 2, centre + gap / 2];
  return (
    <View style={{ width: '100%', aspectRatio: W / H, maxHeight, borderRadius: 22, overflow: 'hidden', alignSelf: 'center' }}>
      <Svg width="100%" height="100%" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet">
        <Rect x="0" y="0" width={W} height={H} fill={colors.secondary} />
        <Rect x="0" y={H - 30} width={W} height="30" fill={colors.blush200} />
        <Circle cx="290" cy="40" r="18" fill="#FFFFFF" opacity="0.8" />
        {mood === 'idea' ? (
          <G>
            <Circle cx={centre} cy="38" r="16" fill="#FFFFFF" stroke={colors.primary} strokeWidth="3" />
            <Rect x={centre - 7} y="54" width="14" height="8" rx="3" fill={colors.primaryDark} />
            <Line x1={centre} y1="10" x2={centre} y2="4" stroke={colors.primary} strokeWidth="3" strokeLinecap="round" />
            <Line x1={centre - 24} y1="22" x2={centre - 29} y2="17" stroke={colors.primary} strokeWidth="3" strokeLinecap="round" />
            <Line x1={centre + 24} y1="22" x2={centre + 29} y2="17" stroke={colors.primary} strokeWidth="3" strokeLinecap="round" />
          </G>
        ) : null}
        {mood === 'happy' ? (
          <G>
            <Path d="M 60 50 l 6 -12 l 6 12 l -6 12 z" fill={colors.primary} opacity="0.7" />
            <Path d="M 270 90 l 5 -10 l 5 10 l -5 10 z" fill={colors.primary} opacity="0.7" />
          </G>
        ) : null}
        {people.map((c, i) => (
          <Person
            key={c.name}
            x={xs[i]}
            initial={(c.name || '?').charAt(0).toUpperCase()}
            color={i === 0 ? colors.primary : colors.primaryDark}
            mood={mood}
          />
        ))}
      </Svg>
    </View>
  );
}
