import { useEffect, useRef } from 'react';
import { Animated, StyleSheet, View } from 'react-native';
import { MaterialCommunityIcons } from '@expo/vector-icons';
import { colors } from '../theme';

export default function StarRating({ stars, size = 20, animate = false }) {
  const progress = useRef(Array.from({ length: 3 }, () => new Animated.Value(animate ? 0 : 1))).current;

  useEffect(() => {
    progress.forEach((value) => value.setValue(animate ? 0 : 1));
    if (!animate) return;
    const reveal = Animated.stagger(155, progress.map((value) =>
      Animated.spring(value, { toValue: 1, friction: 4, tension: 100, useNativeDriver: true })
    ));
    reveal.start();
    return () => reveal.stop();
  }, [animate, progress]);

  return (
    <View accessible accessibilityLabel={`${stars} of 3 stars`} style={styles.row}>
      {progress.map((value, index) => (
        <Animated.View
          key={index}
          importantForAccessibility="no-hide-descendants"
          style={{ opacity: value.interpolate({ inputRange: [0, 1], outputRange: [0, 1], extrapolate: 'clamp' }),
            transform: [{ scale: value }] }}
        >
          <MaterialCommunityIcons name="star" size={size} color={index < stars ? colors.gold : colors.starEmpty} />
        </Animated.View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 2 },
});
