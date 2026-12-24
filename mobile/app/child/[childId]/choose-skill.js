// Parent · Choose a skill
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { useLoad } from '../../../src/useLoad';
import { AppText, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { CODES, COMPONENTS } from '../../../src/path1/text';
import { colors, radius } from '../../../src/theme';

const NOTES = { in_progress: 'Quiz started', evaluating: 'Quiz being checked', submitted: 'Quiz done' };

export default function ChooseSkill() {
  const { childId } = useLocalSearchParams();
  const { data, error, loading, reload } = useLoad(async () => {
    const [skills, report] = await Promise.all([api.skills(childId), api.report(childId).catch(() => null)]);
    return skills.map((skill) => ({
      ...skill,
      status: report?.skills.find((entry) => entry.id === skill.id)?.assessment?.status,
    }));
  }, [childId], { reloadOnFocus: true });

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
        {data.map((skill) => {
          const canOpen = skill.available && !['evaluating', 'submitted'].includes(skill.status);
          const note = skill.available ? NOTES[skill.status] : 'Coming soon';
          const components = CODES.map((code) => COMPONENTS[skill.id]?.[code]).filter(Boolean);
          return (
            <Pressable
              key={skill.id}
              disabled={!canOpen}
              onPress={() => router.push({ pathname: `/child/${childId}/handover`, params: { skill: skill.id } })}
              accessibilityRole="button"
              accessibilityLabel={note ? `${skill.name}, ${note}` : skill.name}
              accessibilityState={{ disabled: !canOpen }}
              style={({ pressed }) => [
                styles.card,
                pressed && { backgroundColor: colors.secondary },
                !canOpen && { borderStyle: 'dashed', borderColor: colors.disabled, borderWidth: 2 },
              ]}
            >
              <View style={{ flex: 1 }}>
                <AppText variant="heading" color={canOpen ? colors.ink : colors.inkMuted}>
                  {skill.name}
                </AppText>
                <AppText variant="small" color={colors.inkMuted} style={{ marginTop: 4 }}>
                  {components.length ? components.join(', ') : skill.description}
                </AppText>
                {note ? <Chip label={note} style={{ marginTop: 8 }} /> : null}
              </View>
              {canOpen ? <Feather name="chevron-right" size={28} color={colors.primaryDark} /> : null}
            </Pressable>
          );
        })}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: radius.card, padding: 20 },
});
