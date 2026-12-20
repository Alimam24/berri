import { useEffect, useRef } from 'react';
import { Animated, StyleSheet } from 'react-native';
import { Feather } from '@expo/vector-icons';
import AppText from './AppText';
import { colors } from '../theme';

// Short friendly message that disappears by itself.
// Show it with a changing `id` (e.g. Date.now()) each time.
export default function Toast({ message, id, duration = 2500, icon = 'info', onHide, top }) {
  const opacity = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (!message) return undefined;
    opacity.setValue(0);
    Animated.timing(opacity, { toValue: 1, duration: 200, useNativeDriver: true }).start();
    const t = setTimeout(() => {
      Animated.timing(opacity, { toValue: 0, duration: 200, useNativeDriver: true }).start(() => onHide && onHide());
    }, duration);
    return () => clearTimeout(t);
  }, [message, id]);
  if (!message) return null;
  return (
    <Animated.View
      pointerEvents="none"
      accessibilityLiveRegion="polite"
      style={[styles.toast, top ? { top } : { bottom: 120 }, { opacity }]}
    >
      <Feather name={icon} size={20} color="#FFFFFF" style={{ marginRight: 8 }} />
      <AppText variant="label" color="#FFFFFF">
        {message}
      </AppText>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  toast: {
    position: 'absolute',
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.primaryDark,
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 999,
    zIndex: 50,
    elevation: 6,
  },
});
