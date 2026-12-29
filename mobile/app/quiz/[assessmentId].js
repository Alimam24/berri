// Child · The skill quiz. Six questions, one page each. The server decides which question is next.
// This is an assessment: Berri, praise and special sounds never appear beside a question.
import { useCallback, useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { api, API_URL } from '../../src/api';
import { useAccount } from '../../src/auth';
import { activityDrafts } from '../../src/storage';
import { useLocalDraft } from '../../src/useLocalDraft';
import { DraftExit, DraftStatus } from '../../src/path1/DraftExit';
import {
  AnswerBox, AppText, Button, Card, Chip, Dialog, ErrorView, LoadingView, Screen, TopBar,
} from '../../src/components';
import { colors } from '../../src/theme';
import { ListenButton, Notice, RecordButton, RecordingPanel, audioMessage } from '../../src/path1/AudioParts';
import WaitView from '../../src/path1/WaitView';
import { addTranscript } from '../../src/path1/text';
import { useActivityAudio } from '../../src/path1/useActivityAudio';
import { useOperation } from '../../src/path1/useOperation';
import { useRecheck } from '../../src/path1/useRecheck';
import Berri from '../../src/play/Berri';
import SoundButton from '../../src/play/SoundButton';
import { buzz, play } from '../../src/play/sound';

export default function Quiz() {
  const { assessmentId, child } = useLocalSearchParams();
  const id = Number(assessmentId);
  const account = useAccount();
  const draftKey = (questionId) => account && child && questionId != null
    ? activityDrafts.key(API_URL, account, child, 'quiz', id, questionId) : null;
  const saveKey = 'quiz-save:' + id;
  const submitKey = 'quiz-submit:' + id;
  const [quiz, setQuiz] = useState(null);
  const [mustRefresh, setMustRefresh] = useState(false);
  const { busy, error, run } = useOperation();
  const [leaving, setLeaving] = useState(false);
  const [pending, setPending] = useState(null); // null | 'save' | 'submit': sent, but no result yet
  const [started, setStarted] = useState(false);
  const [confirmSkip, setConfirmSkip] = useState(false);
  const lastWords = useRef(null); // the last recording's words, so "Record again" replaces only those
  const wasOpen = useRef(false);

  async function refresh(visible) {
    const latest = await api.getAssessment(child, id);
    for (const questionId of [...Object.keys(latest.answers), ...latest.skipped_questions]) {
      const key = draftKey(questionId);
      if (key) activityDrafts.clear(key).catch(() => {});
    }
    if (visible()) {
      if (latest.status !== 'submitted') wasOpen.current = true;
      setQuiz(latest);
      setMustRefresh(false);
    }
    return latest;
  }

  async function readPending(visible) {
    const [save, submit] = await Promise.all([api.path1Pending(child, saveKey), api.path1Pending(child, submitKey)]);
    if (visible()) setPending(save === 'pending' ? 'save' : submit === 'pending' ? 'submit' : null);
  }

  async function execute(key, input, visible, submitAfterSave = false) {
    try {
      const result = await api.path1Run(child, key, input);
      if (!result || !visible()) return;
      setMustRefresh(true);
      lastWords.current = null;
      const latest = await refresh(visible);
      if (!visible()) return;
      if (submitAfterSave && latest.current_question_index === null && latest.status === 'in_progress') {
        await execute(submitKey, { action: 'submit_assessment', assessment_id: id }, visible);
      }
    } catch (failure) {
      // Refused for good, for example answered on another device: show where the server is now.
      if (!failure.pending && visible()) await refresh(visible).catch(() => {});
      throw failure;
    } finally {
      if (visible()) await readPending(visible);
    }
  }

  const resume = () => run(async (visible) => {
    // Look for unfinished work first, so a question whose answer is on its way never opens again.
    await readPending(visible);
    if (!visible()) return;
    const save = await api.path1Pending(child, saveKey) === 'pending';
    if (!save || !quiz) await refresh(visible);
    if (!visible()) return;
    if (save) {
      await execute(saveKey, undefined, visible, true);
    } else if (await api.path1Pending(child, submitKey) === 'pending') {
      await execute(submitKey, undefined, visible);
    }
  });
  useFocusEffect(useCallback(() => {
    resume();
  }, [child, id]));
  useRecheck(pending === 'submit', resume);

  const index = quiz ? quiz.current_question_index : null;
  const question = quiz && index !== null ? quiz.questions[index] : null;
  const draft = useLocalDraft(draftKey(question?.id), '');
  const { value: text, update: setText } = draft;
  const done = quiz?.status === 'submitted';
  const checking = !!pending || mustRefresh || !!error?.pending;
  const locked = busy || checking;
  const audio = useActivityAudio({
    child,
    activity: { assessment_id: id, question_id: question?.id },
    enabled: !!question && draft.ready && !locked,
    onTranscript: (words) => {
      const previous = lastWords.current;
      setText((now) => addTranscript(now, previous, words));
      lastWords.current = words;
    },
  });

  useEffect(() => {
    if (!done || !wasOpen.current) return;
    wasOpen.current = false;
    play('celebrate'); // the same whatever was answered or skipped
    buzz('success');
  }, [done]);

  const exit = () => router.canGoBack() ? router.back() : router.replace(`/child/${child}`);
  const leaveQuestion = () => text && !locked ? setLeaving(true) : exit();
  const save = (skipped) => {
    setConfirmSkip(false);
    audio.cancel();
    run((visible) => execute(saveKey, {
      action: 'save_answer', assessment_id: id, question_id: question.id, text: skipped ? '' : text.trim(), skipped,
    }, visible, true));
  };
  const submit = () => run((visible) => execute(submitKey, { action: 'submit_assessment', assessment_id: id }, visible));

  // ---------- Loading ----------
  if (!quiz) {
    return (
      <Screen zone="quiz">
        {busy || !error ? <LoadingView /> : <ErrorView error={error} onRetry={resume} onBack={exit} />}
      </Screen>
    );
  }

  // ---------- Finished ----------
  if (done) {
    return (
      <Screen zone="quiz">
        <WaitView mood="cheer" dots={false} title="All done!" line={`Thank you, ${quiz.child_name}! You can give the device back to a grown-up.`}>
          <Button title="I’m finished" onPress={() => router.dismissTo('/child/' + child)} />
        </WaitView>
      </Screen>
    );
  }

  // ---------- No question left: sending, being checked, or not sent yet ----------
  if (!question) {
    if (busy || pending === 'submit') {
      return (
        <Screen zone="quiz">
          <TopBar onExit={exit} />
          <WaitView title="Reading your answers…" line="This can take a minute. You can leave and come back." />
        </Screen>
      );
    }
    const evaluating = quiz.status === 'evaluating';
    return (
      <Screen zone="quiz">
        <TopBar onExit={exit} />
        <WaitView mood="sleep" dots={false} title="Your answers are saved"
          line={evaluating ? 'Berri couldn’t finish reading them. Try again in a moment.'
            : 'We still need to send the quiz. Check the Wi-Fi and try again.'}>
          <Button title={evaluating ? 'Try again' : 'Send my quiz'} icon={evaluating ? 'refresh-cw' : 'send'}
            onPress={checking ? resume : submit} />
        </WaitView>
      </Screen>
    );
  }

  // ---------- Start: shown once, before the first question ----------
  const total = quiz.questions.length;
  const untouched = index === 0 && !Object.keys(quiz.answers).length && !quiz.skipped_questions.length;
  if (untouched && !started && !checking) {
    return (
      <Screen zone="quiz" scroll>
        <TopBar onExit={exit} right={<SoundButton />} />
        <View style={{ flexGrow: 1, justifyContent: 'center', alignItems: 'center', paddingVertical: 16 }}>
          <Berri mood="hello" size={130} />
          <AppText variant="display" center style={{ marginTop: 14 }}>Hi {quiz.child_name}!</AppText>
          <Chip label={quiz.skill.name} style={{ alignSelf: 'center', marginTop: 10 }} />
          <AppText variant="body" center style={{ marginTop: 12 }}>
            {total} short questions. There are no wrong answers.
          </AppText>
          <Card style={{ marginTop: 16 }}>
            <AppText variant="small" center>
              You can type, record your answer, or skip. Once you confirm or skip, you can’t go back.
            </AppText>
          </Card>
        </View>
        <Button title="Let’s start" icon="arrow-right" onPress={() => setStarted(true)} disabled={busy} style={{ marginBottom: 16 }} />
      </Screen>
    );
  }

  // ---------- One question ----------
  const voice = audioMessage(audio.error);
  return (
    <Screen zone="quiz" scroll keyboard key={question.id}>
      <TopBar onExit={leaveQuestion} exitLabel="Leave quiz">
        <AppText variant="caption" color={colors.inkMuted}>Question {index + 1} of {total}</AppText>
      </TopBar>
      <View style={styles.steps} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
        {quiz.questions.map((q, i) => (
          <View key={q.id} style={[styles.step, i <= index && { backgroundColor: colors.primary }]} />
        ))}
      </View>

      <AppText variant="body" style={{ marginTop: 14, marginBottom: 10 }}>{question.story}</AppText>
      <ListenButton audio={audio} part="story" disabled={locked} />
      <Card style={{ marginTop: 16, padding: 18, gap: 10 }}>
        <AppText variant="question">{question.question}</AppText>
        <ListenButton audio={audio} part="question" disabled={locked} />
      </Card>

      <AppText variant="label" style={{ marginTop: 16, marginBottom: 8 }}>Your answer</AppText>
      {audio.micBusy ? <RecordingPanel audio={audio} /> : (
        <>
          <AnswerBox value={text} onChangeText={setText} editable={draft.ready && !locked} placeholder="Type or record your answer" />
          {draft.ready && !locked ? (
            <View style={{ marginTop: 10 }}>
              <RecordButton audio={audio} title={lastWords.current ? 'Record again' : 'Record my answer'} />
            </View>
          ) : null}
          <DraftStatus draft={draft} />
        </>
      )}
      {voice && !locked ? <View style={{ marginTop: 10 }}><Notice icon="mic-off" title={voice[0]}>{voice[1]}</Notice></View> : null}
      {checking && !busy ? (
        <View style={{ marginTop: 10 }}>
          <Notice icon="wifi-off">
            {text ? 'Your answer is still here. Check the Wi-Fi and try again.' : 'Your last answer is still being saved. Check the Wi-Fi and try again.'}
          </Notice>
        </View>
      ) : error && !busy ? (
        <View style={{ marginTop: 10 }}>
          <Notice>{error.offline ? 'Your answer is still here. Check the Wi-Fi and try again.' : error.message}</Notice>
        </View>
      ) : null}

      <View style={{ flex: 1, minHeight: 20 }} />
      <View style={styles.actions}>
        <Button title="Skip" variant="secondary" disabled={!draft.ready || locked || audio.micBusy}
          onPress={() => (text.trim() ? setConfirmSkip(true) : save(true))} style={{ width: 104, alignSelf: 'auto' }} />
        {checking ? (
          <Button title="Try again" icon="refresh-cw" loading={busy} onPress={resume} style={{ flex: 1, paddingHorizontal: 12 }} />
        ) : (
          <Button title="Confirm & Next" icon="check" loading={busy} disabled={!text.trim() || audio.micBusy}
            onPress={() => save(false)} style={{ flex: 1, paddingHorizontal: 12 }} />
        )}
      </View>
      <Dialog
        visible={confirmSkip}
        title="Skip this question?"
        message="The words you wrote won’t be saved, and you can’t come back to it."
        safeLabel="Keep writing"
        onSafe={() => setConfirmSkip(false)}
        otherLabel="Yes, skip it"
        onOther={() => save(true)}
      />
      <DraftExit draft={draft} visible={leaving} onCancel={() => setLeaving(false)}
        onLeave={() => { setLeaving(false); exit(); }} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  steps: { flexDirection: 'row', gap: 6 },
  step: { flex: 1, height: 8, borderRadius: 4, backgroundColor: colors.secondary },
  actions: { flexDirection: 'row', gap: 12, alignItems: 'center', paddingBottom: 16 },
});
