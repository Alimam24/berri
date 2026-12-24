// Berri with a speech bubble. Keep the words short: one or two sentences.
import { View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import AppText from '../components/AppText';
import Berri from './Berri';
import { colors, radius } from '../theme';

export default function BerriSays({ mood = 'hello', title, children, size = 92, style }) {
  return (
    <View style={[{ flexDirection: 'row', alignItems: 'center' }, style]}>
      <Berri mood={mood} size={size} />
      <Svg width={14} height={24} viewBox="0 0 14 24" style={{ marginLeft: 4, marginRight: -1, zIndex: 1 }}>
        <Path d="M 14 0 Q 10 12 0 14 Q 10 18 14 24 Z" fill={colors.surface} />
      </Svg>
      <View style={{ flex: 1, backgroundColor: colors.surface, borderRadius: radius.card, paddingHorizontal: 16, paddingVertical: 12 }}>
        {title ? <AppText variant="label">{title}</AppText> : null}
        {children ? <AppText variant="small" style={{ marginTop: title ? 2 : 0 }}>{children}</AppText> : null}
      </View>
    </View>
  );
}
