// Child · My stories
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { Notice } from '../../../src/path1/AudioParts';
import WaitView from '../../../src/path1/WaitView';
import { shortDate } from '../../../src/path1/text';
import { useOperation } from '../../../src/path1/useOperation';
import { useRecheck } from '../../../src/path1/useRecheck';
import { useLoad } from '../../../src/useLoad';
import { AppText, Button, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors } from '../../../src/theme';
import BerriSays from '../../../src/play/BerriSays';
import SoundButton from '../../../src/play/SoundButton';
import Sticker from '../../../src/play/Sticker';
import { buzz, play } from '../../../src/play/sound';

const SKILLS = ['SK1', 'SK2'];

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
  const open = (id) => router.push(`/story/${id}?child=${childId}`);

  const openSkill = (skillId) => run(async (visible) => {
    setAttempt(skillId);
    const story = await api.path1Run(childId, 'generation:' + skillId, { action: 'new_story', skill_id: skillId });
    if (visible()) {
      setAttempt(null);
      open(story.id);
    }
  });

  // A story that was still being written when the child left.
  const resume = () => run(async (visible) => {
    for (const skill of SKILLS) {
      if (await api.path1Pending(childId, 'generation:' + skill) !== 'pending') continue;
      if (visible()) setAttempt(skill);
      const story = await api.path1Run(childId, 'generation:' + skill);
      if (visible()) setAttempt(null);
      if (story && visible()) open(story.id);
      break;
    }
  });
  useFocusEffect(useCallback(() => { resume(); }, [childId, run]));
  const writing = !!attempt && (busy || !!openError?.pending);
  useRecheck(writing, resume);

  if (loading && !data) return <Screen zone="play"><LoadingView /></Screen>;
  if (!data) return <Screen zone="play"><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  if (writing) {
    return (
      <Screen zone="play" hills={200}>
        <TopBar onExit={() => router.back()} right={<SoundButton />} />
        <WaitView title="Writing your story…" line="This can take a minute. You can leave and come back." />
      </Screen>
    );
  }

  const { overview, stories } = data;
  const cards = overview.skills.map((skill) => {
    const status = skill.assessment?.status;
    if (status === 'evaluating') return { skill, line: 'Berri is still reading your quiz' };
    if (status !== 'submitted') return null; // no quiz yet: a grown-up starts it
    const unfinished = stories.find((s) => s.skill_id === skill.id && s.status !== 'answered');
    if (unfinished) return { skill, line: unfinished.status === 'new' ? 'A new story for you' : 'Keep reading', press: () => open(unfinished.id) };
    if (skill.complete) return { skill, line: 'You finished all these stories!' };
    return { skill, line: 'A new story for you', press: () => openSkill(skill.id) };
  }).filter(Boolean);
  const finished = stories.filter((s) => s.status === 'answered');

  return (
    <Screen zone="play" hills={200} scroll>
      <TopBar onExit={() => router.back()} right={<SoundButton />} />
      <AppText variant="display">My stories</AppText>
      {cards.length ? (
        <BerriSays mood="read" size={96} style={{ marginTop: 10 }}>Pick a story. I can read it to you!</BerriSays>
      ) : (
        <BerriSays mood="hello" size={112} title="Stories are almost ready" style={{ marginTop: 24 }}>
          Ask a grown-up to start a skill quiz first. Then your stories will appear here!
        </BerriSays>
      )}
      <View style={{ gap: 14, marginTop: 18 }}>
        {cards.map(({ skill, line, press }) => (
          <Pressable
            key={skill.id}
            onPress={press && !busy ? () => { play('tap'); buzz('light'); press(); } : undefined}
            accessibilityRole="button"
            accessibilityLabel={`${skill.name}. ${line}`}
            accessibilityState={{ disabled: !press || busy }}
            style={({ pressed }) => [styles.card, !press && styles.off,
              pressed && press && { transform: [{ translateY: 5 }], borderBottomWidth: 2, marginBottom: 5 }]}
          >
            <Sticker id={skill.id} size={72} />
            <View style={{ flex: 1 }}>
              <AppText variant="caption" color={colors.primaryDark}>{skill.name}</AppText>
              <AppText variant="label" style={{ marginTop: 2 }}>{line}</AppText>
            </View>
            {press ? <Feather name="chevron-right" size={28} color={colors.primaryDark} /> : null}
          </Pressable>
        ))}
      </View>
      {openError && attempt ? (
        <View style={{ gap: 10, marginTop: 14 }}>
          <Notice icon={openError.offline ? 'wifi-off' : 'info'}>
            {openError.offline ? 'Check the Wi-Fi and try again.' : 'Berri couldn’t write this story. Try again in a moment.'}
          </Notice>
          <Button title="Try Again" icon="refresh-cw" onPress={() => openSkill(attempt)} disabled={busy} />
        </View>
      ) : null}

      {finished.length ? (
        <View style={{ gap: 10, marginTop: 24, marginBottom: 24 }}>
          <AppText variant="label" color={colors.inkMuted}>Stories I finished</AppText>
          {finished.map((s) => (
            <Pressable
              key={s.id}
              onPress={() => { play('tap'); open(s.id); }}
              accessibilityRole="button"
              style={({ pressed }) => [styles.row, pressed && { backgroundColor: colors.secondary }]}
            >
              <Feather name="check-circle" size={24} color={colors.primaryDark} />
              <AppText variant="label" style={{ flex: 1, marginLeft: 12 }}>
                {overview.skills.find((skill) => skill.id === s.skill_id)?.name || 'Story'}, {shortDate(s.created_at)}
              </AppText>
              <AppText variant="caption" color={colors.primaryDark}>Read again</AppText>
            </Pressable>
          ))}
        </View>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: 26, borderWidth: 2, borderBottomWidth: 7, borderColor: colors.line, padding: 14, gap: 14 },
  off: { backgroundColor: colors.surfaceTint, borderStyle: 'dashed', borderBottomWidth: 2, borderColor: colors.disabled },
  row: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: 18, padding: 16, minHeight: 56 },
});
