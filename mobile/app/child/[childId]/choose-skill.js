// Parent · Choose a skill
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { useLoad } from '../../../src/useLoad';
import { AppText, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors, radius } from '../../../src/theme';

export default function ChooseSkill() {
  const { childId } = useLocalSearchParams();
  const { data, error, loading, reload } = useLoad(() => api.skills(childId), []);

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  return (
    <Screen scroll>
      <TopBar onExit={() => router.back()} exitIcon="arrow-left" exitLabel="Back" />
      <AppText variant="display">Choose a skill</AppText>
      <AppText variant="body" color={colors.inkMuted} style={{ marginTop: 8 }}>
        Your child answers six short questions about everyday situations. There are no right or wrong answers.
      </AppText>
      <View style={{ marginTop: 20, gap: 12 }}>
        {data.map((skill) => (
          <Pressable
            key={skill.id}
            disabled={!skill.available}
            onPress={() => router.push({ pathname: `/child/${childId}/handover`, params: { skill: skill.id } })}
            accessibilityRole="button"
            accessibilityLabel={skill.available ? skill.name : `${skill.name}, coming soon`}
            accessibilityState={{ disabled: !skill.available }}
            style={({ pressed }) => [
              styles.card,
              pressed && { backgroundColor: colors.secondary },
              !skill.available && { borderStyle: 'dashed', borderColor: colors.disabled, borderWidth: 2 },
            ]}
          >
            <View style={{ flex: 1 }}>
              <AppText variant="heading" color={skill.available ? colors.ink : colors.inkMuted}>
                {skill.name}
              </AppText>
              <AppText variant="small" color={colors.inkMuted} style={{ marginTop: 4 }}>
                {skill.description}
              </AppText>
              {!skill.available ? <Chip label="Coming soon" style={{ marginTop: 8 }} /> : null}
            </View>
            {skill.available ? <Feather name="chevron-right" size={28} color={colors.primaryDark} /> : null}
          </Pressable>
        ))}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: radius.card, padding: 20 },
});
