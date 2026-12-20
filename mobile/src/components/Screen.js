import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { colors } from '../theme';
import { useLayout } from '../useLayout';

// Page wrapper: safe areas, background, padding and a centred reading column.
// scroll: let the content scroll (parent screens). Child reading screens should not need it.
export default function Screen({ children, scroll, background = colors.surfaceTint, padded = true, wide, keyboard, style }) {
  const { pagePadding, contentMax } = useLayout();
  const column = [
    styles.column,
    { maxWidth: wide ? 1100 : contentMax, paddingHorizontal: padded ? pagePadding : 0 },
    style,
  ];
  let body = scroll ? (
    <ScrollView contentContainerStyle={[styles.scrollContent]} keyboardShouldPersistTaps="handled">
      <View style={column}>{children}</View>
    </ScrollView>
  ) : (
    <View style={[column, { flex: 1 }]}>{children}</View>
  );
  if (keyboard) {
    body = (
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        {body}
      </KeyboardAvoidingView>
    );
  }
  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: background }]} edges={['top', 'bottom', 'left', 'right']}>
      {body}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  column: { width: '100%', alignSelf: 'center' },
  scrollContent: { flexGrow: 1, paddingBottom: 32 },
});
