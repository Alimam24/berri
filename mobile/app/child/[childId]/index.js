// Parent · Child profile: activities to hand over, skills and reports.
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { useLoad } from '../../../src/useLoad';
import { AppText, Button, Card, Chip, Dialog, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors, radius } from '../../../src/theme';
import { useLayout } from '../../../src/useLayout';
import { prefs } from '../../../src/storage';
import Avatar from '../../../src/play/Avatar';
import RecommendedActivities from '../../../src/recommendations/Activities';

function ActivityCard({ icon, title, line, onPress }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={title}
      style={({ pressed }) => [styles.activity, pressed && { transform: [{ scale: 0.98 }], backgroundColor: colors.blush200 }]}
    >
      <View style={styles.activityIcon}>
        <Feather name={icon} size={30} color="#FFFFFF" />
      </View>
      <AppText variant="heading" style={{ marginTop: 12 }}>
        {title}
      </AppText>
      <AppText variant="small" color={colors.inkMuted}>
        {line}
      </AppText>
    </Pressable>
  );
}

export default function ChildProfile() {
  const { childId } = useLocalSearchParams();
  const { isTablet } = useLayout();
  const { data, error, loading, reload } = useLoad(() => api.childOverview(childId), [childId], { reloadOnFocus: true });
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [fruit, setFruit] = useState(null);
  useFocusEffect(useCallback(() => {
    let active = true;
    prefs.avatar(childId).then((saved) => { if (active) setFruit(saved); });
    return () => { active = false; };
  }, [childId]));

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const { child, skills, skillsAvailable, problem_solving: ps } = data;
  const quizDone = skills.filter((s) => s.assessment && s.assessment.status === 'submitted').length;

  const remove = async () => {
    setConfirmRemove(false);
    try {
      await api.deleteChild(childId);
      await prefs.clearAvatar(childId);
      router.back();
    } catch (e) {
      reload();
    }
  };

  return (
    <Screen scroll wide={isTablet}>
      <TopBar
        onExit={() => router.back()}
        exitIcon="arrow-left"
        exitLabel="Back"
        right={<Button title="Remove" variant="text" onPress={() => setConfirmRemove(true)} />}
      />
      <View style={styles.header}>
        {fruit ? <Avatar fruit={fruit} size={64} /> : <View style={styles.avatar}>
          <AppText variant="display" color="#FFFFFF">
            {child.name.charAt(0).toUpperCase()}
          </AppText>
        </View>}
        <AppText variant="display" style={{ marginLeft: 16, flex: 1 }}>
          {child.name}
        </AppText>
      </View>

      <AppText variant="label" color={colors.inkMuted} style={styles.section}>
        HAND THE DEVICE TO {child.name.toUpperCase()}
      </AppText>
      <Button title={`Hand over to ${child.name}`} icon="smartphone"
        onPress={() => router.push(`/play/${childId}`)} style={{ marginBottom: 12 }} />
      <View style={[styles.activities, isTablet && { flexDirection: 'row' }]}>
        <ActivityCard
          icon="book-open"
          title="Story time"
          line={!skillsAvailable ? 'Unavailable right now' : quizDone ? 'Stories for the skills you chose' : 'Do a skill quiz first'}
          onPress={() => router.push(`/child/${childId}/stories`)}
        />
        <ActivityCard
          icon="edit-3"
          title="Problem solving"
          line={ps ? `${ps.done} of ${ps.total} drawing challenges done` : 'Progress unavailable right now'}
          onPress={() => router.push(`/problem/${childId}/progress`)}
        />
      </View>

      <AppText variant="label" color={colors.inkMuted} style={styles.section}>
        SKILLS
      </AppText>
      <View style={{ gap: 12 }}>
        {skills.map((s) => {
          const status = !s.available
            ? 'Coming soon'
            : !s.assessment
            ? 'Quiz not started'
            : s.assessment.status === 'in_progress'
            ? 'Quiz started'
            : s.assessment.status === 'evaluating'
            ? 'Evaluation pending'
            : 'Quiz done';
          return (
            <Card key={s.id} style={styles.skillRow}>
              <View style={{ flex: 1 }}>
                <AppText variant="label">{s.name}</AppText>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
                  <Chip label={status} />
                  {s.complete ? <Chip tone="tint" label="Completed" /> : null}
                </View>
              </View>
              {s.assessment && s.assessment.status !== 'submitted' ? (
                <Button title={s.assessment.status === 'evaluating' ? 'Check quiz' : 'Resume quiz'}
                  variant="text" onPress={() => router.push('/quiz/' + s.assessment.id + '?child=' + childId)} />
              ) : null}
            </Card>
          );
        })}
      </View>
      <View style={{ marginTop: 20 }}>
        <Button title="Start a skill quiz" icon="play" disabled={!skillsAvailable} onPress={() => router.push('/child/' + childId + '/choose-skill')} />
        <Button title="Skill report" variant="secondary" disabled={!skillsAvailable}
          onPress={() => router.push('/report/' + childId)} style={{ marginTop: 8 }} />
      </View>

      <RecommendedActivities key={child.id} child={child} onAgeChanged={reload} />

      <Dialog
        visible={confirmRemove}
        title={`Remove ${child.name}?`}
        message="All of their answers, stories and drawings will be deleted from Berri."
        safeLabel="Keep"
        onSafe={() => setConfirmRemove(false)}
        otherLabel="Yes, remove"
        onOther={remove}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', marginTop: 4 },
  avatar: { width: 64, height: 64, borderRadius: 32, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  section: { marginTop: 28, marginBottom: 12, letterSpacing: 0.5 },
  activities: { gap: 12 },
  activity: { flex: 1, backgroundColor: colors.secondary, borderRadius: radius.card, padding: 20, minHeight: 150 },
  activityIcon: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  skillRow: { flexDirection: 'row', alignItems: 'center', padding: 16 },
});
