import { useEffect, useRef, useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api, API_URL } from '../../../../src/api';
import { useAccount } from '../../../../src/auth';
import { activityDrafts } from '../../../../src/storage';
import { useLocalDraft } from '../../../../src/useLocalDraft';
import { AppText, Button, Card, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../../../src/components';
import { inputStyle, skillNames } from '../../../../src/recommendations/Activities';
import { colors } from '../../../../src/theme';
import { useLoad } from '../../../../src/useLoad';

function Rating({ label, value, onChange, disabled }) {
  return (
    <View style={{ gap: 6 }}>
      <AppText variant="label">{label}</AppText>
      <View style={styles.ratings}>
        {[1, 2, 3, 4, 5].map((rating) => (
          <Button key={rating} title={String(rating)} style={styles.rating} disabled={disabled}
            accessibilityLabel={label + ', ' + rating + ' out of 5' + (rating === value ? ', selected' : '')}
            variant={rating === value ? 'primary' : 'secondary'} onPress={() => onChange(rating)} />
        ))}
      </View>
    </View>
  );
}

const emptyFeedback = { open: false, usefulness: null, engagement: null, comments: '', submissionId: null };

function CompletionForm({ childId, item }) {
  const account = useAccount();
  const key = account ? activityDrafts.key(API_URL, account, childId, 'feedback', item.recommendation_id) : null;
  const draft = useLocalDraft(key, emptyFeedback);
  const { open, usefulness, engagement, comments, submissionId } = draft.value;
  const edit = (patch) => draft.update((previous) => ({ ...previous, ...patch }));
  const [completion, setCompletion] = useState(item.completed_at);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const inflight = useRef(false);
  const completed = completion || item.completed_at;
  useEffect(() => {
    if (completed && key) activityDrafts.clear(key).catch(() => {});
  }, [completed, key]);

  const save = async () => {
    if (inflight.current || !open || !usefulness || !engagement) return;
    const feedback = {
      usefulness_rating: usefulness, child_engagement_rating: engagement, comments: comments.trim() || null,
    };
    const id = submissionId || api.newRequestId();
    inflight.current = true;
    setBusy(true);
    setMessage('');
    try {
      if (!await edit({ submissionId: id })) {
        setMessage('Could not save your feedback on this device. Try again.');
        return;
      }
      const receipt = await api.completeRecommendation(childId, item.recommendation_id, {
        submission_id: id, completed: true, feedback,
      });
      setCompletion(receipt.completed_at);
    } catch (e) {
      if (e.offline || e.status >= 500) {
        setMessage('Could not confirm the save. Your ratings are still here. Try saving again.');
      } else {
        await edit({ submissionId: null });
        setMessage(e.message);
      }
    } finally {
      inflight.current = false;
      setBusy(false);
    }
  };

  if (completed) return <Chip tone="tint" label="Activity completed" />;
  if (!draft.ready) return <LoadingView />;
  const locked = busy || !!submissionId;

  return (
    <Card style={{ gap: 14 }}>
      {open ? (
        <>
          <AppText variant="heading">Record completion and rate activity</AppText>
          <AppText variant="small">{submissionId && !busy ? 'A save may be pending. Try saving again to confirm completion.'
            : 'Both ratings are required. Rate each from 1 (low) to 5 (high).'}</AppText>
          <Rating label="Usefulness" value={usefulness} onChange={(value) => edit({ usefulness: value })} disabled={locked} />
          <Rating label="Child engagement" value={engagement} onChange={(value) => edit({ engagement: value })} disabled={locked} />
          <TextInput value={comments} onChangeText={(value) => edit({ comments: value })} style={inputStyle} editable={!locked}
            placeholder="Optional comments" placeholderTextColor={colors.inkMuted}
            multiline maxLength={2000} accessibilityLabel="Optional comments" />
          <Button title={submissionId ? 'Retry saving completion' : 'Save completion and feedback'}
            disabled={!usefulness || !engagement} loading={busy} onPress={save} />
        </>
      ) : <Button title="Record completion and rate activity" onPress={() => edit({ open: true })} />}
      {draft.status === 'error' && !message ? (
        <AppText accessibilityLiveRegion="polite">Could not save your feedback draft on this device.</AppText>
      ) : null}
      {message ? <AppText accessibilityLiveRegion="polite">{message}</AppText> : null}
    </Card>
  );
}

export default function RecommendationDetail() {
  const { childId, requestId, recommendationId } = useLocalSearchParams();
  const { data, loading, error, reload } = useLoad(
    () => api.recommendationBatch(childId, requestId), [childId, requestId], { reloadOnFocus: true },
  );
  const item = data?.result?.recommendations.find((entry) => entry.recommendation_id === recommendationId);
  const details = item?.details;

  return (
    <Screen scroll keyboard>
      <TopBar onExit={() => router.back()} exitIcon="arrow-left" exitLabel="Back" />
      {loading ? <LoadingView /> : error ? <ErrorView error={error} onRetry={reload} /> : !details ? (
        <AppText>This activity could not be found.</AppText>
      ) : (
        <View style={{ gap: 16 }}>
          <AppText variant="display">{item.title}</AppText>
          <AppText>{item.description}</AppText>
          <View style={styles.chips}>
            <Chip label={details.estimated_duration_min + ' min'} />
            {details.number_of_participants ? <Chip label={details.number_of_participants} /> : null}
            <Chip label={details.difficulty} />
          </View>
          <View>
            <AppText variant="label">Targeted skills</AppText>
            <AppText>{skillNames(item, data)}</AppText>
            <AppText variant="small">{item.reason}</AppText>
          </View>
          <View><AppText variant="label">Materials</AppText><AppText>{details.required_materials || 'None'}</AppText></View>
          <View><AppText variant="label">Parent instructions</AppText><AppText>{details.parent_instructions}</AppText></View>
          {details.safety_notes ? (
            <View><AppText variant="label">Safety notes</AppText><AppText>{details.safety_notes}</AppText></View>
          ) : null}
          <CompletionForm key={item.recommendation_id} childId={childId} item={item} />
        </View>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  ratings: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  rating: { paddingHorizontal: 8, flexGrow: 1, minWidth: 48 },
});
