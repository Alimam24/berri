// Grown-ups only: the latest percentages for one skill, one line for each subskill. No average.
import { StyleSheet, View } from 'react-native';
import AppText from '../components/AppText';
import { colors } from '../theme';
import { CODES, COMPONENTS, percent } from './text';

export default function SkillResults({ skill, bars }) {
  return (
    <View style={{ gap: bars ? 14 : 4, marginTop: bars ? 14 : 8 }}>
      {CODES.map((code) => {
        const value = percent(skill.components?.[code]);
        return (
          <View key={code} accessible accessibilityLabel={`${COMPONENTS[skill.id]?.[code] || code}: ${value === null ? 'Not assessed' : value + ' percent'}`}>
            <View style={styles.row}>
              <AppText variant="small" style={{ flex: 1 }}>{COMPONENTS[skill.id]?.[code] || code}</AppText>
              <AppText variant={value === null ? 'small' : bars ? 'label' : 'caption'} color={value === null ? colors.inkMuted : colors.ink}>
                {value === null ? 'Not assessed' : value + '%'}
              </AppText>
            </View>
            {bars && value !== null ? (
              <View style={styles.track}><View style={[styles.fill, { width: value + '%' }]} /></View>
            ) : null}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', justifyContent: 'space-between', gap: 10 },
  track: { height: 12, borderRadius: 6, backgroundColor: colors.secondary, marginTop: 6, overflow: 'hidden' },
  fill: { height: 12, borderRadius: 6, backgroundColor: colors.primary },
});
