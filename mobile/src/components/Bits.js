// Small shared pieces: Chip, Card, TopBar, AnswerBox, SteppingStones.
import { StyleSheet, TextInput, View } from 'react-native';
import { Feather } from '@expo/vector-icons';
import AppText from './AppText';
import IconButton from './IconButton';
import { colors, fonts, radius } from '../theme';
import { useLayout } from '../useLayout';

export function Chip({ label, icon, tone = 'blush', style }) {
  const bg = tone === 'blush' ? colors.secondary : tone === 'white' ? colors.surface : colors.surfaceTint;
  return (
    <View style={[styles.chip, { backgroundColor: bg }, style]}>
      {icon ? <Feather name={icon} size={16} color={colors.primaryDark} style={{ marginRight: 6 }} /> : null}
      <AppText variant="caption" color={colors.primaryDark}>
        {label}
      </AppText>
    </View>
  );
}

export function Card({ children, style, tone = 'white' }) {
  return (
    <View style={[styles.card, { backgroundColor: tone === 'blush' ? colors.secondary : colors.surface }, style]}>
      {children}
    </View>
  );
}

// Top row: an exit/back button on the left, anything else on the right.
export function TopBar({ onExit, exitIcon = 'x', exitLabel = 'Exit', children, right }) {
  return (
    <View style={styles.topBar}>
      {onExit ? <IconButton icon={exitIcon} label={exitLabel} onPress={onExit} /> : <View style={{ width: 48 }} />}
      <View style={{ flex: 1, alignItems: 'center', paddingHorizontal: 8 }}>{children}</View>
      <View style={{ minWidth: 48, alignItems: 'flex-end' }}>{right}</View>
    </View>
  );
}

export function AnswerBox({ value, onChangeText, placeholder, height, editable = true, maxLength = 1000 }) {
  const { isTablet } = useLayout();
  return (
    <TextInput
      value={value}
      onChangeText={onChangeText}
      placeholder={placeholder}
      placeholderTextColor={colors.inkMuted}
      multiline
      editable={editable}
      maxLength={maxLength}
      textAlignVertical="top"
      accessibilityLabel={placeholder}
      style={[
        styles.answer,
        { minHeight: height || (isTablet ? 180 : 130), fontSize: isTablet ? 22 : 20, lineHeight: isTablet ? 32 : 28 },
      ]}
    />
  );
}

// One stone per scene plus a flag for the question.
// current: index of the current scene (0-based); current === count means the question.
export function SteppingStones({ count, current }) {
  const items = [...Array(count).keys(), 'flag'];
  return (
    <View
      style={styles.stones}
      accessible
      accessibilityLabel={current < count ? `Part ${current + 1} of ${count}` : 'Question'}
    >
      {items.map((item, i) => {
        const isFlag = item === 'flag';
        const done = i < current;
        const isCurrent = i === current;
        const size = isCurrent ? 34 : 26;
        return (
          <View key={String(item)} style={styles.stoneWrap}>
            {i > 0 ? <View style={[styles.link, { backgroundColor: done || isCurrent ? colors.primaryDark : colors.ink400 }]} /> : null}
            <View
              style={[
                styles.stone,
                { width: size, height: size, borderRadius: size / 2 },
                done && { backgroundColor: colors.primaryDark, borderColor: colors.primaryDark },
                isCurrent && { backgroundColor: colors.primary, borderColor: colors.secondary, borderWidth: 4 },
              ]}
            >
              {isFlag ? (
                <Feather name="flag" size={14} color={done || isCurrent ? '#FFFFFF' : colors.ink400} />
              ) : done ? (
                <Feather name="check" size={14} color="#FFFFFF" />
              ) : (
                <AppText variant="caption" color={isCurrent ? '#FFFFFF' : colors.inkMuted} style={{ fontSize: 13 }}>
                  {i + 1}
                </AppText>
              )}
            </View>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  chip: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', paddingHorizontal: 12, paddingVertical: 6, borderRadius: radius.chip },
  card: { borderRadius: radius.card, padding: 20 },
  topBar: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, minHeight: 64 },
  answer: {
    backgroundColor: colors.surface,
    borderColor: colors.ink400,
    borderWidth: 2,
    borderRadius: 20,
    padding: 16,
    fontFamily: fonts.regular,
    color: colors.ink,
  },
  stones: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center' },
  stoneWrap: { flexDirection: 'row', alignItems: 'center' },
  link: { width: 18, height: 3, borderRadius: 2, marginHorizontal: 2 },
  stone: { alignItems: 'center', justifyContent: 'center', borderWidth: 2, borderColor: colors.ink400, backgroundColor: colors.surface },
});
