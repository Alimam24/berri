// Child · My stories
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { useOperation } from '../../../src/path1/useOperation';
import { useLoad } from '../../../src/useLoad';
import { AppText, Button, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors, radius } from '../../../src/theme';

export default function MyStories() {
  const { childId } = useLocalSearchParams();
  const { data, error, loading, reload } = useLoad(
    async () => {
      const [overview, stories] = await Promise.all([api.childOverview(childId), api.listStories(childId)]);
      return { overview, stories };
    },
    [childId],
    { reloadOnFocus: true }
  );
  const { run, busy, error: openError } = useOperation();
  const [attempt, setAttempt] = useState(null);

  const openSkill = (skillId) => run(async (visible) => {
    setAttempt(skillId);
    const story = await api.path1Run(childId, 'generation:' + skillId, { action: 'new_story', skill_id: skillId });
    if (visible()) router.push('/story/' + story.id + '?child=' + childId);
  });

  useFocusEffect(useCallback(() => {
    run(async (visible) => {
      for (const skill of ['SK1', 'SK2']) {
        if (await api.path1Pending(childId, 'generation:' + skill) !== 'pending') continue;
        if (visible()) setAttempt(skill);
        const story = await api.path1Run(childId, 'generation:' + skill);
        if (story && visible()) router.push('/story/' + story.id + '?child=' + childId);
        break;
      }
    });
  }, [childId, run]));

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const { overview, stories } = data;
  const ready = overview.skills.filter((s) => s.assessment && s.assessment.status === 'submitted');
  const readStories = stories.filter((s) => s.status === 'answered');

  return (
    <Screen scroll>
      <TopBar onExit={() => router.back()} />
      <AppText variant="display">My stories</AppText>

      {ready.length === 0 ? (
        <View style={styles.empty}>
          <Feather name="book" size={48} color={colors.primary} />
          <AppText variant="heading" center style={{ marginTop: 12 }}>
            Stories are almost ready
          </AppText>
          <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 6 }}>
            Ask a grown-up to start a skill quiz first. Then your stories will appear here!
          </AppText>
        </View>
      ) : (
        <View style={{ marginTop: 16, gap: 12 }}>
          {ready.map((skill) => {
            const unfinished = stories.find((s) => s.skill_id === skill.id && s.status !== 'answered');
            return (
              <Pressable
                key={skill.id}
                onPress={() => unfinished
                  ? router.push('/story/' + unfinished.id + '?child=' + childId)
                  : openSkill(skill.id)}
                disabled={busy}
                accessibilityRole="button"
                style={({ pressed }) => [styles.storyCard, pressed && { transform: [{ scale: 0.98 }] }]}
              >
                <View style={styles.storyIcon}>
                  <Feather name={unfinished ? 'bookmark' : 'plus'} size={28} color="#FFFFFF" />
                </View>
                <View style={{ flex: 1, marginLeft: 16 }}>
                  <Chip label={skill.name} tone="white" />
                  <AppText variant="heading" style={{ marginTop: 6 }}>
                    {unfinished ? 'Continue story' : 'A new story for you'}
                  </AppText>
                </View>
                <Feather name={busy && attempt === skill.id ? 'loader' : 'chevron-right'} size={28} color={colors.primaryDark} />
              </Pressable>
            );
          })}
        </View>
      )}
      {openError ? (
        <View style={{ gap: 8, marginTop: 12 }}>
          <AppText variant="small" color={colors.primaryDark}>{openError.message}</AppText>
          <Button title={openError.pending ? 'Check progress' : 'Try again'}
            onPress={() => openSkill(attempt)} disabled={busy} />
        </View>
      ) : null}

      {readStories.length ? (
        <>
          <AppText variant="label" color={colors.inkMuted} style={{ marginTop: 28, marginBottom: 10 }}>
            STORIES I READ
          </AppText>
          <View style={{ gap: 10 }}>
            {readStories.map((s) => (
              <Pressable
                key={s.id}
                onPress={() => router.push(`/story/${s.id}?child=${childId}`)}
                accessibilityRole="button"
                style={({ pressed }) => [styles.readRow, pressed && { backgroundColor: colors.secondary }]}
              >
                <Feather name="check-circle" size={24} color={colors.primaryDark} />
                <AppText variant="label" style={{ flex: 1, marginLeft: 12 }}>
                  {overview.skills.find((skill) => skill.id === s.skill_id)?.name || s.skill_id}
                </AppText>
                <AppText variant="caption" color={colors.primaryDark}>
                  Read again
                </AppText>
              </Pressable>
            ))}
          </View>
        </>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  empty: { alignItems: 'center', paddingVertical: 40 },
  storyCard: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.secondary, borderRadius: radius.card, padding: 16 },
  storyIcon: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  readRow: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: 18, padding: 16, minHeight: 56 },
});
