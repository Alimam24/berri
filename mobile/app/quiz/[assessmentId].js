import { useCallback, useState } from 'react';
import { View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { api } from '../../src/api';
import { AnswerBox, AppText, Button, Card, ErrorView, LoadingView, Screen, TopBar } from '../../src/components';
import { colors } from '../../src/theme';
import ActivityAudio from '../../src/path1/ActivityAudio';
import { useOperation } from '../../src/path1/useOperation';

export default function Quiz() {
  const { assessmentId, child } = useLocalSearchParams();
  const id = Number(assessmentId);
  const saveKey = 'quiz-save:' + id;
  const submitKey = 'quiz-submit:' + id;
  const [quiz, setQuiz] = useState(null);
  const [mustRefresh, setMustRefresh] = useState(false);
  const { busy, error, run } = useOperation();
  const [text, setText] = useState('');
  const [audioBusy, setAudioBusy] = useState(false);
  const [pending, setPending] = useState(false);

  async function refresh(visible) {
    const latest = await api.getAssessment(child, id);
    if (visible()) {
      setQuiz(latest);
      setMustRefresh(false);
    }
    return latest;
  }

  async function execute(key, input, visible, submitAfterSave = false) {
    try {
      const result = await api.path1Run(child, key, input);
      if (!result || !visible()) return;
      setMustRefresh(true);
      const latest = await refresh(visible);
      if (!visible()) return;
      setText('');
      if (submitAfterSave && latest.current_question_index === null && latest.status === 'in_progress') {
        await execute(submitKey, { action: 'submit_assessment', assessment_id: id }, visible);
      }
    } finally {
      if (visible()) {
        const jobs = await Promise.all([api.path1Pending(child, saveKey), api.path1Pending(child, submitKey)]);
        if (visible()) setPending(jobs.includes('pending'));
      }
    }
  }

  const resume = () => run(async (visible) => {
    await refresh(visible);
    if (!visible()) return;
    if (await api.path1Pending(child, saveKey) === 'pending') {
      await execute(saveKey, undefined, visible, true);
    } else if (await api.path1Pending(child, submitKey) === 'pending') {
      await execute(submitKey, undefined, visible);
    } else if (visible()) {
      setPending(false);
    }
  });
  useFocusEffect(useCallback(() => {
    resume();
  }, [child, id]));

  const exit = () => router.back();
  if (!quiz) return <Screen>{busy || !error
    ? <LoadingView />
    : <ErrorView error={error} onRetry={resume} onBack={exit} />}</Screen>;

  const index = quiz.current_question_index;
  const question = index === null ? null : quiz.questions[index];
  const done = quiz.status === 'submitted';
  const checking = pending || mustRefresh || error?.pending;
  const save = (skipped) => run((visible) => execute(saveKey, {
    action: 'save_answer', assessment_id: id, question_id: question.id, text: skipped ? '' : text.trim(), skipped,
  }, visible, true));
  const submit = () => run((visible) => execute(submitKey, { action: 'submit_assessment', assessment_id: id }, visible));

  return (
    <Screen scroll keyboard>
      <TopBar onExit={exit}>
        {question ? <AppText variant="caption">Question {index + 1} of {quiz.questions.length}</AppText> : null}
      </TopBar>
      <View style={{ gap: 12 }}>
        <AppText variant="display">{done ? 'All done!' : quiz.skill.name}</AppText>
        {done ? (
          <>
            <AppText variant="body">Thank you, {quiz.child_name}! You can give the device back to a grown-up.</AppText>
            <Button title="Go back" onPress={exit} />
          </>
        ) : null}
        {question && !done ? (
          <>
            <Card tone="blush"><AppText variant="body">{question.story}</AppText></Card>
            <Card><AppText variant="question">{question.question}</AppText></Card>
            {!checking && !busy ? (
              <ActivityAudio key={question.id} child={child} activity={{ assessment_id: id, question_id: question.id }}
                onTranscript={setText} onBusy={setAudioBusy} />
            ) : null}
            <AnswerBox value={text} onChangeText={setText} editable={!busy && !checking}
              placeholder="Write or review your answer" />
            <AppText variant="small" color={colors.inkMuted}>A confirmed or skipped answer is final.</AppText>
            {!checking ? (
              <View style={{ flexDirection: 'row', gap: 8 }}>
                <Button title="Skip" variant="secondary" onPress={() => save(true)} disabled={busy || audioBusy} />
                <Button title="Confirm & Next" onPress={() => save(false)}
                  disabled={!text.trim() || busy || audioBusy} style={{ flex: 1 }} />
              </View>
            ) : null}
          </>
        ) : null}
        {!question && !done && !checking ? (
          <Button title={quiz.status === 'evaluating' ? 'Retry evaluation' : 'Submit assessment'}
            onPress={submit} disabled={busy} />
        ) : null}
        {busy ? <AppText variant="body">Saving or checking your assessment…</AppText> : null}
        {error ? <AppText variant="small" color={colors.primaryDark}>{error.message}</AppText> : null}
        {checking ? <Button title="Check progress" onPress={resume} disabled={busy} /> : null}
      </View>
    </Screen>
  );
}
