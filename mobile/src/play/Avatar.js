// Fruit friends: the child's own picture. Stored on this device only (prefs.avatar).
import Svg, { Circle, Ellipse, G, Path } from 'react-native-svg';
import { colors } from '../theme';

export const FRUITS = ['strawberry', 'blueberry', 'lemon', 'pear', 'orange', 'plum'];
export const FRUIT_NAME = { strawberry: 'Strawberry', blueberry: 'Blueberry', lemon: 'Lemon', pear: 'Pear', orange: 'Orange', plum: 'Plum' };
const BACK = { strawberry: '#FFDEE9', blueberry: '#DCEBFA', lemon: '#FFF1C9', pear: '#E2F1DC', orange: '#FFE5CC', plum: '#EBDDF5' };

const Leaf = ({ x = 50, y = 24 }) => <Path d={`M ${x} ${y} Q ${x + 4} ${y - 15} ${x + 20} ${y - 13} Q ${x + 17} ${y + 1} ${x} ${y} Z`} fill={colors.leaf} />;

function Body({ fruit }) {
  switch (fruit) {
    case 'blueberry':
      return (
        <G>
          <Circle cx="50" cy="55" r="30" fill="#5B7FC7" />
          <Path d="M 38 29 L 45 35 L 50 26 L 55 35 L 62 29 L 60 40 Q 50 45 40 40 Z" fill="#3E5FA3" />
        </G>
      );
    case 'lemon':
      return (
        <G>
          <Path d="M 14 56 Q 20 52 24 44 Q 36 26 56 28 Q 74 31 79 46 Q 82 52 88 54 Q 82 60 78 66 Q 66 84 46 82 Q 28 80 23 66 Q 20 60 14 56 Z" fill="#FFD24D" />
          <Leaf x={54} y={29} />
        </G>
      );
    case 'pear':
      return (
        <G>
          <Path d="M 50 22 Q 63 22 64 38 Q 66 48 76 58 Q 84 86 50 86 Q 16 86 24 58 Q 34 48 36 38 Q 37 22 50 22 Z" fill="#A8CF6B" />
          <Leaf x={50} y={23} />
        </G>
      );
    case 'orange':
      return (
        <G>
          <Circle cx="50" cy="56" r="30" fill="#FF9F45" />
          <Leaf x={50} y={28} />
        </G>
      );
    case 'plum':
      return (
        <G>
          <Ellipse cx="50" cy="56" rx="28" ry="31" fill="#9B6BC4" />
          <Leaf x={50} y={27} />
        </G>
      );
    default:
      return (
        <G>
          <Path d="M 50 88 Q 20 70 20 46 Q 22 30 38 30 Q 46 30 50 35 Q 54 30 62 30 Q 78 30 80 46 Q 80 70 50 88 Z" fill="#EF4168" />
          <Path d="M 50 38 L 34 40 L 40 31 L 30 25 L 44 26 L 50 17 L 56 26 L 70 25 L 60 31 L 66 40 Z" fill={colors.leaf} />
          {[[31, 50], [69, 50], [36, 70], [64, 70], [50, 79]].map(([x, y]) => (
            <Ellipse key={`${x}${y}`} cx={x} cy={y} rx="1.6" ry="2.4" fill="#FFE3A3" />
          ))}
        </G>
      );
  }
}

export default function Avatar({ fruit = 'strawberry', size = 64 }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 100 100" accessibilityLabel={FRUIT_NAME[fruit]}>
      <Circle cx="50" cy="50" r="50" fill={BACK[fruit] || BACK.strawberry} />
      <Body fruit={fruit} />
      <Circle cx="42" cy="55" r="3.8" fill={colors.ink} />
      <Circle cx="58" cy="55" r="3.8" fill={colors.ink} />
      <Circle cx="43.3" cy="53.6" r="1.3" fill="#FFFFFF" />
      <Circle cx="59.3" cy="53.6" r="1.3" fill="#FFFFFF" />
      <Path d="M 44 63 Q 50 69 56 63" stroke={colors.ink} strokeWidth="2.8" strokeLinecap="round" fill="none" />
    </Svg>
  );
}
