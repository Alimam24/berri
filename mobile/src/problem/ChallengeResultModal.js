import { useState } from 'react';
import { Modal, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { AppText, Button, IconButton } from '../components';
import { colors, radius, space } from '../theme';
import { useLayout } from '../useLayout';
import { Confetti } from './FlowParts';
import { drawingRatings } from './ratings';
import StarRating from './StarRating';

export default function ChallengeResultModal({ result, onEdit, onRetry, onContinue, onExit }) {
  const { width, height, isTablet, isLandscape } = useLayout();
  const [confirmFresh, setConfirmFresh] = useState(false);
  const { stars, title, message } = drawingRatings[result.outcome];
  const solved = stars === 3;
  const compact = isLandscape && height < 480;
  const cardWidth = isTablet ? 440 : 388;
  const promote = result.promote_continue;
  const padding = compact ? space.l : space.xl;

  return (
    <Modal
      transparent
      animationType="fade"
      supportedOrientations={['portrait', 'portrait-upside-down', 'landscape']}
      onRequestClose={confirmFresh ? () => setConfirmFresh(false) : onExit}
    >
      <SafeAreaView style={styles.backdrop}>
        <ScrollView contentContainerStyle={styles.center} bounces={false} keyboardShouldPersistTaps="handled">
          <View accessibilityViewIsModal style={[styles.card, { maxWidth: cardWidth, padding }]}>
            <View style={confirmFresh ? styles.hidden : null}>
              {solved ? <Confetti width={Math.min(width - 2 * space.l, cardWidth) - 2 * padding} subtle /> : null}
              <StarRating stars={stars} size={compact ? 46 : isTablet ? 68 : 54} animate />
              <View style={styles.close}>
                <IconButton icon="x" label="Exit challenge" onPress={onExit} />
              </View>
              <AppText accessibilityRole="header" variant="title" center style={{ marginTop: compact ? 2 : space.s }}>{title}</AppText>
              <AppText variant={compact ? 'small' : 'body'} center color={colors.inkMuted}>{message}</AppText>
              {promote ? (
                <AppText variant="small" center color={colors.inkMuted} style={styles.effort}>
                  You’ve worked hard on this one! Keep trying, or move on.
                </AppText>
              ) : null}
              <View style={[styles.actions, compact && styles.inline]}>
                {solved ? <Button title="Continue" icon="arrow-right" onPress={onContinue} style={compact && styles.action} /> : null}
                <Button title="Edit My Drawing" icon="edit-2" variant="secondary" onPress={onEdit} style={compact && styles.action} />
                <Button title="Try Again" variant={solved ? 'secondary' : 'primary'} onPress={() => setConfirmFresh(true)} style={compact && styles.action} />
                {!solved ? <Button title="Continue" variant={promote ? 'outline' : 'text'} onPress={onContinue} style={compact && styles.action} /> : null}
              </View>
            </View>
            {confirmFresh ? (
              <>
                <AppText accessibilityRole="header" variant="heading" center>Start with a clean page?</AppText>
                <AppText variant="small" center color={colors.inkMuted} style={styles.effort}>
                  Your lines will be removed. The picture stays the same.
                </AppText>
                <View style={styles.actions}>
                  <Button title="Keep my drawing" onPress={() => setConfirmFresh(false)} />
                  <Button title="Yes, start fresh" variant="secondary" onPress={onRetry} />
                </View>
              </>
            ) : null}
          </View>
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.scrim },
  center: { flexGrow: 1, justifyContent: 'center', alignItems: 'center', padding: space.l },
  card: { width: '100%', backgroundColor: colors.surface, borderRadius: radius.dialog, overflow: 'hidden' },
  hidden: { display: 'none' },
  close: { position: 'absolute', top: -space.s, right: -space.s },
  effort: { marginTop: space.s },
  actions: { gap: space.s, marginTop: space.m },
  inline: { flexDirection: 'row' },
  action: { flex: 1, paddingHorizontal: space.s },
});
