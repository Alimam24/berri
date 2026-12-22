// Small shared pieces: Chip, Card, TopBar, AnswerBox.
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
});
