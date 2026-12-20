// Child · Story Reader (Path 1): Cover → Scenes → Your turn → Celebration, with Resume.
import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View, Pressable, Switch } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import * as Speech from 'expo-speech';
import { api } from '../../src/api';
import { prefs } from '../../src/storage';
import { useLoad } from '../../src/useLoad';
import { useLayout } from '../../src/useLayout';
import {
  AnswerBox, AppText, Button, Card, Chip, Dialog, ErrorView, IconButton, LoadingView, Screen, SteppingStones, TopBar,
} from '../../src/components';
import { colors } from '../../src/theme';
import StoryPicture from '../../src/story/StoryPicture';

const STARTERS = ['I could…', 'I would say…'];
const wordCount = (t) => t.trim().split(/\s+/).filter(Boolean).length;
const names = (chars) => chars.map((c) => c.name).join(' and ');

export default function StoryReader() {
  const { storyId, child } = useLocalSearchParams();
  const layout = useLayout();
  const { data: story, error, loading, reload, setData } = useLoad(() => api.getStory(child, storyId), [storyId]);

  // view: cover | scene | question | celebration
  const [view, setView] = useState('cover');
  const [scene, setScene] = useState(0);
  const [showResume, setShowResume] = useState(false);
  const [readAloud, setReadAloud] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [answer, setAnswer] = useState('');
  const [nudge, setNudge] = useState(null); // null | 'empty' | 'short'
  const [nudged, setNudged] = useState(false);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState('');
  const prepared = useRef(false);

  useEffect(() => {
    prefs.readAloud().then(setReadAloud);
    return () => Speech.stop();
  }, []);

  useEffect(() => {
    if (!story || prepared.current) return;
    prepared.current = true;
    if (story.status === 'reading' && story.current_scene > 0) setShowResume(true);
    if (story.answer) setAnswer(story.answer);
  }, [story]);

  // Read the scene aloud when read-aloud is on.
  useEffect(() => {
    Speech.stop();
    setSpeaking(false);
    if (view === 'scene' && readAloud && story) speak(story.scenes[scene].text);
  }, [view, scene, readAloud]);

  if (loading && !story) return <Screen><LoadingView /></Screen>;
  if (error && !story) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const total = story.scenes.length;
  const answered = story.status === 'answered';

  function speak(text) {
    Speech.stop();
    setSpeaking(true);
    Speech.speak(text, {
      language: 'en',
      rate: 0.9,
      onDone: () => setSpeaking(false),
      onStopped: () => setSpeaking(false),
      onError: () => setSpeaking(false),
    });
  }

  const saveProgress = (n) => {
    if (!answered) api.storyProgress(child, storyId, n).catch(() => {}); // best effort
  };

  const goScene = (n) => {
    setScene(n);
    setView('scene');
    saveProgress(n);
  };

  const toQuestion = () => {
    setView(answered ? 'celebration' : 'question');
    saveProgress(total);
  };

  const exit = () => {
    Speech.stop();
    router.back();
  };

  const share = async () => {
    if (!answer.trim()) {
      setNudge('empty');
      return;
    }
    if (wordCount(answer) < 3 && !nudged) {
      setNudge('short');
      setNudged(true); // the button stays active: a second tap shares
      return;
    }
    setSending(true);
    setSendError('');
    try {
      const updated = await api.storyAnswer(child, storyId, answer.trim());
      setData(updated);
      setView('celebration');
    } catch (e) {
      setSendError(e.offline ? 'Your idea is still here. Check the Wi-Fi and try again.' : e.message);
    } finally {
      setSending(false);
    }
  };

  // ---------- Cover ----------
  if (view === 'cover') {
    return (
      <Screen>
        <TopBar onExit={exit} />
        <View style={{ flex: 1, justifyContent: 'center' }}>
          <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
            <Chip label={story.skill.name} />
            <Chip tone="tint" label={`${total} short parts · 1 question`} />
          </View>
          <AppText variant="display" style={{ marginTop: 12, fontSize: layout.isTablet ? 40 : 30, lineHeight: layout.isTablet ? 48 : 36 }}>
            {story.title}
          </AppText>
          <View style={{ marginTop: 16 }}>
            <StoryPicture characters={story.characters} mood="happy" maxHeight={layout.isLandscape ? 200 : undefined} />
          </View>
          <AppText variant="label" color={colors.inkMuted} style={{ marginTop: 10 }}>
            Starring {names(story.characters)}
          </AppText>
          <View style={styles.toggleRow}>
            <Feather name="volume-2" size={24} color={colors.primaryDark} />
            <AppText variant="label" style={{ flex: 1, marginLeft: 10 }}>
              Read the story to me
            </AppText>
            <Switch
              value={readAloud}
              onValueChange={(v) => {
                setReadAloud(v);
                prefs.setReadAloud(v);
              }}
              trackColor={{ true: colors.primary, false: colors.ink400 }}
              thumbColor="#FFFFFF"
              accessibilityLabel="Read the story to me"
            />
          </View>
        </View>
        <View style={{ paddingBottom: 16 }}>
          <Button title={answered ? 'Read it again' : 'Start reading'} icon="book-open" onPress={() => goScene(0)} />
        </View>
        <Dialog
          visible={showResume}
          title="Welcome back!"
          message={`You stopped at part ${Math.min(story.current_scene + 1, total)} of ${story.title}. Want to keep going?`}
          safeLabel="Keep reading"
          onSafe={() => {
            setShowResume(false);
            if (story.current_scene >= total) toQuestion();
            else goScene(story.current_scene);
          }}
          otherLabel="Start from the beginning"
          onOther={() => {
            setShowResume(false);
            goScene(0);
          }}
        >
          <View style={{ marginTop: 16 }}>
            <SteppingStones count={total} current={Math.min(story.current_scene, total)} />
          </View>
        </Dialog>
      </Screen>
    );
  }

  // ---------- Scene ----------
  if (view === 'scene') {
    const s = story.scenes[scene];
    const last = scene === total - 1;
    const sideBySide = layout.isLandscape;
    const picture = <StoryPicture characters={story.characters} mood={s.mood} maxHeight={sideBySide ? layout.height * 0.6 : layout.height * 0.32} />;
    const words = (
      <View style={{ flex: sideBySide ? 1 : undefined }}>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: sideBySide ? 0 : 16 }}>
          <Chip label={story.skill.name} />
          <AppText variant="caption" color={colors.inkMuted}>
            Part {scene + 1} of {total}
          </AppText>
        </View>
        <AppText variant="body" style={{ marginTop: 12 }}>
          {s.text}
        </AppText>
      </View>
    );
    return (
      <Screen wide={sideBySide}>
        <TopBar
          onExit={exit}
          right={
            <IconButton
              icon={speaking ? 'pause' : 'volume-2'}
              label={speaking ? 'Pause reading' : 'Read this part to me'}
              active={speaking}
              onPress={() => (speaking ? Speech.stop() : speak(s.text))}
            />
          }
        >
          <SteppingStones count={total} current={scene} />
        </TopBar>
        <View style={[{ flex: 1, justifyContent: 'center' }, sideBySide && { flexDirection: 'row', alignItems: 'center', gap: 24 }]}>
          <View style={sideBySide ? { flex: 1 } : undefined}>{picture}</View>
          {words}
        </View>
        <View style={styles.navRow}>
          <Button
            title="Back"
            variant="secondary"
            icon="arrow-left"
            onPress={() => (scene === 0 ? setView('cover') : goScene(scene - 1))}
            style={{ flex: 1 }}
          />
          <Button
            title={last ? 'Your turn' : 'Next'}
            icon={last ? 'flag' : 'arrow-right'}
            onPress={() => (last ? toQuestion() : goScene(scene + 1))}
            style={{ flex: 1 }}
          />
        </View>
      </Screen>
    );
  }

  // ---------- Question ----------
  if (view === 'question') {
    return (
      <Screen scroll keyboard wide={layout.isTablet && layout.isLandscape}>
        <TopBar onExit={exit}>
          <SteppingStones count={total} current={total} />
        </TopBar>
        <AppText variant="title">Your turn!</AppText>
        <Card tone="blush" style={{ marginTop: 12 }}>
          <AppText variant="question">{story.question}</AppText>
        </Card>
        <Button title="Read the story again" variant="text" icon="rotate-ccw" onPress={() => goScene(0)} style={{ marginTop: 4 }} />
        <AppText variant="label" style={{ marginTop: 8, marginBottom: 8 }}>
          Your idea
        </AppText>
        <View style={{ flexDirection: 'row', gap: 8, marginBottom: 10 }}>
          {STARTERS.map((st) => (
            <Pressable
              key={st}
              onPress={() => {
                setAnswer(answer.trim() ? `${answer.trim()} ${st.replace('…', '')}` : st.replace('…', ' '));
                setNudge(null);
              }}
              accessibilityRole="button"
              accessibilityLabel={`Start with ${st}`}
              style={({ pressed }) => [styles.starter, pressed && { backgroundColor: colors.blush200 }]}
            >
              <AppText variant="caption" color={colors.primaryDark}>
                {st}
              </AppText>
            </Pressable>
          ))}
        </View>
        <AnswerBox
          value={answer}
          onChangeText={(t) => {
            setAnswer(t);
            setNudge(null);
          }}
          placeholder="Type your idea"
        />
        {nudge ? (
          <Card tone="blush" style={{ marginTop: 12, padding: 16 }}>
            <AppText variant="label" color={colors.primaryDark}>
              {nudge === 'empty' ? 'Ready when you are!' : 'Great start!'}
            </AppText>
            <AppText variant="small" style={{ marginTop: 4 }}>
              {nudge === 'empty'
                ? 'What’s one thing you could try? One or two sentences is perfect.'
                : 'Can you add a little more? Try finishing: “I would… because…”'}
            </AppText>
          </Card>
        ) : null}
        {sendError ? (
          <AppText variant="small" color={colors.primaryDark} style={{ marginTop: 8 }}>
            {sendError}
          </AppText>
        ) : null}
        <View style={{ marginTop: 20 }}>
          <Button title="Share my idea" icon="send" onPress={share} loading={sending} />
        </View>
      </Screen>
    );
  }

  // ---------- Celebration ----------
  return (
    <Screen scroll>
      <View style={{ alignItems: 'center', marginTop: 32 }}>
        <View style={styles.badge}>
          <Feather name="star" size={52} color={colors.primary} />
        </View>
        <AppText variant="display" center style={{ marginTop: 16 }}>
          You thought it through!
        </AppText>
        <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 8 }}>
          {names(story.characters)} found their way, and you found your own.
        </AppText>
      </View>
      <Card style={{ marginTop: 20 }}>
        <AppText variant="label" color={colors.primaryDark}>
          Your idea
        </AppText>
        <AppText variant="body" style={{ marginTop: 6 }}>
          “{story.answer || answer}”
        </AppText>
      </Card>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 16, justifyContent: 'center' }}>
        <Chip icon="check" label={`Read all ${total} parts`} />
        <Chip icon="clock" label="Took your time" />
        <Chip icon="message-circle" label="Shared your idea" />
      </View>
      <View style={[{ marginTop: 28, gap: 12 }, layout.isTablet && { flexDirection: 'row' }]}>
        <Button title="Back to my stories" onPress={exit} style={layout.isTablet ? { flex: 1 } : undefined} />
        <Button title="Read it again" variant="secondary" icon="rotate-ccw" onPress={() => goScene(0)} style={layout.isTablet ? { flex: 1 } : undefined} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  toggleRow: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: 18, padding: 12, marginTop: 16, minHeight: 56 },
  navRow: { flexDirection: 'row', gap: 12, paddingBottom: 16, paddingTop: 12 },
  starter: { backgroundColor: colors.secondary, borderRadius: 999, paddingHorizontal: 14, minHeight: 44, justifyContent: 'center' },
  badge: { width: 112, height: 112, borderRadius: 56, backgroundColor: colors.secondary, alignItems: 'center', justifyContent: 'center' },
});
