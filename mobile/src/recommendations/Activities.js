import { useRef, useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { api } from '../api';
import { AppText, Button, Card, Chip } from '../components';
import { colors, fonts } from '../theme';
import { useLoad } from '../useLoad';

const emptyMessages = {
  missing_age: 'Add an age to find suitable activities.',
  insufficient_assessment_data: 'Complete a skill assessment to get personalized activities.',
  no_positive_gaps: 'All measured skills are at their current targets.',
  no_matching_activities: 'There are no matching activities for this profile right now.',
};

export const inputStyle = {
  backgroundColor: colors.surface, borderWidth: 2, borderColor: colors.ink400,
  borderRadius: 16, minHeight: 48, paddingVertical: 8, paddingHorizontal: 12,
  fontFamily: fonts.regular, fontSize: 17, color: colors.ink,
};

export function skillNames(item, batch) {
  return item.targeted_skills.map((id) => batch.skill_names[id] || id).join(' · ');
}

export function BatchActivities({ childId, batch }) {
  if (batch.state === 'processing') return <AppText>Recommendations are being prepared.</AppText>;
  if (batch.state === 'failed') return <AppText>Recommendations were unavailable for this request.</AppText>;
  const { recommendations, status } = batch.result;
  if (!recommendations.length) return <AppText>{emptyMessages[status]}</AppText>;
  return recommendations.map((item) => (
    <Card key={item.recommendation_id} style={styles.stack}>
      <AppText variant="heading">{item.title}</AppText>
      <AppText variant="small">{item.description}</AppText>
      <AppText variant="label">{skillNames(item, batch)}</AppText>
      <AppText variant="small">{item.reason}</AppText>
      <View style={styles.chips}>
        <Chip label={item.details.estimated_duration_min + ' min'} />
        <Chip label={item.details.difficulty} />
        {item.completed_at ? <Chip tone="tint" label="Completed" /> : null}
      </View>
      <Button title="View activity" accessibilityLabel={'View ' + item.title} variant="text"
        onPress={() => router.push({
          pathname: '/child/[childId]/recommendations/[recommendationId]',
          params: { childId, requestId: batch.request_id, recommendationId: item.recommendation_id },
        })} />
    </Card>
  ));
}

export default function RecommendedActivities({ child, onAgeChanged }) {
  const { data, setData, error, loading, reload } = useLoad(
    () => api.recommendationHistory(child.id, 1), [child.id], { reloadOnFocus: true },
  );
  const batch = data?.[0];
  const [editing, setEditing] = useState(false);
  const [age, setAge] = useState(child.ageYears == null ? '' : String(child.ageYears));
  const [ageError, setAgeError] = useState('');
  const [savingAge, setSavingAge] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState(null);
  const inflight = useRef(false);
  const retryId = useRef(null);

  const saveAge = async () => {
    const value = Number(age.trim());
    if (!/^[0-9]{1,2}$/.test(age.trim()) || value < 1 || value > 17) {
      setAgeError('Enter an age from 1 to 17.');
      return;
    }
    setAgeError('');
    setSavingAge(true);
    try {
      await api.updateChildAge(child.id, value);
      setEditing(false);
      onAgeChanged();
    } catch (e) {
      setAgeError(e.message);
    } finally {
      setSavingAge(false);
    }
  };

  const generate = async () => {
    if (inflight.current) return;
    inflight.current = true;
    setBusy(true);
    setFailure(null);
    const id = retryId.current || (batch?.state === 'processing' && batch.client_request_id) || api.newRequestId();
    retryId.current = id;
    try {
      const result = await api.generateRecommendations(child.id, id, batch?.state === 'processing' ? batch.top_k : 5);
      if (result.state !== 'processing') retryId.current = null;
      setData([result]);
    } catch (e) {
      if (!e.offline) retryId.current = null;
      setFailure(e);
      // A server-side failure can be checked in history. A lost connection can be retried with the same ID.
      if (!e.offline) reload();
    } finally {
      inflight.current = false;
      setBusy(false);
    }
  };

  const missingAge = child.ageYears == null;
  const canEdit = child.relationship === 'owner';
  const showAge = canEdit && (editing || missingAge);

  return (
    <View style={styles.section}>
      <AppText variant="heading">Recommended Activities</AppText>
      {missingAge ? <AppText>Recommendations use your child’s age. The current activities are for ages 9–12.</AppText> : (
        <AppText variant="small">Age {child.ageYears} · Activities for ages 9–12</AppText>
      )}
      {showAge ? (
        <View style={styles.stack}>
          <TextInput value={age} onChangeText={setAge} style={inputStyle} keyboardType="number-pad"
            maxLength={2} placeholder="Age in years" placeholderTextColor={colors.inkMuted}
            accessibilityLabel="Child age in years" />
          <Button title="Save age" onPress={saveAge} loading={savingAge} />
          {ageError ? <AppText accessibilityLiveRegion="polite">{ageError}</AppText> : null}
        </View>
      ) : canEdit ? (
        <Button title="Edit age" variant="text" onPress={() => {
          setAge(String(child.ageYears));
          setEditing(true);
        }} />
      ) : missingAge ? <AppText>Ask the parent who added this profile to enter the age.</AppText> : null}
      {loading && !batch ? <AppText>Loading recommendations…</AppText> : null}
      {error && !batch ? <Button title="Retry loading recommendations" variant="text" onPress={reload} /> : null}
      {failure ? <AppText accessibilityLiveRegion="polite">{failure.message}</AppText> : null}
      {batch && !missingAge ? <BatchActivities childId={child.id} batch={batch} /> : null}
      {!missingAge ? (
        <Button
          title={batch?.state === 'processing' ? 'Check request' : batch ? 'Get fresh recommendations' : 'Get recommendations'}
          loading={busy} onPress={generate}
        />
      ) : null}
      <Button title="Recommendation history" variant="secondary"
        onPress={() => router.push('/child/' + child.id + '/recommendations')} />
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: 12, marginTop: 28 },
  stack: { gap: 8 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
});
