// Exactly five tools: Pen, Eraser, Undo, Redo, Clear. Every tool has an icon AND a word.
// Selected = raspberry fill + white bar + bold label. Disabled = pale + dashed border, ignores taps.
import { Pressable, StyleSheet, View } from 'react-native';
import { MaterialCommunityIcons } from '@expo/vector-icons';
import AppText from '../components/AppText';
import { colors } from '../theme';

function Tool({ icon, label, selected, disabled, onPress, w, h }) {
  return (
    <Pressable
      onPress={disabled ? undefined : onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected: !!selected, disabled: !!disabled }}
      style={({ pressed }) => [
        styles.tool,
        { width: w, height: h },
        selected && { backgroundColor: pressed ? colors.primaryDark : colors.primary },
        !selected && pressed && !disabled && { backgroundColor: colors.secondary, transform: [{ scale: 0.95 }] },
        disabled && styles.disabled,
      ]}
    >
      <MaterialCommunityIcons name={icon} size={28} color={disabled ? colors.disabled : selected ? '#FFFFFF' : colors.primaryDark} />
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
  // phone 68×70, tablet 96×92, phone landscape column 96×62 (all above 48 dp)
  const w = isTablet ? 96 : vertical ? 96 : 64;
  const h = isTablet ? 92 : vertical ? 58 : 70;
  return (
    <View style={[styles.bar0, vertical ? styles.column : styles.row]}>
      <Tool icon="pencil" label="Pen" selected={tool === 'pen'} onPress={() => setTool('pen')} w={w} h={h} />
      <Tool icon="eraser" label="Eraser" selected={tool === 'eraser'} onPress={() => setTool('eraser')} w={w} h={h} />
      <Tool icon="undo" label="Undo" disabled={!canUndo} onPress={onUndo} w={w} h={h} />
      <Tool icon="redo" label="Redo" disabled={!canRedo} onPress={onRedo} w={w} h={h} />
      <Tool icon="broom" label="Clear" disabled={!canClear} onPress={onClear} w={w} h={h} />
    </View>
  );
}

const styles = StyleSheet.create({
  bar0: { backgroundColor: colors.surface, borderRadius: 22, padding: 6 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignSelf: 'stretch' },
  column: { flexDirection: 'column', justifyContent: 'space-between', gap: 4 },
  tool: { borderRadius: 18, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.surface, overflow: 'hidden' },
  disabled: { backgroundColor: colors.surfaceTint, borderWidth: 2, borderStyle: 'dashed', borderColor: colors.disabled },
  bar: { position: 'absolute', bottom: 4, width: 24, height: 4, borderRadius: 2, backgroundColor: '#FFFFFF' },
});
