import { useRef, useState } from 'react';
import { StyleSheet, Switch, TextInput, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../../../src/api';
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

function CompletionForm({ childId, item }) {
  const [confirmed, setConfirmed] = useState(false);
  const [usefulness, setUsefulness] = useState(null);
  const [engagement, setEngagement] = useState(null);
  const [comments, setComments] = useState('');
  const [completion, setCompletion] = useState(item.completed_at);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const attempt = useRef(null);
  const inflight = useRef(false);

  const save = async () => {
    if (inflight.current || !confirmed || !usefulness || !engagement) return;
    const feedback = {
      usefulness_rating: usefulness, child_engagement_rating: engagement, comments: comments.trim() || null,
    };
    const key = JSON.stringify(feedback);
    if (attempt.current?.key !== key) attempt.current = { key, id: api.newRequestId() };
    inflight.current = true;
    setBusy(true);
    setMessage('');
    try {
      const receipt = await api.completeRecommendation(childId, item.recommendation_id, {
        submission_id: attempt.current.id, completed: true, feedback,
      });
      setCompletion(receipt.completed_at);
    } catch (e) {
      setMessage(e.message);
    } finally {
      inflight.current = false;
      setBusy(false);
    }
  };

  if (completion || item.completed_at) return <Chip tone="tint" label="Activity completed" />;

  return (
    <Card style={{ gap: 14 }}>
      <View style={styles.confirm}>
        <AppText variant="label" style={{ flex: 1 }}>We completed this activity</AppText>
        <Switch value={confirmed} onValueChange={setConfirmed} disabled={busy}
          accessibilityLabel="We completed this activity" />
      </View>
      {confirmed ? (
        <>
          <AppText variant="small">Rate each from 1 (low) to 5 (high).</AppText>
          <Rating label="Usefulness" value={usefulness} onChange={setUsefulness} disabled={busy} />
          <Rating label="Child engagement" value={engagement} onChange={setEngagement} disabled={busy} />
          <TextInput value={comments} onChangeText={setComments} style={inputStyle} editable={!busy}
            placeholder="Optional comments" placeholderTextColor={colors.inkMuted}
            multiline maxLength={2000} accessibilityLabel="Optional comments" />
          <Button title="Save completion and feedback" disabled={!usefulness || !engagement} loading={busy} onPress={save} />
        </>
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
  rating: { paddingHorizontal: 8, flexGrow: 1, minWidth: 40 },
  confirm: { flexDirection: 'row', alignItems: 'center', gap: 8 },
});
