// Child · Home. The grown-up hands the device over here.
import { useCallback, useEffect, useRef, useState } from 'react';
import { BackHandler, Pressable, StyleSheet, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { AppText, Button, Dialog, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors } from '../../../src/theme';
import { useLayout } from '../../../src/useLayout';
import Avatar from '../../../src/play/Avatar';
import { BerriArt } from '../../../src/play/Berri';
import BerriSays from '../../../src/play/BerriSays';
import SoundButton from '../../../src/play/SoundButton';
import Sticker from '../../../src/play/Sticker';
import { buzz, play } from '../../../src/play/sound';
import { useChildHome } from '../../../src/play/useChildHome';
import { DrawingPreview } from '../../../src/problem/DrawingCanvas';
import { EXAMPLE } from '../../../src/problem/FlowParts';
import { drawingRoutes } from '../../../src/problem/routes';

function Tile({ label, onPress, disabled, style, children }) {
  return (
    <Pressable
      onPress={disabled ? undefined : () => { play('tap'); buzz('light'); onPress(); }}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: !!disabled }}
      style={({ pressed }) => [styles.tile, style, disabled && styles.off,
        pressed && !disabled && { transform: [{ translateY: 5 }], borderBottomWidth: 2, marginBottom: 5 }]}
    >
      {children}
    </Pressable>
  );
}

export default function ChildHome() {
  const { childId } = useLocalSearchParams();
  const { isTablet, isLandscape } = useLayout();
  const { data, error, loading, reload } = useChildHome(childId);
  const [leaving, setLeaving] = useState(false);
  const [asking, setAsking] = useState(false);
  const greeted = useRef(false);

  // Said once, when the device is handed over. Not every time the child comes back here.
  useEffect(() => {
    if (!data || greeted.current) return;
    greeted.current = true;
    play('hello');
  }, [data]);

  // Android's back button asks the same question as the button at the top.
  useFocusEffect(useCallback(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      setLeaving(true);
      return true;
    });
    return () => sub.remove();
  }, []));

  if (loading && !data) return <Screen zone="play"><LoadingView /></Screen>;
  if (!data) return <Screen zone="play"><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const { child, stories, drawings, stickers } = data;
  const routes = drawingRoutes(childId, 'play');
  const nextDrawing = drawings?.items.find((item) => item.status === 'up_next');
  const hasDraft = !!nextDrawing && data.drawingDraft?.challengeId === nextDrawing.id && !!data.drawingDraft.strokes?.length;
  const drawingTitle = !drawings || nextDrawing ? (hasDraft ? 'Resume drawing' : 'Draw a solution') : 'View drawing progress';
  const storiesUnlocked = data.skills.some((skill) => skill.assessment?.status === 'submitted');
  const small = isLandscape && !isTablet; // a phone on its side has little height
  const finished = (stories || []).filter((s) => s.status === 'answered').length;
  const all = [...stickers.story, ...stickers.drawing];
  const strip = [...all.filter((s) => s.earned), ...all.filter((s) => !s.earned)].slice(0, isTablet || isLandscape ? 8 : 4);

  return (
    <Screen zone="play" scroll wide={isLandscape} hills={small ? false : isLandscape ? 270 : 250}>
      <TopBar onExit={() => setLeaving(true)} exitIcon="log-out" exitLabel="Finish" right={<SoundButton />}>
        <Pressable onPress={() => { play('tap'); router.push(`/play/${childId}/friend`); }} accessibilityRole="button"
          accessibilityLabel={`Hi ${child.name}! Change your fruit friend`} style={styles.name}>
          <Avatar fruit={data.avatar || 'strawberry'} size={48} />
          <AppText variant="heading" numberOfLines={1} style={{ flexShrink: 1 }}>Hi {child.name}!</AppText>
        </Pressable>
      </TopBar>
      <View style={{ flexGrow: 1, justifyContent: isLandscape ? 'center' : 'flex-start' }}>
        {small ? null : <BerriSays mood="hello" title="What shall we do today?" size={isTablet ? 150 : 112} style={{ marginTop: 14, maxWidth: 560 }} />}
        <View style={{ gap: 16, marginTop: 22, flexDirection: isLandscape ? 'row' : 'column' }}>
          <Tile label={storiesUnlocked ? 'Story time' : 'Ask a grown-up to unlock stories'} disabled={!stories || !data.skillsAvailable}
            onPress={() => storiesUnlocked ? router.push(`/child/${childId}/stories`) : setAsking(true)}
            style={isLandscape && { flex: 1 }}>
            <View style={[styles.art, { height: 84, backgroundColor: colors.secondary }]}><BerriArt mood="read" size={70} /></View>
            <View style={{ flex: 1 }}>
              <AppText variant="heading">Story time</AppText>
              <AppText variant="small" color={colors.inkMuted}>
                {!stories || !data.skillsAvailable ? 'Not ready right now'
                  : !storiesUnlocked ? 'A skill quiz unlocks stories. Ask a grown-up.'
                    : finished ? `${finished} ${finished === 1 ? 'story' : 'stories'} finished` : 'Read a story and share your idea'}
              </AppText>
            </View>
          </Tile>
          <Tile label={drawingTitle} disabled={!drawings}
            onPress={() => router.push(nextDrawing ? routes.workspace : routes.map)} style={isLandscape && { flex: 1 }}>
            <View style={styles.art}><DrawingPreview {...EXAMPLE} width={112} /></View>
            <View style={{ flex: 1 }}>
              <AppText variant="heading">{drawingTitle}</AppText>
              <AppText variant="small" color={colors.inkMuted}>
                {!drawings ? 'Not ready right now' : `${drawings.done} of ${drawings.total} drawings done`}
              </AppText>
            </View>
          </Tile>
        </View>
        {nextDrawing ? <Button title="View challenge map" icon="map" variant="text"
          onPress={() => router.push(routes.map)} style={{ alignSelf: 'flex-end', marginTop: 4 }} /> : null}
        <Tile label={`My stickers, ${stickers.earned} of ${stickers.total}`} onPress={() => router.push(`/play/${childId}/stickers`)}
          style={{ marginTop: 16, marginBottom: 16, flexDirection: 'column', alignItems: 'stretch', gap: 8 }}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
            <AppText variant="label">My stickers</AppText>
            <AppText variant="caption" color={colors.primaryDark}>{stickers.earned} of {stickers.total}</AppText>
          </View>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
            {strip.map((s) => <Sticker key={s.id} id={s.id} earned={s.earned} size={64} />)}
          </View>
        </Tile>
      </View>
      <Dialog visible={asking} title="Ask a grown-up"
        message="Give the device to a grown-up so they can start your skill quiz."
        safeLabel="Back to play" onSafe={() => setAsking(false)}
        otherLabel="Go to grown-up screen" onOther={() => {
          setAsking(false);
          router.dismissTo(`/child/${childId}`);
        }} />
      <Dialog
        visible={leaving}
        art={<BerriArt mood="hello" size={104} />}
        title="All finished?"
        message="Give the device back to a grown-up."
        safeLabel="Keep playing"
        onSafe={() => setLeaving(false)}
        otherLabel="Yes, I’m finished"
        onOther={() => {
          setLeaving(false);
          router.dismissTo(`/child/${childId}`);
        }}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  name: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 48, maxWidth: '100%' },
  tile: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: 26, borderWidth: 2, borderBottomWidth: 7, borderColor: colors.line, padding: 14, gap: 14 },
  off: { backgroundColor: colors.surfaceTint, borderStyle: 'dashed', borderBottomWidth: 2, borderColor: colors.disabled },
  art: { width: 112, borderRadius: 18, overflow: 'hidden', alignItems: 'center', justifyContent: 'center' },
});
