// Child · My stories
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { useLoad } from '../../../src/useLoad';
import { AppText, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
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
  const [opening, setOpening] = useState(null);
  const [openError, setOpenError] = useState('');

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const { overview, stories } = data;
  const ready = overview.skills.filter((s) => s.assessment && s.assessment.status === 'submitted');
  const readStories = stories.filter((s) => s.status === 'answered');

  const openSkill = async (skillId) => {
    setOpening(skillId);
    setOpenError('');
    try {
      const story = await api.newStory(childId, skillId);
      router.push(`/story/${story.id}?child=${childId}`);
    } catch (e) {
      setOpenError(e.offline ? 'No connection. Check the Wi-Fi and try again.' : e.message);
    } finally {
      setOpening(null);
    }
  };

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
                onPress={() => openSkill(skill.id)}
                disabled={!!opening}
                accessibilityRole="button"
                style={({ pressed }) => [styles.storyCard, pressed && { transform: [{ scale: 0.98 }] }]}
              >
                <View style={styles.storyIcon}>
                  <Feather name={unfinished ? 'bookmark' : 'plus'} size={28} color="#FFFFFF" />
                </View>
                <View style={{ flex: 1, marginLeft: 16 }}>
                  <Chip label={skill.name} tone="white" />
                  <AppText variant="heading" style={{ marginTop: 6 }}>
                    {unfinished ? `Keep reading “${unfinished.title}”` : 'A new story for you'}
                  </AppText>
                </View>
                <Feather name={opening === skill.id ? 'loader' : 'chevron-right'} size={28} color={colors.primaryDark} />
              </Pressable>
            );
          })}
        </View>
      )}
      {openError ? (
        <AppText variant="small" color={colors.primaryDark} style={{ marginTop: 10 }}>
          {openError}
        </AppText>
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
                  {s.title}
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
