import { Modal, StyleSheet, View } from 'react-native';
import AppText from './AppText';
import Button from './Button';
import { colors, radius } from '../theme';

// Confirmation dialog. The SAFE choice is always the primary (big) button.
// Tapping outside does nothing, so nothing is lost by accident.
export default function Dialog({ visible, title, message, safeLabel, onSafe, otherLabel, onOther, children, art }) {
  return (
    <Modal visible={!!visible} transparent animationType="fade" onRequestClose={onSafe} supportedOrientations={['portrait', 'landscape']}>
      <View style={styles.scrim}>
        <View style={styles.box} accessibilityViewIsModal>
          {art ? <View style={{ alignItems: 'center', marginBottom: 8 }}>{art}</View> : null}
          {title ? (
            <AppText variant="heading" center>
              {title}
            </AppText>
          ) : null}
          {message ? (
            <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 8 }}>
              {message}
            </AppText>
          ) : null}
          {children}
          <View style={{ marginTop: 20, gap: 10 }}>
            {safeLabel ? <Button title={safeLabel} onPress={onSafe} /> : null}
            {otherLabel ? <Button title={otherLabel} onPress={onOther} variant="secondary" /> : null}
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  scrim: { flex: 1, backgroundColor: colors.scrim, alignItems: 'center', justifyContent: 'center', padding: 24 },
  box: { backgroundColor: colors.surface, borderRadius: radius.dialog, padding: 24, width: '100%', maxWidth: 440 },
});
