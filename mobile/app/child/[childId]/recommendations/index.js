import { useRef, useState } from 'react';
import { TextInput, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../../../src/api';
import { AppText, Button, Card, ErrorView, LoadingView, Screen, TopBar } from '../../../../src/components';
import { BatchActivities, inputStyle } from '../../../../src/recommendations/Activities';
import { colors } from '../../../../src/theme';
import { useLoad } from '../../../../src/useLoad';

export default function Recommendations() {
  const { childId } = useLocalSearchParams();
  const { data, setData, error, loading, reload } = useLoad(async () => {
    const [child, progress] = await Promise.all([api.getChild(childId), api.childProgress(childId)]);
    return { child, progress };
  }, [childId], { reloadOnFocus: true });
  const history = useLoad(() => api.recommendationHistory(childId, 1), [childId], { reloadOnFocus: true });
  const [age, setAge] = useState('');
  const [editing, setEditing] = useState(false);
  const [ageError, setAgeError] = useState('');
  const [savingAge, setSavingAge] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState(null);
  const ageInput = useRef(null);
  const inflight = useRef(false);
  const retryId = useRef(null);

  if (!data) return <Screen scroll>{loading ? <LoadingView /> :
    <ErrorView error={error} onRetry={reload} onBack={() => router.dismissTo('/child/' + childId)} />}</Screen>;

  const { child, progress } = data;
  const batch = history.data?.[0];
  const assessed = progress.skill_profile.skills.filter((skill) => skill.status === 'assessed');
  const ageMissing = child.ageYears == null;
  const supportedAge = !ageMissing && child.ageYears >= 9 && child.ageYears <= 12;
  const eligible = supportedAge && assessed.length > 0;
  const hasNewInputs = batch && [child.updatedAt, ...assessed.map((skill) => skill.updated_at)]
    .some((updatedAt) => Date.parse(updatedAt) > Date.parse(batch.created_at));
  const staleResult = hasNewInputs || ['missing_age', 'insufficient_assessment_data'].includes(batch?.result?.status);
  const canEdit = child.relationship === 'owner';

  const saveAge = async () => {
    if (savingAge) return;
    const value = Number(age.trim());
    if (!/^[0-9]{1,2}$/.test(age.trim()) || value < 1 || value > 17) {
      setAgeError('Enter an age from 1 to 17.');
      ageInput.current?.focus();
      return;
    }
    setAgeError('');
    setSavingAge(true);
    try {
      const updated = await api.updateChildAge(childId, value);
      setData((previous) => ({ ...previous, child: updated }));
      setEditing(false);
      setFailure(null);
      // An earlier request keeps its frozen inputs. The next request should use the new age.
      retryId.current = null;
    } catch (e) {
      setAgeError(e.message);
    } finally {
      setSavingAge(false);
    }
  };

  const generate = async () => {
    if (!eligible || inflight.current) return;
    inflight.current = true;
    setBusy(true);
    setFailure(null);
    const checking = batch?.state === 'processing';
    const id = retryId.current || (checking && batch.client_request_id) || api.newRequestId();
    retryId.current = id;
    try {
      const result = await api.generateRecommendations(childId, id, checking ? batch.top_k : 5);
      if (result.state !== 'processing') retryId.current = null;
      history.setData([result]);
    } catch (e) {
      if (!e.offline) {
        retryId.current = null;
        history.reload();
      }
      setFailure(e.offline ? 'Could not connect to Berri. Try again when you’re connected.' : e.message);
    } finally {
      inflight.current = false;
      setBusy(false);
    }
  };

  return (
    <Screen scroll keyboard>
      <TopBar onExit={() => router.dismissTo('/child/' + childId)} exitIcon="arrow-left" exitLabel="Back to child profile" />
      <View style={{ gap: 12 }}>
        <AppText variant="display">Recommended activities</AppText>
        <AppText variant="small" color={colors.inkMuted}>Suggestions for {child.name} based on age and skill progress.</AppText>
        {error ? <ErrorView error={error} onRetry={reload} /> : null}
        {editing ? (
          <Card style={{ gap: 8 }}>
            <AppText variant="label">Age in years</AppText>
            <TextInput ref={ageInput} value={age} onChangeText={(value) => { setAge(value); setAgeError(''); }}
              style={inputStyle} keyboardType="number-pad" maxLength={2} autoFocus editable={!savingAge}
              accessibilityLabel="Child age in years" aria-describedby={ageError ? 'age-error' : undefined} />
            {ageError ? <AppText nativeID="age-error" accessibilityLiveRegion="polite">{ageError}</AppText> : null}
            <Button title="Save age" onPress={saveAge} loading={savingAge} />
            <Button title="Cancel" variant="text" disabled={savingAge} onPress={() => setEditing(false)} />
          </Card>
        ) : (
          <View style={{ gap: 4 }}>
            <AppText variant="small">{ageMissing ? 'Activities are currently available for ages 9–12.'
              : `Age ${child.ageYears} · Activities for ages 9–12`}</AppText>
            {canEdit ? <Button title={ageMissing ? 'Add age for activity suggestions' : 'Edit age'}
              variant={ageMissing ? 'primary' : 'text'} disabled={busy}
              style={ageMissing ? undefined : { alignSelf: 'flex-start' }}
              onPress={() => { setAge(ageMissing ? '' : String(child.ageYears)); setAgeError(''); setEditing(true); }} /> : null}
            {ageMissing && !canEdit ? <AppText>Ask the parent who added this profile to enter the age.</AppText> : null}
          </View>
        )}
        {!ageMissing && !supportedAge ? <AppText>There are no activities for this age yet.</AppText> : null}
        {supportedAge && !assessed.length ? (
          <Card style={{ gap: 10 }}>
            <AppText>Complete a skill quiz to unlock suggestions.</AppText>
            <Button title="Choose a skill quiz" onPress={() => router.push('/child/' + childId + '/choose-skill')} />
          </Card>
        ) : null}
        {eligible ? <Button title={batch?.state === 'processing' ? 'Check suggestions'
          : !batch || staleResult ? 'Get activity suggestions' : 'Refresh suggestions'}
          disabled={editing || !!error || (history.loading && !history.data)} loading={busy} onPress={generate} /> : null}
        <Button title="History" variant="secondary" onPress={() => router.push('/child/' + childId + '/recommendations/history')} />
        {failure ? <AppText accessibilityLiveRegion="polite">{failure}</AppText> : null}
        {history.error ? <Button title="Retry loading suggestions" variant="text" onPress={history.reload} /> : null}
        {eligible && batch && (!staleResult || batch.state === 'processing') ? (
          <BatchActivities batch={batch} childId={childId} />
        ) : null}
      </View>
    </Screen>
  );
}
