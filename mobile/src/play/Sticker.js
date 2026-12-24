// Sticker art. Story stickers use skill + component, for example SK2-C3. Drawing stickers show the place, never a solution, so they give nothing away.
// earned={false} shows an empty dashed spot with no picture and no name.
import Svg, { Circle, Ellipse, G, Path, Rect } from 'react-native-svg';
import { colors } from '../theme';

export const STICKER_NAME = {
  'SK1-C1': 'Seeing both sides', 'SK1-C2': 'Different is OK', 'SK1-C3': 'Good listening',
  'SK2-C1': 'One goal', 'SK2-C2': 'My part', 'SK2-C3': 'Helping out',
  SK1: 'Respecting Others’ Opinions', SK2: 'Cooperation',
  apple: 'The apple', well: 'The well', sheep: 'The sheep', car: 'The car', river: 'The river',
};
const BACK = {
  'SK1-C1': '#FFF1C9', 'SK1-C2': '#FFDEE9', 'SK1-C3': '#DCEBFA',
  'SK2-C1': '#DCEBFA', 'SK2-C2': '#E2F1DC', 'SK2-C3': '#FFF1C9',
  SK1: '#FFDEE9', SK2: '#DCEBFA',
  apple: '#DCEBFA', well: '#FFF1C9', sheep: '#E2F1DC', car: '#FFDEE9', river: '#FFF1C9',
};

const ART = {
  // for a challenge or skill that is newer than this app
  star: () => <Path d="M 50 16 L 60 40 L 86 42 L 66 59 L 73 84 L 50 70 L 27 84 L 34 59 L 14 42 L 40 40 Z" fill={colors.sun} />,
  'SK1-C1': () => ( // one pair of glasses, two views
    <G>
      <Path d="M 12 42 L 18 47 M 88 42 L 82 47 M 44 49 Q 50 43 56 49" stroke={colors.ink} strokeWidth="5.5" strokeLinecap="round" fill="none" />
      <Circle cx="31" cy="54" r="16" fill={colors.primary} stroke={colors.ink} strokeWidth="5.5" />
      <Circle cx="69" cy="54" r="16" fill="#5B7FC7" stroke={colors.ink} strokeWidth="5.5" />
      <Path d="M 24 50 Q 26 45 31 44 M 62 50 Q 64 45 69 44" stroke="#FFFFFF" strokeWidth="3.4" strokeLinecap="round" fill="none" />
    </G>
  ),
  'SK1-C2': () => ( // two different halves, one heart
    <G>
      <Path d="M 50 34 Q 43 20 29 21 Q 13 24 14 42 Q 17 62 50 84 Z" fill={colors.primary} />
      <Path d="M 50 34 Q 57 20 71 21 Q 87 24 86 42 Q 83 62 50 84 Z" fill="#5B7FC7" />
      <Path d="M 24 38 Q 25 31 31 30" stroke="#FFFFFF" strokeWidth="4" strokeLinecap="round" fill="none" />
    </G>
  ),
  'SK1-C3': () => ( // an ear and a voice
    <G>
      <Path d="M 24 44 Q 24 18 47 18 Q 68 18 68 41 Q 68 53 59 61 Q 54 66 53 73 Q 51 84 40 84 Q 30 84 29 74" stroke={colors.primary} strokeWidth="9" strokeLinecap="round" fill="none" />
      <Path d="M 37 44 Q 37 31 47 31 Q 56 31 56 41 Q 56 48 48 52 Q 42 55 43 62" stroke={colors.primary} strokeWidth="6" strokeLinecap="round" fill="none" />
      <Path d="M 78 31 Q 84 42 78 53 M 89 24 Q 99 42 89 60" stroke={colors.sun} strokeWidth="6" strokeLinecap="round" fill="none" />
    </G>
  ),
  'SK2-C1': () => ( // a flag to reach together
    <G>
      <Path d="M 6 84 L 36 44 Q 41 38 46 44 L 58 59 L 65 51 Q 69 47 73 51 L 94 84 Z" fill={colors.leaf} stroke={colors.leaf} strokeWidth="4" strokeLinejoin="round" />
      <Path d="M 41 42 V 12" stroke={colors.ink} strokeWidth="5" strokeLinecap="round" />
      <Path d="M 43 12 L 72 21 L 43 31 Z" fill={colors.primary} strokeLinejoin="round" stroke={colors.primary} strokeWidth="3" />
    </G>
  ),
  'SK2-C2': () => ( // one piece of the puzzle
    <Path
      d="M 22 36 H 39 Q 33 18 47 17 Q 61 18 55 36 H 72 V 51 Q 90 45 91 59 Q 90 73 72 67 V 84 H 55 Q 60 69 47 68 Q 34 69 39 84 H 22 Z"
      fill={colors.primary} stroke={colors.primaryDark} strokeWidth="3.5" strokeLinejoin="round"
    />
  ),
  'SK2-C3': () => ( // a life ring
    <G>
      <Circle cx="50" cy="50" r="27" fill="none" stroke={colors.primary} strokeWidth="19" />
      <Circle cx="50" cy="50" r="27" fill="none" stroke="#FFFFFF" strokeWidth="19" strokeDasharray="17 25.4" strokeDashoffset="8.5" />
      <Circle cx="50" cy="50" r="37.5" fill="none" stroke={colors.primaryDark} strokeWidth="2" />
      <Circle cx="50" cy="50" r="16.5" fill="none" stroke={colors.primaryDark} strokeWidth="2" />
    </G>
  ),
  // SK1 and SK2 are skill pictures for "My stories", not stickers to collect.
  SK1: () => (
    <G>
      <Path d="M 22 34 h 34 a 7 7 0 0 1 7 7 v 12 a 7 7 0 0 1 -7 7 h -20 l -9 9 v -9 a 7 7 0 0 1 -12 -7 v -12 a 7 7 0 0 1 7 -7 Z" fill={colors.primary} />
      <Path d="M 50 50 h 24 a 7 7 0 0 1 7 7 v 9 a 7 7 0 0 1 -7 7 v 8 l -8 -8 h -16 a 7 7 0 0 1 -7 -7 v -9 a 7 7 0 0 1 7 -7 Z" fill={colors.sun} stroke="#FFFFFF" strokeWidth="3" />
    </G>
  ),
  SK2: () => (
    <G>
      <Rect x="22" y="52" width="26" height="26" rx="6" fill={colors.primary} />
      <Rect x="52" y="52" width="26" height="26" rx="6" fill="#5B7FC7" />
      <Rect x="37" y="23" width="26" height="26" rx="6" fill={colors.sun} />
    </G>
  ),
  river: () => (
    <G stroke="#5BA6D6" strokeWidth="8" strokeLinecap="round" fill="none">
      {[36, 52, 68].map((y) => <Path key={y} d={`M 20 ${y} q 7.5 -9 15 0 t 15 0 t 15 0 t 15 0`} />)}
    </G>
  ),
  apple: () => (
    <G>
      <Path d="M 50 36 Q 38 26 27 34 Q 16 44 22 62 Q 28 82 41 83 Q 46 83 50 80 Q 54 83 59 83 Q 72 82 78 62 Q 84 44 73 34 Q 62 26 50 36 Z" fill={colors.primary} />
      <Path d="M 50 36 Q 50 24 45 17" stroke="#7A4A22" strokeWidth="5" strokeLinecap="round" fill="none" />
      <Path d="M 52 26 Q 56 12 74 13 Q 72 28 52 26 Z" fill={colors.leaf} />
      <Ellipse cx="34" cy="46" rx="4" ry="7" fill="#FFFFFF" opacity="0.75" />
    </G>
  ),
  well: () => (
    <G>
      <Rect x="27" y="26" width="7" height="34" fill="#8B5320" />
      <Rect x="66" y="26" width="7" height="34" fill="#8B5320" />
      <Path d="M 50 10 L 84 32 H 16 Z" fill={colors.primary} strokeLinejoin="round" stroke={colors.primary} strokeWidth="4" />
      <Rect x="20" y="54" width="60" height="30" rx="5" fill="#9AA3AD" />
      <Path d="M 20 69 H 80 M 40 54 V 69 M 60 54 V 69 M 30 69 V 84 M 50 69 V 84 M 70 69 V 84" stroke="#FFFFFF" strokeWidth="2.6" fill="none" />
    </G>
  ),
  sheep: () => (
    <G>
      <Path d="M 40 70 V 84 M 64 70 V 84" stroke="#4A4A4A" strokeWidth="6" strokeLinecap="round" />
      {[[36, 46], [50, 38], [65, 44], [72, 56], [62, 65], [46, 67], [35, 60]].map(([x, y]) => <Circle key={`${x}${y}`} cx={x} cy={y} r="13" fill="#FFFFFF" />)}
      <Ellipse cx="54" cy="54" rx="22" ry="16" fill="#FFFFFF" />
      <Ellipse cx="25" cy="50" rx="11" ry="13" fill="#4A4A4A" />
      <Circle cx="21" cy="47" r="2.6" fill="#FFFFFF" />
    </G>
  ),
  car: () => (
    <G>
      <Path d="M 27 48 L 35 28 Q 36 26 39 26 H 62 Q 65 26 67 29 L 76 48 Z" fill={colors.primary} />
      <Path d="M 35 46 L 40 33 H 48 V 46 Z M 53 46 V 33 H 61 L 68 46 Z" fill="#CFE7FA" />
      <Rect x="12" y="45" width="76" height="24" rx="8" fill={colors.primary} />
      {[31, 69].map((x) => (
        <G key={x}>
          <Circle cx={x} cy="70" r="11" fill="#33262B" />
          <Circle cx={x} cy="70" r="4.4" fill="#FFFFFF" />
        </G>
      ))}
    </G>
  ),
};

export default function Sticker({ id, size = 84, earned = true }) {
  const Art = ART[id] || ART.star;
  if (!earned) {
    return (
      <Svg width={size} height={size} viewBox="0 0 100 100" accessibilityLabel="Sticker not found yet">
        <Circle cx="50" cy="50" r="45" fill={colors.surface} stroke={colors.disabled} strokeWidth="3" strokeDasharray="8 7" />
      </Svg>
    );
  }
  return (
    <Svg width={size} height={size} viewBox="0 0 100 100" accessibilityLabel={`${STICKER_NAME[id] || 'Sticker'} sticker`}>
      <Circle cx="50" cy="50" r="49" fill="#FFFFFF" />
      <Circle cx="50" cy="50" r="49" fill="none" stroke={colors.line} strokeWidth="1.5" />
      <Circle cx="50" cy="50" r="42" fill={BACK[id] || colors.secondary} />
      <G transform="translate(9 9) scale(0.82)">
        <Art />
      </G>
    </Svg>
  );
}
