import { useState } from 'react';
import { Modal, StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../../src/api';
import { useLoad } from '../../../src/useLoad';
import { useLayout } from '../../../src/useLayout';
import { AppText, Button, Dialog, ErrorView, IconButton, LoadingView, Screen, TopBar } from '../../../src/components';
import { drafts } from '../../../src/storage';
import { colors, space } from '../../../src/theme';
import { DrawingPreview } from '../../../src/problem/DrawingCanvas';
import ChallengeLevelMap from '../../../src/problem/ChallengeLevelMap';
import { nextSignal } from '../../../src/problem/signals';
import { drawingRoutes } from '../../../src/problem/routes';
import { worksheetId } from '../../../src/problem/execution';
import { PICTURE_H, PICTURE_W } from '../../../src/problem/strokes';
import SoundButton from '../../../src/play/SoundButton';

export default function Progress() {
  const { childId, fromDrawing, entry, home, focus } = useLocalSearchParams();
  const routes = drawingRoutes(childId, entry ?? home);
  const { width, height, pagePadding } = useLayout();
  const { data, error, loading, reload } = useLoad(async () => {
    const progress = await api.challengeProgress(childId);
    const [firstDraft, firstPending] = await Promise.all([
      drafts.load(childId), api.pendingDrawing(childId).catch(() => null),
    ]);
    const replayStates = await Promise.all(progress.items.filter((item) => item.status === 'done').map(async (item) => {
      const [draft, pending] = await Promise.all([
        drafts.load(childId, item.id), api.pendingDrawing(childId, item.id).catch(() => null),
      ]);
      return [item.id, { draft: !!draft?.strokes?.length, pending: !!pending }];
    }));
    const outcomes = progress.items.some((item) => item.status === 'done' && !item.best_outcome)
      ? await api.challengeOutcomes(childId).catch(() => ({})) : {};
    const resumeId = firstPending?.current?.challenge?.id || (firstDraft?.strokes?.length ? firstDraft.challengeId : null);
    return { ...progress, replayStates: Object.fromEntries(replayStates), resumeId, outcomes };
  }, [childId], { reloadOnFocus: true });
  const [enlarged, setEnlarged] = useState(null);
  const [restart, setRestart] = useState(null);
  const [selectedLevel, setSelectedLevel] = useState(null);

  if (loading && !data) return <Screen zone="play"><LoadingView /></Screen>;
  if (error && !data) return <Screen zone="play"><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const next = data.items.find((item) => item.status === 'up_next');
  const allDone = !next;
  const previewWidth = Math.min(width - pagePadding * 2, (height - 150) * (PICTURE_W / PICTURE_H), 720);
  const goNext = () => {
    if (allDone) {
      router.dismissTo(routes.home);
    } else if (fromDrawing === '1' && router.canGoBack()) {
      nextSignal.request(childId, next.id);
      router.back();
    } else {
      router.push(routes.workspace);
    }
  };
  const playAgain = (item) => {
    setSelectedLevel(item.id);
    router.push(routes.replay(item.id) + (fromDrawing === '1' ? '&mapFromDrawing=1' : ''));
  };
  const startFresh = async () => {
    const level = restart;
    if (!level) return;
    setRestart(null);
    await drafts.clear(childId, level.id);
    playAgain(level);
  };

  return (
    <Screen zone="play">
      <TopBar onExit={() => router.back()} exitIcon="chevron-left" exitLabel="Back" right={<SoundButton />}>
        <View>
          <AppText accessibilityRole="header" variant="title" center>My Challenges</AppText>
          <AppText variant="caption" color={colors.inkMuted} center>
            {data.done} of {data.total} challenges done
          </AppText>
        </View>
      </TopBar>
      <ChallengeLevelMap items={data.items} outcomes={data.outcomes} replayStates={data.replayStates}
        resumeId={data.resumeId} focusLevel={selectedLevel ?? focus} onCurrent={goNext} onReplay={playAgain}
        onPreview={setEnlarged} onRestart={setRestart} />

      <View style={styles.footer}>
        <Button title={allDone ? routes.homeLabel : next.id === data.resumeId ? 'Resume' : 'Start'}
          icon={allDone ? 'home' : 'arrow-right'} onPress={goNext} />
      </View>
      <Dialog visible={!!restart} title="Start this replay over?"
        message="This clears the replay draft. Your best score stays on the map."
        safeLabel="Keep draft" onSafe={() => setRestart(null)} otherLabel="Discard and start over" onOther={startFresh} />

      <Modal visible={!!enlarged} transparent animationType="fade" onRequestClose={() => setEnlarged(null)} supportedOrientations={['portrait', 'portrait-upside-down', 'landscape']}>
        <View style={styles.scrim}>
          {enlarged ? (
            <View style={{ width: previewWidth }} accessibilityViewIsModal>
              <View style={{ alignItems: 'flex-end', marginBottom: 8 }}>
                <IconButton icon="x" label="Close" onPress={() => setEnlarged(null)} />
              </View>
              <DrawingPreview scene={worksheetId(enlarged)} strokes={enlarged.strokes} width={previewWidth} />
              <AppText variant="label" color="#FFFFFF" center style={{ marginTop: 10 }}>
                {enlarged.title}
              </AppText>
            </View>
          ) : null}
        </View>
      </Modal>
    </Screen>
  );
}

const styles = StyleSheet.create({
  footer: { paddingVertical: space.s },
  scrim: { flex: 1, backgroundColor: 'rgba(46,18,32,0.8)', alignItems: 'center', justifyContent: 'center', padding: 20 },
});
