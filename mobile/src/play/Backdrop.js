// Berry hills behind the child's Play screens. Decoration only: it sits at the bottom,
// never moves, and never goes behind reading text.
import { StyleSheet, View } from 'react-native';
import Svg, { Circle, G, Path } from 'react-native-svg';
import { colors } from '../theme';
import { useLayout } from '../useLayout';

function Bush({ x, y, s = 1 }) {
  return (
    <G>
      <Path d={`M ${x - 30 * s} ${y} Q ${x - 34 * s} ${y - 22 * s} ${x - 14 * s} ${y - 24 * s} Q ${x} ${y - 42 * s} ${x + 14 * s} ${y - 24 * s} Q ${x + 34 * s} ${y - 22 * s} ${x + 30 * s} ${y} Z`} fill={colors.leaf} />
      {[[-16, -12], [0, -24], [14, -10], [-2, -7]].map(([dx, dy]) => (
        <Circle key={`${dx}${dy}`} cx={x + dx * s} cy={y + dy * s} r={4.2 * s} fill={colors.primary} />
      ))}
    </G>
  );
}

const H = 230; // the picture's own height; its hills are 1200 wide, enough for a landscape tablet

export default function Backdrop({ height = H, bushes = true }) {
  const { width } = useLayout();
  const w = Math.min(1200, (width * H) / height); // show more hill on wide screens instead of zooming in
  const left = 195 - w / 2;
  return (
    <View pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={[StyleSheet.absoluteFill, { justifyContent: 'flex-end' }]}>
      <Svg width="100%" height={height} viewBox={`${left} 0 ${w} ${H}`} preserveAspectRatio="xMidYMax slice">
        <Path d="M -405 120 Q -200 40 0 96 Q 90 28 210 84 Q 300 40 390 78 Q 600 20 800 110 V 231 H -405 Z" fill={colors.secondary} />
        {bushes ? <Bush x={left + w - 48} y={left < -20 ? 118 : 132} s={0.85} /> : null}
        {bushes ? <Bush x={left + 44} y={left < -20 ? 122 : 140} /> : null}
        <Path d="M -405 150 Q -100 90 60 138 Q 200 176 390 118 Q 600 80 800 150 V 231 H -405 Z" fill={colors.blush200} />
      </Svg>
    </View>
  );
}
