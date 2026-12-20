// Child · Skill quiz: Intro → (Scenario → Answer) × 6 → All done.
// Same prompt for every child: no sentence starters, no "add more" nudges, no scores.
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../src/api';
import { useLoad } from '../../src/useLoad';
import { AnswerBox, AppText, Button, Card, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../src/components';
import { colors } from '../../src/theme';
import { useLayout } from '../../src/useLayout';

function ProgressBar({ index, total }) {
  return (
    <View style={styles.bar} accessible accessibilityLabel={`Question ${index + 1} of ${total}`}>
      {Array.from({ length: total }).map((_, i) => (
        <View key={i} style={[styles.barPart, { backgroundColor: i <= index ? colors.primary : colors.secondary }]} />
      ))}
    </View>
  );
}

export default function Quiz() {
  const { assessmentId, child } = useLocalSearchParams();
  const { isTablet } = useLayout();
  const { data, error, loading, reload } = useLoad(() => api.getAssessment(child, assessmentId), [assessmentId]);
  const [step, setStep] = useState('intro'); // intro | scenario | answer | done
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const [saveError, setSaveError] = useState('');

  useEffect(() => {
    if (data) {
      setAnswers(data.answers || {});
      if (data.status === 'submitted') setStep('done');
    }
  }, [data]);

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const questions = data.questions;
  const total = questions.length;
  const q = questions[index];
  const exit = () => router.back();

  const begin = () => {
    const firstOpen = questions.findIndex((qq) => !(answers[qq.id] || '').trim());
    setIndex(firstOpen === -1 ? total - 1 : firstOpen);
    setStep('scenario');
  };

  const saveCurrent = async () => {
    await api.saveAnswer(child, assessmentId, q.id, (answers[q.id] || '').trim());
  };

  const next = async () => {
    setBusy(true);
    setSaveError('');
    try {
      await saveCurrent();
      if (index < total - 1) {
        setIndex(index + 1);
        setStep('scenario');
      } else {
        await api.submitAssessment(child, assessmentId);
        setStep('done');
      }
    } catch (e) {
      setSaveError(e.offline ? 'Your answer is still here. Check the Wi-Fi and try again.' : e.message);
    } finally {
      setBusy(false);
    }
  };

  const backFromAnswer = async () => {
    // keep what was typed (autosave), then show the situation again
    try {
      await saveCurrent();
    } catch (e) {}
    setStep('scenario');
  };

  const backFromScenario = () => {
    if (index === 0) setStep('intro');
    else {
      setIndex(index - 1);
      setStep('answer');
    }
  };

  if (step === 'intro') {
    return (
      <Screen>
        <TopBar onExit={exit} />
        <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
          <View style={styles.bigBadge}>
            <Feather name="message-circle" size={52} color={colors.primaryDark} />
          </View>
          <AppText variant="display" center style={{ marginTop: 20 }}>
            Hi {data.child_name}!
          </AppText>
          <AppText variant="body" center style={{ marginTop: 10, maxWidth: 460 }}>
            You’ll read {total} short situations. After each one, write what you think. There are no wrong answers.
          </AppText>
          <Chip label={data.skill.name} style={{ alignSelf: 'center', marginTop: 16 }} />
        </View>
        <View style={{ paddingBottom: 20 }}>
          <Button title="Let’s start" icon="arrow-right" onPress={begin} />
        </View>
      </Screen>
    );
  }

  if (step === 'done') {
    return (
      <Screen>
        <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
          <View style={styles.bigBadge}>
            <Feather name="star" size={52} color={colors.primary} />
          </View>
          <AppText variant="display" center style={{ marginTop: 20 }}>
            All done!
          </AppText>
          <AppText variant="body" center style={{ marginTop: 10, maxWidth: 460 }}>
            Thank you, {data.child_name}! You thought about every situation.
          </AppText>
        </View>
        <View style={{ paddingBottom: 20 }}>
          <Button title="Give the device back to a grown-up" onPress={exit} />
        </View>
      </Screen>
    );
  }

  const header = (
    <>
      <TopBar onExit={exit}>
        <AppText variant="caption" color={colors.inkMuted}>
          Question {index + 1} of {total}
        </AppText>
      </TopBar>
      <ProgressBar index={index} total={total} />
    </>
  );

  if (step === 'scenario') {
    return (
      <Screen>
        {header}
        <View style={{ flex: 1, justifyContent: 'center' }}>
          <Card tone="blush" style={{ alignItems: 'center', paddingVertical: isTablet ? 40 : 28 }}>
            <Feather name="image" size={isTablet ? 56 : 44} color={colors.primary} />
            <AppText variant="caption" color={colors.primaryDark} style={{ marginTop: 8 }}>
              {q.title}
            </AppText>
          </Card>
          <AppText variant="body" style={{ marginTop: 20 }}>
            {q.scenario}
          </AppText>
        </View>
        <View style={styles.navRow}>
          <Button title="Back" variant="secondary" icon="arrow-left" onPress={backFromScenario} style={{ flex: 1 }} />
          <Button title="Next" icon="arrow-right" onPress={() => setStep('answer')} style={{ flex: 1 }} />
        </View>
      </Screen>
    );
  }

  // step === 'answer'
  const text = answers[q.id] || '';
  const last = index === total - 1;
  return (
    <Screen scroll keyboard>
      {header}
      <Card style={{ marginTop: 12 }}>
        <AppText variant="question">{q.question}</AppText>
      </Card>
      <Button title="Read the situation again" variant="text" icon="rotate-ccw" onPress={backFromAnswer} style={{ marginTop: 4 }} />
      <AppText variant="label" style={{ marginTop: 8, marginBottom: 8 }}>
        Your answer
      </AppText>
      <AnswerBox
        value={text}
        onChangeText={(t) => {
          setAnswers({ ...answers, [q.id]: t });
          setSaveError('');
        }}
        placeholder="Write what you think"
      />
      {saveError ? (
        <AppText variant="small" color={colors.primaryDark} style={{ marginTop: 8 }}>
          {saveError}
        </AppText>
      ) : !text.trim() ? (
        <AppText variant="small" color={colors.inkMuted} style={{ marginTop: 8 }}>
          Write your answer to go on.
        </AppText>
      ) : null}
      <View style={[styles.navRow, { marginTop: 20 }]}>
        <Button title="Back" variant="secondary" icon="arrow-left" onPress={backFromAnswer} style={{ flex: 1 }} />
        <Button
          title={last ? 'Send my answers' : 'Next'}
          icon={last ? 'send' : 'arrow-right'}
          onPress={next}
          disabled={!text.trim()}
          loading={busy}
          style={{ flex: 1 }}
        />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  bigBadge: { width: 112, height: 112, borderRadius: 56, backgroundColor: colors.secondary, alignItems: 'center', justifyContent: 'center' },
  bar: { flexDirection: 'row', gap: 6, marginBottom: 8 },
  barPart: { flex: 1, height: 8, borderRadius: 4 },
  navRow: { flexDirection: 'row', gap: 12, paddingBottom: 16 },
});
