// Child · Screen 9 · Progress: "3 of 6 done", a gallery of the child's own drawings.
// Cards are display only: tapping a done card enlarges the drawing, never starts a challenge.
import { useState } from 'react';
import { Modal, Pressable, StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { useLoad } from '../../../src/useLoad';
import { useLayout } from '../../../src/useLayout';
import { AppText, Button, ErrorView, IconButton, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors } from '../../../src/theme';
import { DrawingPreview } from '../../../src/problem/DrawingCanvas';
import { nextSignal } from '../../../src/problem/signals';
import { worksheetId } from '../../../src/problem/execution';

export default function Progress() {
  const { childId } = useLocalSearchParams();
  const { width, isTablet, isLandscape, pagePadding } = useLayout();
  const { data, error, loading, reload } = useLoad(() => api.challengeProgress(childId), [childId], { reloadOnFocus: true });
  const [enlarged, setEnlarged] = useState(null);

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const columns = isTablet ? (isLandscape ? 4 : 3) : 2;
  const inner = Math.min(width - pagePadding * 2, 1100);
  const cardW = (inner - (columns - 1) * 12) / columns;
  const allDone = data.done === data.total;
  // Going back lands on the flow screen, which then moves on to the next assigned challenge.
  const goNext = () => {
    nextSignal.request(childId);
    router.back();
  };

  return (
    <Screen scroll wide>
      <TopBar onExit={() => router.back()} />
      <AppText variant="display">My Challenges</AppText>
      <AppText variant="label" color={colors.inkMuted} style={{ marginTop: 4 }}>
        {data.done} of {data.total} challenges done
      </AppText>
      <View style={styles.strip} accessible accessibilityLabel={`${data.done} of ${data.total} challenges done`}>
        {data.items.map((item) => (
          <View
            key={item.id}
            style={[
              styles.segment,
              item.status === 'done' && { backgroundColor: colors.primary },
              item.status === 'up_next' && { borderWidth: 2, borderColor: colors.primary, backgroundColor: colors.surface },
              item.status === 'coming_up' && { backgroundColor: colors.secondary },
            ]}
          />
        ))}
      </View>

      {data.done === 0 ? (
        <AppText variant="body" color={colors.inkMuted} style={{ marginTop: 12 }}>
          Your drawings will appear here!
        </AppText>
      ) : null}

      <View style={styles.grid}>
        {data.items.map((item) => (
          <View key={item.id} style={{ width: cardW }}>
            {item.status === 'done' ? (
              <Pressable onPress={() => setEnlarged(item)} accessibilityRole="imagebutton" accessibilityLabel={`${item.title}, done. Show bigger`}>
                <DrawingPreview scene={worksheetId(item)} strokes={item.strokes} width={cardW} />
                <View style={styles.cardLabel}>
                  <Feather name="check-circle" size={18} color={colors.primaryDark} />
                  <AppText variant="caption" color={colors.primaryDark} style={{ marginLeft: 6 }}>
                    Done
                  </AppText>
                </View>
              </Pressable>
            ) : item.status === 'up_next' ? (
              <View>
                <View style={[styles.upNext, { width: cardW }]}>
                  <DrawingPreview scene={worksheetId(item)} width={cardW - 8} />
                </View>
                <AppText variant="caption" color={colors.primary} style={{ marginTop: 6 }}>
                  Up next
                </AppText>
              </View>
            ) : (
              <View>
                <View style={[styles.hidden, { width: cardW, height: (cardW * 3) / 4 }]}>
                  <AppText variant="display" color={colors.primary}>
                    ?
                  </AppText>
                </View>
                <AppText variant="caption" color={colors.inkMuted} style={{ marginTop: 6 }}>
                  Coming up
                </AppText>
              </View>
            )}
          </View>
        ))}
      </View>

      <View style={{ marginTop: 24 }}>
        <Button title={allDone ? 'Back to home' : 'Next Challenge'} icon={allDone ? 'home' : 'arrow-right'} onPress={goNext} />
      </View>

      <Modal visible={!!enlarged} transparent animationType="fade" onRequestClose={() => setEnlarged(null)} supportedOrientations={['portrait', 'landscape']}>
        <View style={styles.scrim}>
          {enlarged ? (
            <View style={{ width: Math.min(width - 40, 720) }}>
              <View style={{ alignItems: 'flex-end', marginBottom: 8 }}>
                <IconButton icon="x" label="Close" onPress={() => setEnlarged(null)} />
              </View>
              <DrawingPreview scene={worksheetId(enlarged)} strokes={enlarged.strokes} width={Math.min(width - 40, 720)} />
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
  strip: { flexDirection: 'row', gap: 6, marginTop: 12 },
  segment: { flex: 1, height: 12, borderRadius: 6 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, marginTop: 20 },
  cardLabel: { flexDirection: 'row', alignItems: 'center', marginTop: 6 },
  upNext: { borderWidth: 3, borderColor: colors.primary, borderRadius: 22, padding: 2 },
  hidden: { backgroundColor: colors.secondary, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  scrim: { flex: 1, backgroundColor: 'rgba(46,18,32,0.8)', alignItems: 'center', justifyContent: 'center', padding: 20 },
});
