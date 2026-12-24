import { useState } from 'react';
import { Modal, StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../../src/api';
import { useLoad } from '../../../src/useLoad';
import { useLayout } from '../../../src/useLayout';
import { AppText, Button, ErrorView, IconButton, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors, space } from '../../../src/theme';
import { DrawingPreview } from '../../../src/problem/DrawingCanvas';
import ChallengeLevelMap from '../../../src/problem/ChallengeLevelMap';
import { nextSignal } from '../../../src/problem/signals';
import { worksheetId } from '../../../src/problem/execution';
import { PICTURE_H, PICTURE_W } from '../../../src/problem/strokes';
import SoundButton from '../../../src/play/SoundButton';

const noOutcomes = Object.freeze({});

export default function Progress() {
  const { childId, fromDrawing, home } = useLocalSearchParams();
  const { width, height, pagePadding } = useLayout();
  const { data, error, loading, reload } = useLoad(() => api.challengeProgress(childId), [childId], { reloadOnFocus: true });
  const { data: outcomes } = useLoad(() => api.challengeOutcomes(childId), [childId], { reloadOnFocus: true });
  const [enlarged, setEnlarged] = useState(null);

  if (loading && !data) return <Screen zone="play"><LoadingView /></Screen>;
  if (error && !data) return <Screen zone="play"><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const next = data.items.find((item) => item.status === 'up_next');
  const allDone = !next;
  const previewWidth = Math.min(width - pagePadding * 2, (height - 150) * (PICTURE_W / PICTURE_H), 720);
  const goNext = () => {
    if (allDone) {
      router.dismissTo(home === 'play' ? `/play/${childId}` : `/child/${childId}`);
    } else if (fromDrawing === '1') {
      nextSignal.request(childId, next.id);
      router.back();
    } else {
      router.push({ pathname: '/problem/[childId]', params: home === 'play' ? { childId, home } : { childId } });
    }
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
      <ChallengeLevelMap items={data.items} outcomes={outcomes || noOutcomes} onCurrent={goNext} onCompleted={setEnlarged} />

      <View style={styles.footer}>
        <Button title={allDone ? 'Back to home' : 'Next Challenge'} icon={allDone ? 'home' : 'arrow-right'} onPress={goNext} />
      </View>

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
