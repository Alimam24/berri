// Parent · Child profile: activities to hand over, skills and reports.
import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { api, API_URL } from '../../../src/api';
import { useAccount } from '../../../src/auth';
import { useLoad } from '../../../src/useLoad';
import { AppText, Button, Card, Chip, Dialog, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors } from '../../../src/theme';
import { useLayout } from '../../../src/useLayout';
import { prefs } from '../../../src/storage';
import Avatar from '../../../src/play/Avatar';
import { drawingRoutes } from '../../../src/problem/routes';

export default function ChildProfile() {
  const { childId } = useLocalSearchParams();
  const account = useAccount();
  const { isTablet } = useLayout();
  const { data, error, loading, reload } = useLoad(() => api.childOverview(childId), [childId], { reloadOnFocus: true });
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [fruit, setFruit] = useState(null);
  const profileId = data?.child.id;
  useEffect(() => {
    if (account && profileId === childId) prefs.setLastChild(API_URL, account, childId);
  }, [account, profileId, childId]);
  useFocusEffect(useCallback(() => {
    let active = true;
    prefs.avatar(childId).then((saved) => { if (active) setFruit(saved); });
    return () => { active = false; };
  }, [childId]));

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const { child, skills, skillsAvailable, problem_solving: ps } = data;
  const drawings = drawingRoutes(childId, 'profile');
  const activeQuiz = skills.find((s) => ['in_progress', 'evaluating'].includes(s.assessment?.status))?.assessment;
  const storiesReady = skills.some((s) => s.assessment?.status === 'submitted');
  const canStartQuiz = skills.some((s) => s.available && !s.assessment);
  const chooseSkill = () => router.push(`/child/${childId}/choose-skill`);
  const openQuiz = (id) => router.push({ pathname: '/quiz/[assessmentId]', params: { assessmentId: id, child: childId } });
  const nextAction = activeQuiz ? () => openQuiz(activeQuiz.id)
    : storiesReady ? () => router.push(`/child/${childId}/stories`) : chooseSkill;

  const remove = async () => {
    setConfirmRemove(false);
    try {
      await api.deleteChild(childId);
      await prefs.clearAvatar(childId);
      router.dismissTo('/children');
    } catch (e) {
      reload();
    }
  };

  return (
    <Screen scroll wide={isTablet}>
      <TopBar
        right={<Button title="Switch child" icon="users" variant="text" onPress={() => router.dismissTo('/children')} />}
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

      <View style={[styles.activities, { marginTop: 20 }]}>
        <Button title={activeQuiz ? 'Resume quiz' : storiesReady ? 'Read a story' : 'Start a skill quiz'}
          icon={storiesReady && !activeQuiz ? 'book-open' : 'play'}
          disabled={!activeQuiz && !storiesReady && !canStartQuiz} onPress={nextAction} />
        {!skillsAvailable ? <AppText variant="small" color={colors.inkMuted}>Skill quizzes are unavailable right now.</AppText> : null}
        <Button title={ps && ps.done === ps.total ? 'View drawing progress' : 'Draw a solution'}
          icon="edit-3" variant="secondary"
          onPress={() => router.push(ps && ps.done === ps.total ? drawings.map : drawings.workspace)} />
        <Button title={`Open play for ${child.name}`} icon="smartphone" variant="text"
          onPress={() => router.push(`/play/${childId}`)} />
        <Button title="Recommended activities" icon="list" variant="secondary"
          onPress={() => router.push(`/child/${childId}/recommendations`)} />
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
                <Button title={s.assessment.status === 'evaluating' ? 'Check quiz' : 'Resume this quiz'}
                  variant="text" onPress={() => openQuiz(s.assessment.id)} />
              ) : null}
            </Card>
          );
        })}
      </View>
      <View style={{ marginTop: 20 }}>
        {canStartQuiz && (activeQuiz || storiesReady) ?
          <Button title="Start another skill quiz" icon="play" variant="text" onPress={chooseSkill} /> : null}
        <Button title="Skill report" variant="secondary" disabled={!skillsAvailable}
          onPress={() => router.push('/report/' + childId)} style={{ marginTop: 8 }} />
      </View>

      <Button title="Remove child profile" variant="text" onPress={() => setConfirmRemove(true)} style={{ marginTop: 24 }} />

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
  skillRow: { flexDirection: 'row', alignItems: 'center', padding: 16 },
});
