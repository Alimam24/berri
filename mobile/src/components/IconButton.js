import { Pressable, StyleSheet } from 'react-native';
import { Feather } from '@expo/vector-icons';
import { colors } from '../theme';

// Round 48 dp button with an icon. Always give a label for screen readers.
export default function IconButton({ icon, label, onPress, disabled, active, style, size = 48 }) {
  return (
    <Pressable
      onPress={disabled ? undefined : onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: !!disabled, selected: !!active }}
      hitSlop={6}
      style={({ pressed }) => [
        styles.base,
        { width: size, height: size, borderRadius: size / 2 },
        { backgroundColor: active ? colors.primary : pressed ? colors.secondary : colors.surfaceTint },
        disabled && { borderWidth: 2, borderStyle: 'dashed', borderColor: colors.disabled },
        style,
      ]}
    >
      <Feather name={icon} size={24} color={disabled ? colors.disabled : active ? '#FFFFFF' : colors.primaryDark} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: { alignItems: 'center', justifyContent: 'center' },
});
