import { Pressable, StyleSheet, View, ActivityIndicator } from 'react-native';
import { Feather } from '@expo/vector-icons';
import AppText from './AppText';
import { colors, radius } from '../theme';
import { useLayout } from '../useLayout';

// variant: primary | secondary | outline | soft | text
const looks = {
  primary: { bg: colors.primary, bgPressed: colors.primaryDark, fg: '#FFFFFF', border: null },
  secondary: { bg: colors.surface, bgPressed: colors.secondary, fg: colors.primaryDark, border: colors.primary },
  outline: { bg: colors.surface, bgPressed: colors.secondary, fg: colors.primaryDark, border: colors.primaryDark },
  soft: { bg: colors.secondary, bgPressed: colors.blush200, fg: colors.primaryDark, border: null },
  text: { bg: 'transparent', bgPressed: colors.surfaceTint, fg: colors.primaryDark, border: null },
};

export default function Button({ title, onPress, variant = 'primary', icon, disabled, loading, style, accessibilityLabel }) {
  const { buttonHeight } = useLayout();
  const look = looks[variant] || looks.primary;
  const off = disabled || loading;
  return (
    <Pressable
      onPress={off ? undefined : onPress}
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
          transform: [{ scale: pressed && !off ? 0.98 : 1 }],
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
