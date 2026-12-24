import { Pressable, StyleSheet, View, ActivityIndicator } from 'react-native';
import { Feather } from '@expo/vector-icons';
import AppText from './AppText';
import { colors, radius } from '../theme';
import { useLayout } from '../useLayout';
import { useZone } from '../play/zone';
import { buzz, play } from '../play/sound';

// In the 'play' zone filled buttons get a 5 dp darker bottom edge and sink when pressed.
// In 'play' and 'quiz' every press makes the same quiet tap. Grown-up screens are unchanged.
// sound: another effect name for this button, or null for none.
// variant: primary | secondary | outline | soft | text
const looks = {
  primary: { bg: colors.primary, bgPressed: colors.primaryDark, fg: '#FFFFFF', border: null },
  secondary: { bg: colors.surface, bgPressed: colors.secondary, fg: colors.primaryDark, border: colors.primary },
  outline: { bg: colors.surface, bgPressed: colors.secondary, fg: colors.primaryDark, border: colors.primaryDark },
  soft: { bg: colors.secondary, bgPressed: colors.blush200, fg: colors.primaryDark, border: null },
  text: { bg: 'transparent', bgPressed: colors.surfaceTint, fg: colors.primaryDark, border: null },
};

export default function Button({ title, onPress, variant = 'primary', icon, disabled, loading, style, accessibilityLabel, sound = 'tap' }) {
  const { buttonHeight } = useLayout();
  const zone = useZone();
  const look = looks[variant] || looks.primary;
  const off = disabled || loading;
  const chunky = zone === 'play' && variant !== 'text' && !off;
  const edge = variant === 'primary' ? colors.primaryDark : variant === 'soft' ? colors.blush200 : colors.primary;
  const press = () => {
    if (zone && sound) play(sound);
    if (zone === 'play') buzz('light');
    if (onPress) onPress();
  };
  return (
    <Pressable
      onPress={off ? undefined : press}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel || title}
      accessibilityState={{ disabled: !!off, busy: !!loading }}
      style={({ pressed }) => [
        styles.base,
        {
          minHeight: variant === 'text' ? 48 : buttonHeight,
          backgroundColor: off && variant !== 'text' ? colors.surfaceTint : pressed ? look.bgPressed : look.bg,
          borderColor: off ? colors.disabled : look.border || 'transparent',
          borderWidth: look.border || off ? 2 : 0,
          borderStyle: off && variant !== 'text' ? 'dashed' : 'solid',
          transform: chunky ? [{ translateY: pressed ? 4 : 0 }] : [{ scale: pressed && !off ? 0.98 : 1 }],
        },
        chunky && {
          borderBottomWidth: pressed ? (look.border ? 2 : 1) : look.border ? 6 : 5,
          borderBottomColor: edge,
          // 4 dp shorter while pressed, and 4 dp of margin back, so nothing around it moves
          minHeight: buttonHeight - (pressed ? 4 : 0),
          marginBottom: pressed ? 4 : 0,
        },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={look.fg} />
      ) : (
        <View style={styles.row}>
          {icon ? <Feather name={icon} size={22} color={off ? colors.disabled : look.fg} style={{ marginRight: 10 }} /> : null}
          <AppText variant="button" color={off ? colors.inkMuted : look.fg} center>
            {title}
          </AppText>
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: { borderRadius: radius.button, paddingHorizontal: 24, alignItems: 'center', justifyContent: 'center', alignSelf: 'stretch' },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center' },
});
