// Exactly five tools: Pen, Eraser, Undo, Redo, Clear. Every tool has an icon AND a word.
// Selected = raspberry fill + white bar + bold label. Disabled = pale + dashed border, ignores taps.
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { MaterialCommunityIcons } from '@expo/vector-icons';
import AppText from '../components/AppText';
import { colors } from '../theme';

function Tool({ icon, label, selected, disabled, onPress, size, compact }) {
  return (
    <Pressable
      disabled={disabled}
      onPress={disabled ? undefined : onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected: !!selected, disabled: !!disabled }}
      style={({ pressed }) => [
        styles.tool,
        size,
        selected && { backgroundColor: pressed ? colors.primaryDark : colors.primary },
        !selected && pressed && !disabled && { backgroundColor: colors.secondary, transform: [{ scale: 0.95 }] },
        disabled && styles.disabled,
      ]}
    >
      <MaterialCommunityIcons name={icon} size={compact ? 20 : 26} color={disabled ? colors.disabled : selected ? '#FFFFFF' : colors.primaryDark} />
      <AppText
        variant="caption"
        color={disabled ? colors.inkMuted : selected ? '#FFFFFF' : colors.primaryDark}
        style={{ fontSize: 14, marginTop: 2 }}
      >
        {label}
      </AppText>
      {selected ? <View style={styles.bar} /> : null}
    </Pressable>
  );
}

export default function Toolbar({ tool, setTool, canUndo, canRedo, canClear, onUndo, onRedo, onClear, vertical, isTablet }) {
  const { fontScale, height } = useWindowDimensions();
  const compact = vertical && height < 500;
  const size = vertical
    ? { minWidth: compact ? 78 : 96, minHeight: compact ? 48 : isTablet ? 86 : 58 }
    : { flexGrow: 1, flexBasis: Math.max(48, Math.ceil(49 * fontScale)), minHeight: isTablet ? 84 : 62 };
  return (
    <View style={[styles.bar0, vertical ? styles.column : styles.row]}>
      <Tool icon="pencil" label="Pen" selected={tool === 'pen'} onPress={() => setTool('pen')} size={size} compact={compact} />
      <Tool icon="eraser" label="Eraser" selected={tool === 'eraser'} onPress={() => setTool('eraser')} size={size} compact={compact} />
      <Tool icon="undo" label="Undo" disabled={!canUndo} onPress={onUndo} size={size} compact={compact} />
      <Tool icon="redo" label="Redo" disabled={!canRedo} onPress={onRedo} size={size} compact={compact} />
      <Tool icon="broom" label="Clear" disabled={!canClear} onPress={onClear} size={size} compact={compact} />
    </View>
  );
}

const styles = StyleSheet.create({
  bar0: { backgroundColor: colors.surface, borderRadius: 22, padding: 6 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 4, alignSelf: 'stretch' },
  column: { flexDirection: 'column', justifyContent: 'space-between', gap: 4 },
  tool: { borderRadius: 18, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.surface, overflow: 'hidden' },
  disabled: { backgroundColor: colors.surfaceTint, borderWidth: 2, borderStyle: 'dashed', borderColor: colors.disabled },
  bar: { position: 'absolute', bottom: 3, width: 24, height: 3, borderRadius: 2, backgroundColor: '#FFFFFF' },
});
