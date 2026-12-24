import { ActivityIndicator, StyleSheet, View } from 'react-native';
import { Feather } from '@expo/vector-icons';
import AppText from './AppText';
import Button from './Button';
import { colors } from '../theme';
import { useZone } from '../play/zone';
import Berri from '../play/Berri';

export function LoadingView({ message }) {
  return (
    <View style={styles.center}>
      <ActivityIndicator size="large" color={colors.primary} />
      {message ? (
        <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 16 }}>
          {message}
        </AppText>
      ) : null}
    </View>
  );
}

// Friendly error. Never shows codes; offline gets its own message.
export function ErrorView({ error, onRetry, onBack }) {
  const offline = error && error.offline;
  const zone = useZone();
  return (
    <View style={styles.center}>
      {zone ? <Berri mood="sleep" size={150} /> : (
        <View style={styles.badge}>
          <Feather name={offline ? 'wifi-off' : 'cloud-off'} size={40} color={colors.primaryDark} />
        </View>
      )}
      <AppText variant="title" center style={{ marginTop: 20 }}>
        {offline ? 'No connection' : 'Something went wrong'}
      </AppText>
      <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 8, maxWidth: 420 }}>
        {offline
          ? 'Berri can’t reach the internet right now. Check the Wi-Fi and try again.'
          : (error && error.message) || 'Please try again.'}
      </AppText>
      <View style={{ marginTop: 24, alignSelf: 'stretch', gap: 10, maxWidth: 420, width: '100%', alignItems: 'stretch' }}>
        {onRetry ? <Button title="Try again" icon="refresh-cw" onPress={onRetry} /> : null}
        {onBack ? <Button title="Go back" variant="text" onPress={onBack} /> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  badge: { width: 96, height: 96, borderRadius: 48, backgroundColor: colors.secondary, alignItems: 'center', justifyContent: 'center' },
});
