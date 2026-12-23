import { useEffect, useRef, useState } from 'react';
import { Animated, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { Feather } from '@expo/vector-icons';
import Svg, { Path } from 'react-native-svg';
import { AppText } from '../components';
import { colors, radius, space } from '../theme';
import { useLayout } from '../useLayout';
import { drawingRatings } from './ratings';
import StarRating from './StarRating';

const bends = [0.25, 0.36, 0.64, 0.75, 0.64, 0.36];
const labels = { done: 'Done', up_next: 'Up next', coming_up: 'Locked' };
const icons = { done: 'check', up_next: 'play', coming_up: 'lock' };

export default function ChallengeLevelMap({ items, outcomes, onCurrent, onCompleted }) {
  const { isTablet } = useLayout();
  const rowHeight = isTablet ? 156 : 132;
  const nodeSize = isTablet ? 76 : 64;
  const scroll = useRef(null);
  const [viewport, setViewport] = useState({ width: 0, height: 0 });
  const [contentHeight, setContentHeight] = useState(0);
  const currentIndex = items.findIndex((item) => item.status === 'up_next');

  useEffect(() => {
    if (viewport.height && contentHeight >= rowHeight * items.length && currentIndex >= 0) {
      const center = (currentIndex + 0.5) * rowHeight;
      const y = Math.max(0, Math.min(center - viewport.height / 2, contentHeight - viewport.height));
      scroll.current?.scrollTo({ y, animated: false });
    }
  }, [viewport.height, contentHeight, currentIndex, rowHeight, items.length]);

  return (
    <ScrollView
      ref={scroll}
      style={styles.map}
      onLayout={({ nativeEvent: { layout } }) => setViewport({ width: layout.width, height: layout.height })}
      onContentSizeChange={(_, height) => setContentHeight(height)}
    >
      {items.map((item, index) => {
        const x = viewport.width * bends[index % bends.length];
        const nextX = viewport.width * bends[(index + 1) % bends.length];
        const done = item.status === 'done';
        const current = item.status === 'up_next';
        const locked = item.status === 'coming_up';
        const title = item.title;
        const stars = drawingRatings[outcomes[item.id]]?.stars;
        const labelOnRight = x < viewport.width / 2;
        const color = done ? colors.completedDark : current ? colors.primaryDark : colors.inkMuted;
        const onPress = done ? () => onCompleted(item) : current ? onCurrent : undefined;

        return (
          <View key={item.id} style={{ height: rowHeight }}>
            {viewport.width > 0 && index < items.length - 1 ? (
              <Svg pointerEvents="none" width={viewport.width} height={rowHeight} style={[styles.trail, { top: rowHeight / 2 }]}>
                <Path
                  d={`M ${x} 0 C ${x} ${rowHeight * 0.55}, ${nextX} ${rowHeight * 0.45}, ${nextX} ${rowHeight}`}
                  fill="none"
                  stroke={done ? colors.blush200 : colors.line}
                  strokeWidth={done ? 6 : 5}
                  strokeLinecap="round"
                  strokeDasharray={done ? undefined : '1 11'}
                />
              </Svg>
            ) : null}
            {viewport.width > 0 ? (
              <Pressable
                disabled={locked}
                onPress={onPress}
                accessibilityRole="button"
                accessibilityState={{ disabled: locked }}
                accessibilityLabel={[`Level ${index + 1}`, title, labels[item.status], done && stars ? `${stars} of 3 stars` : null].filter(Boolean).join(', ')}
                style={({ pressed }) => [styles.level, pressed && styles.pressed]}
              >
                <View style={[styles.nodeWrap, { left: x - nodeSize / 2, width: nodeSize, height: nodeSize }]}>
                  {current ? <CurrentGlow /> : null}
                  {done && stars ? <View style={styles.earned}><StarRating stars={stars} size={isTablet ? 21 : 18} /></View> : null}
                  <View style={[styles.node, done && styles.done, current && styles.current]}>
                    <AppText variant="heading" color={current ? colors.surface : color}>{index + 1}</AppText>
                  </View>
                </View>
                <View style={[
                  styles.label,
                  labelOnRight
                    ? { left: x + nodeSize / 2 + space.m, right: space.s }
                    : { right: viewport.width - x + nodeSize / 2 + space.m, left: space.s },
                  locked && styles.lockedLabel,
                ]}>
                  <View style={styles.status}>
                    <Feather name={icons[item.status]} size={14} color={color} />
                    <AppText variant="caption" color={color}>{labels[item.status]}</AppText>
                  </View>
                  {title ? <AppText variant="caption" numberOfLines={3}>{title}</AppText> : null}
                </View>
              </Pressable>
            ) : null}
          </View>
        );
      })}
    </ScrollView>
  );
}

function CurrentGlow() {
  const progress = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const glow = Animated.loop(Animated.timing(progress, {
      toValue: 1, duration: 1750, useNativeDriver: true, isInteraction: false,
    }));
    glow.start();
    return () => glow.stop();
  }, [progress]);

  return (
    <Animated.View pointerEvents="none" style={[
      styles.glow,
      {
        opacity: progress.interpolate({ inputRange: [0, 0.5, 1], outputRange: [0.5, 0.9, 0.5] }),
        transform: [{ scale: progress.interpolate({ inputRange: [0, 0.5, 1], outputRange: [1, 1.12, 1] }) }],
      },
    ]} />
  );
}

const styles = StyleSheet.create({
  map: { flex: 1, width: '100%', maxWidth: 560, alignSelf: 'center' },
  trail: { position: 'absolute', left: 0 },
  level: { flex: 1, justifyContent: 'center', alignItems: 'flex-start' },
  pressed: { opacity: 0.72 },
  nodeWrap: { position: 'absolute', justifyContent: 'center' },
  node: {
    flex: 1, borderRadius: radius.chip, justifyContent: 'center', alignItems: 'center',
    backgroundColor: colors.surface, borderColor: colors.line, borderWidth: 3, borderBottomWidth: 6,
  },
  done: { backgroundColor: colors.completedTint, borderColor: colors.completedBorder },
  current: { backgroundColor: colors.primary, borderColor: colors.primaryDark },
  glow: { ...StyleSheet.absoluteFillObject, margin: -5, borderRadius: radius.chip, backgroundColor: colors.blush200 },
  earned: { position: 'absolute', left: -8, right: -8, top: -25 },
  label: {
    position: 'absolute', paddingHorizontal: space.s, paddingVertical: space.xs,
    borderRadius: radius.tool, backgroundColor: colors.surface,
  },
  lockedLabel: { backgroundColor: colors.secondary },
  status: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: space.xs },
});
