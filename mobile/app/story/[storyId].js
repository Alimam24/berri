// Child · One story on one page: read it, answer it, share it.
import { useCallback, useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { api, API_URL } from '../../src/api';
import { useAccount } from '../../src/auth';
import { activityDrafts } from '../../src/storage';
import { useLocalDraft } from '../../src/useLocalDraft';
import { DraftExit, DraftStatus } from '../../src/path1/DraftExit';
import {
  AnswerBox, AppText, Button, Card, Chip, ErrorView, LoadingView, Screen, TopBar,
} from '../../src/components';
import { colors } from '../../src/theme';
import { useLayout } from '../../src/useLayout';
import { useLoad } from '../../src/useLoad';
import { ListenButton, Notice, RecordButton, RecordingPanel, audioMessage } from '../../src/path1/AudioParts';
import WaitView from '../../src/path1/WaitView';
import { addTranscript, shortDate, wordCount } from '../../src/path1/text';
import { useActivityAudio } from '../../src/path1/useActivityAudio';
import { useOperation } from '../../src/path1/useOperation';
import { useRecheck } from '../../src/path1/useRecheck';
import { Confetti } from '../../src/problem/FlowParts';
import Backdrop from '../../src/play/Backdrop';
import Berri from '../../src/play/Berri';
import BerriSays from '../../src/play/BerriSays';
import { NewSticker } from '../../src/play/Celebrate';
import SoundButton from '../../src/play/SoundButton';
import { buzz, play } from '../../src/play/sound';
import { newMeasuredStickerFor, newStickerFor, subskillOf } from '../../src/play/stickers';

const STARTERS = ['I could…', 'I would say…'];
const STICKER_DELAY = 1700; // lets the celebration sound finish first

export default function StoryReader() {
  const { storyId, child } = useLocalSearchParams();
  const layout = useLayout();
  const id = Number(storyId);
  const key = 'story:' + id;
  const account = useAccount();
  const draftKey = account && child ? activityDrafts.key(API_URL, account, child, 'story', id) : null;
  const draft = useLocalDraft(draftKey, '');
  const { value: text, update: setText } = draft;
  const [story, setStory] = useState(null);
  const { run, busy, error } = useOperation();
  const [leaving, setLeaving] = useState(false);
  const [pending, setPending] = useState(false);
  const [nudge, setNudge] = useState(null); // null | 'empty' | 'short'
  const nudged = useRef(false);
  const lastWords = useRef(null);
  const [sending, setSending] = useState(false);
  const [celebrating, setCelebrating] = useState(false);
  const [sticker, setSticker] = useState(null);
  const { data: stickerProgress } = useLoad(() => api.childProgress(child), [child]);
  const stickerBaseline = useRef(null);

  const work = (input) => run(async (visible) => {
    let sent = input?.action === 'story_answer'; // did this visit finish the story, or was it finished before?
    const show = (latest) => {
      if (draftKey && latest.status === 'answered') activityDrafts.clear(draftKey).catch(() => {});
      if (!visible()) return;
      setStory(latest);
      if (sent && latest.status === 'answered') setCelebrating(true);
    };
    try {
      const job = await api.path1Pending(child, key);
      if (visible()) setPending(job === 'pending');
      if (!input) {
        const latest = await api.getStory(child, id);
        sent = !!job && !!latest.answer;
        show(latest);
        if (!visible()) return;
        if (!job && latest.status !== 'new') return;
        if (!job) input = { action: 'story_progress', story_id: id };
      }
      const updated = await api.path1Run(child, key, input);
      if (updated) {
        sent = true; // only this visit's own answer can turn it into "answered" here
        show(updated);
      }
    } catch (failure) {
      // A submitted answer is locked in Path 1 even if evaluating it failed.
      const latest = await api.getStory(child, id).catch(() => null);
      if (latest) show(latest);
      throw failure;
    } finally {
      if (visible()) {
        const current = await api.path1Pending(child, key);
        if (visible()) setPending(current === 'pending');
      }
    }
  });
  useFocusEffect(useCallback(() => { work(); }, [child, id]));

  const answered = story?.status === 'answered';
  const saved = !answered && story?.evaluation_status === 'pending' ? story.answer : null;
  const checking = pending || !!error?.pending;
  useRecheck(checking && !!saved, () => work());

  const canAnswer = !!story && !answered && !saved;
  const opening = story?.status === 'new'; // telling the server it was opened; writing can start already
  const locked = (busy || checking) && !opening;
  const audio = useActivityAudio({
    child,
    activity: { story_id: id },
    // Listening is fine while the story is only being opened, or read again.
    enabled: !!story && !celebrating && !saved && !(canAnswer && (locked || !draft.ready)),
    onTranscript: (words) => {
      const previous = lastWords.current;
      setText((now) => addTranscript(now, previous, words));
      lastWords.current = words;
      setNudge(null);
    },
  });

  // Celebrate at once. The sticker follows, if this is the first finished story for its subskill.
  useEffect(() => {
    if (!celebrating) return undefined;
    let alive = true;
    play('celebrate');
    buzz('success');
    const pause = new Promise((resolve) => setTimeout(resolve, STICKER_DELAY));
    const earned = subskillOf(story)
      ? api.listStories(child).then((stories) => newStickerFor(story, stories))
      : api.childProgress(child).then((after) => newMeasuredStickerFor(story, stickerBaseline.current, after));
    Promise.all([earned, pause])
      .then(([id]) => alive && setSticker(id))
      .catch(() => {}); // the sticker is in the book either way
    return () => { alive = false; };
  }, [celebrating]);

  const exit = () => router.dismissTo(`/child/${child}/stories`);
  const leaveStory = () => canAnswer && text && !locked ? setLeaving(true) : exit();
  const send = (value) => {
    if (!sending) stickerBaseline.current = stickerProgress;
    setSending(true);
    return work({ action: 'story_answer', story_id: id, text: value });
  };
  const share = () => {
    if (!text.trim()) return setNudge('empty');
    if (wordCount(text) < 3 && !nudged.current) {
      nudged.current = true; // a second tap shares
      return setNudge('short');
    }
    setNudge(null);
    audio.cancel();
    return send(text.trim());
  };

  // ---------- Loading ----------
  if (!story) {
    return (
      <Screen zone="play">
        {busy || !error ? <LoadingView /> : <ErrorView error={error} onRetry={() => work()} onBack={exit} />}
      </Screen>
    );
  }

  // ---------- Shared: Berri is reading it, or could not finish ----------
  if (saved || (sending && busy && !answered)) {
    const waiting = busy || checking;
    return (
      <Screen zone="play" hills={200}>
        <TopBar onExit={exit} right={<SoundButton />} />
        {waiting ? (
          <WaitView title="Reading your idea…" line="This can take a minute. You can leave and come back." />
        ) : (
          <WaitView mood="sleep" dots={false} title="Your idea is saved" line="Berri couldn’t finish reading it. Try again in a moment.">
            <Button title="Try again" icon="refresh-cw" onPress={() => send(saved)} />
          </WaitView>
        )}
      </Screen>
    );
  }

  // ---------- Celebration ----------
  if (celebrating) {
    return (
      <Screen zone="play" hills scroll>
        <Confetti width={layout.width} />
        <TopBar right={<SoundButton />} />
        <View style={{ alignItems: 'center' }}>
          <Berri mood="cheer" size={138} />
          <AppText variant="display" center style={{ marginTop: 8 }}>You thought it through!</AppText>
          <AppText variant="small" color={colors.inkMuted} center style={{ marginTop: 4 }}>Thank you for sharing your idea.</AppText>
        </View>
        <MyIdea text={story.answer} />
        {sticker ? <View style={{ marginTop: 12 }}><NewSticker id={sticker} /></View> : null}
        <View style={{ flex: 1, minHeight: 20 }} />
        <View style={{ gap: 12, paddingBottom: 16 }}>
          <Button title="Back to my stories" onPress={exit} />
          <Button title="Read it again" variant="secondary" icon="rotate-ccw" onPress={() => setCelebrating(false)} />
        </View>
      </Screen>
    );
  }

  // ---------- The story ----------
  const voice = audioMessage(audio.error);
  return (
    <Screen zone="play" scroll keyboard>
      <TopBar onExit={leaveStory} exitLabel="Leave story" right={<SoundButton />}><Chip label={story.skill.name} style={{ alignSelf: 'center' }} /></TopBar>
      <View style={styles.band}>
        <Backdrop height={110} />
        <Berri mood="read" size={104} />
      </View>
      {answered ? (
        <AppText variant="caption" color={colors.inkMuted} style={{ marginTop: 14 }}>
          Your finished story from {shortDate(story.created_at)}
        </AppText>
      ) : null}
      <AppText variant="body" style={{ marginTop: 14, marginBottom: 10 }}>{story.story}</AppText>
      <ListenButton audio={audio} part="story" />
      <Card tone="blush" style={{ marginTop: 18, padding: 18, gap: 10 }}>
        <AppText variant="question">{story.question}</AppText>
        <ListenButton audio={audio} part="question" />
      </Card>

      {answered ? (
        <>
          <MyIdea text={story.answer} />
          <View style={{ flex: 1, minHeight: 20 }} />
          <Button title="Back to my stories" onPress={exit} style={{ marginBottom: 16 }} />
        </>
      ) : (
        <>
          <AppText variant="label" style={{ marginTop: 18, marginBottom: 8 }}>Your idea</AppText>
          {audio.micBusy ? <RecordingPanel audio={audio} /> : (
            <>
              {!text && !locked ? (
                <View style={styles.starters}>
                  {STARTERS.map((starter) => (
                    <Pressable key={starter} accessibilityRole="button" accessibilityLabel={`Start with: ${starter}`}
                      onPress={() => { play('tap'); setNudge(null); setText(starter.replace('…', ' ')); }}
                      style={({ pressed }) => [styles.starter, pressed && { backgroundColor: colors.blush200 }]}>
                      <AppText variant="caption" color={colors.primaryDark}>{starter}</AppText>
                    </Pressable>
                  ))}
                </View>
              ) : null}
              <AnswerBox value={text} onChangeText={(t) => { setText(t); setNudge(null); }}
                editable={draft.ready && !locked} placeholder="Type or record your idea" />
                <DraftStatus draft={draft} />
              {!locked ? (
                <View style={{ marginTop: 10 }}>
                  <RecordButton audio={audio} title={lastWords.current ? 'Record again' : 'Record my idea'} />
                </View>
              ) : null}
            </>
          )}
          {nudge ? (
            <BerriSays mood={nudge === 'empty' ? 'hello' : 'think'} title={nudge === 'empty' ? 'Ready when you are!' : 'Great start!'} style={styles.says}>
              {nudge === 'empty'
                ? 'What’s one thing you could try? One or two sentences is perfect.'
                : 'Can you add a little more? Try finishing: “I would… because…”'}
            </BerriSays>
          ) : voice ? (
            <BerriSays mood="hello" title={voice[0]} style={styles.says}>{voice[1]}</BerriSays>
          ) : lastWords.current && text.includes(lastWords.current) && !audio.micBusy && !locked ? (
            <BerriSays mood="read" title="Check the words" style={styles.says}>Did I write it right? You can change anything.</BerriSays>
          ) : null}
          {error && !busy ? (
            <View style={{ marginTop: 12 }}>
              <Notice icon={error.pending || error.offline ? 'wifi-off' : 'info'}>
                {!error.pending && !error.offline ? error.message
                  : text ? 'Your idea is still here. Check the Wi-Fi and try again.' : 'Check the Wi-Fi and try again.'}
              </Notice>
            </View>
          ) : null}
          <View style={{ flex: 1, minHeight: 20 }} />
          {!busy && (checking || (opening && error)) ? (
            <Button title="Try again" icon="refresh-cw" onPress={() => work()} style={{ marginBottom: 16 }} />
          ) : (
            <Button title="Share my idea" icon="send" onPress={share} disabled={!draft.ready || opening || audio.micBusy || locked}
              style={{ marginBottom: 16 }} />
          )}
        </>
      )}
      <DraftExit draft={draft} visible={leaving} onCancel={() => setLeaving(false)}
        onLeave={() => { setLeaving(false); exit(); }} />
    </Screen>
  );
}

function MyIdea({ text }) {
  return (
    <Card style={{ marginTop: 16, padding: 16 }}>
      <AppText variant="caption" color={colors.primaryDark}>Your idea</AppText>
      <AppText variant="small" style={{ marginTop: 4 }}>“{text}”</AppText>
    </Card>
  );
}

const styles = StyleSheet.create({
  band: { height: 128, borderRadius: 26, overflow: 'hidden', backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'flex-end', marginTop: 4 },
  starters: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 },
  starter: { backgroundColor: colors.secondary, borderRadius: 999, paddingHorizontal: 14, minHeight: 48, justifyContent: 'center' },
  says: { marginTop: 16 },
});
