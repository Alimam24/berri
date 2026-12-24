import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { colors } from '../theme';
import { useLayout } from '../useLayout';
import { ZoneContext } from '../play/zone';
import Backdrop from '../play/Backdrop';

// Page wrapper: safe areas, background, padding and a centred reading column.
// zone: 'play' or 'quiz' on child screens (see src/play/zone.js). Leave it out on grown-up screens.
// hills: berry hills at the bottom of a play screen. true, or a height in dp.
// scroll: let the content scroll. keyboard: keep the text box above the keyboard.
export default function Screen({ children, scroll, background = colors.surfaceTint, padded = true, wide, keyboard, style, zone = null, hills }) {
  const { pagePadding, contentMax } = useLayout();
  const column = [
    styles.column,
    { maxWidth: wide ? 1100 : contentMax, paddingHorizontal: padded ? pagePadding : 0 },
    style,
  ];
  let body = scroll ? (
    <ScrollView contentContainerStyle={styles.scrollContent} keyboardShouldPersistTaps="handled">
      <View style={[column, zone && { flexGrow: 1 }]}>{children}</View>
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
    <ZoneContext.Provider value={zone}>
      <SafeAreaView style={[styles.safe, { backgroundColor: background }]} edges={['top', 'bottom', 'left', 'right']}>
        {hills ? <Backdrop height={hills === true ? 230 : hills} /> : null}
        {body}
      </SafeAreaView>
    </ZoneContext.Provider>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  column: { width: '100%', alignSelf: 'center' },
  scrollContent: { flexGrow: 1, paddingBottom: 32 },
});
