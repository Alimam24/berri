import { useCallback, useState } from 'react';
import { View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { api } from '../../src/api';
import { AnswerBox, AppText, Button, Card, ErrorView, LoadingView, Screen, TopBar } from '../../src/components';
import { colors } from '../../src/theme';
import ActivityAudio from '../../src/path1/ActivityAudio';
import { useOperation } from '../../src/path1/useOperation';

export default function StoryReader() {
  const { storyId, child } = useLocalSearchParams();
  const id = Number(storyId);
  const key = 'story:' + id;
  const [story, setStory] = useState(null);
  const { run, busy, error } = useOperation();
  const [text, setText] = useState('');
  const [audioBusy, setAudioBusy] = useState(false);
  const [pending, setPending] = useState(false);

  const work = (input) => run(async (visible) => {
    try {
      const job = await api.path1Pending(child, key);
      if (!input) {
        const latest = await api.getStory(child, id);
        if (!visible()) return;
        setStory(latest);
        if (!job && latest.status !== 'new') return;
        if (!job) input = { action: 'story_progress', story_id: id };
      }
      const updated = await api.path1Run(child, key, input);
      if (updated && visible()) setStory(updated);
    } catch (failure) {
      // A submitted answer is locked in Path 1 even if evaluating it failed.
      const latest = await api.getStory(child, id).catch(() => null);
      if (latest && visible()) setStory(latest);
      throw failure;
    } finally {
      if (visible()) {
        const current = await api.path1Pending(child, key);
        if (visible()) setPending(current === 'pending');
      }
    }
  });
  useFocusEffect(useCallback(() => { work(); }, [child, id]));

  const exit = () => router.back();
  if (!story) return <Screen>{busy || !error
    ? <LoadingView />
    : <ErrorView error={error} onRetry={() => work()} onBack={exit} />}</Screen>;
  const checking = pending || error?.pending;
  const evaluated = story.status === 'answered';
  const saved = story.evaluation_status === 'pending' ? story.answer : null;
  const answer = (value) => work({ action: 'story_answer', story_id: id, text: value });

  return (
    <Screen scroll keyboard>
      <TopBar onExit={exit} />
      <View style={{ gap: 12 }}>
        <AppText variant="display">{story.skill.name}</AppText>
        <Card tone="blush"><AppText variant="body">{story.story}</AppText></Card>
        <Card><AppText variant="question">{story.question}</AppText></Card>
        {!checking && !busy ? (
          <ActivityAudio child={child} activity={{ story_id: id }}
            onTranscript={evaluated || saved ? undefined : setText} onBusy={setAudioBusy} />
        ) : null}
        {evaluated ? <AppText variant="body">All done! Your answer has been checked.</AppText> : null}
        {saved && !evaluated ? <AppText variant="body">Your confirmed answer: {saved}</AppText> : null}
        {!evaluated && !saved ? (
          <AnswerBox value={text} onChangeText={setText} editable={!checking && !busy}
            placeholder="Write or review your answer" />
        ) : null}
        {checking ? <Button title="Check progress" onPress={() => work()} disabled={busy} /> : null}
        {!checking && !evaluated && story.status === 'new' && error ? (
          <Button title="Open story again" disabled={busy} onPress={() => work({ action: 'story_progress', story_id: id })} />
        ) : null}
        {!checking && !evaluated && story.status === 'reading' ? (
          <Button title={saved ? 'Retry evaluation' : 'Confirm answer'}
            disabled={busy || audioBusy || !(saved || text.trim())} onPress={() => answer(saved || text.trim())} />
        ) : null}
        {busy ? <AppText variant="body">Checking your story activity…</AppText> : null}
        {error ? <AppText variant="small" color={colors.primaryDark}>{error.message}</AppText> : null}
      </View>
    </Screen>
  );
}
