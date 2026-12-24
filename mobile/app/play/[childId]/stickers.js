// Child · Sticker book: one sticker for each subskill practised in a story, and one for each drawing.
// A sticker means "finished", never "correct". Ones not found yet stay blank and have no name.
import { StyleSheet, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { AppText, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors } from '../../../src/theme';
import SoundButton from '../../../src/play/SoundButton';
import Sticker, { STICKER_NAME } from '../../../src/play/Sticker';
import { useChildHome } from '../../../src/play/useChildHome';

export default function StickerBook() {
  const { childId } = useLocalSearchParams();
  const { data, error, loading, reload } = useChildHome(childId);
  if (loading && !data) return <Screen zone="play"><LoadingView /></Screen>;
  if (!data) return <Screen zone="play"><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const { stickers, someMissing } = data;
  const pages = [
    ['Cooperation', stickers.story.filter((s) => s.skillId === 'SK2')],
    ['Respecting Others’ Opinions', stickers.story.filter((s) => s.skillId === 'SK1')],
    ['Drawings', stickers.drawing],
  ];
  return (
    <Screen zone="play" scroll>
      <TopBar onExit={() => router.back()} right={<SoundButton />} />
      <AppText variant="display">My sticker book</AppText>
      <AppText variant="label" color={colors.inkMuted} style={{ marginTop: 2 }}>{stickers.earned} of {stickers.total} found</AppText>
      {someMissing ? (
        <AppText variant="small" color={colors.primaryDark} style={{ marginTop: 6 }}>
          Some of your stickers can’t be shown right now. They are safe!
        </AppText>
      ) : null}
      {pages.map(([title, list]) => (
        <View key={title} style={styles.page}>
          <AppText variant="label">{title}</AppText>
          <View style={styles.row}>
            {list.map((s) => (
              <View key={s.id} style={styles.slot}>
                <Sticker id={s.id} earned={s.earned} size={78} />
                <AppText variant="caption" center style={{ fontSize: 14, lineHeight: 18, marginTop: 4 }}>
                  {s.earned ? STICKER_NAME[s.id] || ' ' : ' '}
                </AppText>
              </View>
            ))}
          </View>
        </View>
      ))}
    </Screen>
  );
}

const styles = StyleSheet.create({
  page: { marginTop: 14, backgroundColor: colors.secondary, borderRadius: 26, padding: 14 },
  row: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 10, rowGap: 10, marginTop: 8 },
  slot: { width: 92, alignItems: 'center' },
});
