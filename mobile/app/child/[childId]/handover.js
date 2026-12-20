// Parent · Hand over the device to the child
import { useState } from 'react';
import { View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { useLoad } from '../../../src/useLoad';
import { AppText, Button, Card, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors } from '../../../src/theme';

export default function Handover() {
  const { childId, skill } = useLocalSearchParams();
  const { data, error, loading, reload } = useLoad(() => api.childOverview(childId), [childId]);
  const [busy, setBusy] = useState(false);
  const [startError, setStartError] = useState(null);

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const name = data.child.name;
  const start = async () => {
    setBusy(true);
    setStartError(null);
    try {
      const a = await api.startAssessment(childId, skill);
      router.replace(`/quiz/${a.id}?child=${childId}`);
    } catch (e) {
      setStartError(e);
      setBusy(false);
    }
  };

  return (
    <Screen>
      <TopBar onExit={() => router.back()} exitIcon="arrow-left" exitLabel="Back" />
      <View style={{ flex: 1, justifyContent: 'center' }}>
        <View style={{ alignItems: 'center' }}>
          <View style={{ width: 104, height: 104, borderRadius: 52, backgroundColor: colors.secondary, alignItems: 'center', justifyContent: 'center' }}>
            <Feather name="smartphone" size={48} color={colors.primaryDark} />
          </View>
          <AppText variant="display" center style={{ marginTop: 20 }}>
            Time to hand over to {name}
          </AppText>
        </View>
        <Card tone="blush" style={{ marginTop: 24 }}>
          <AppText variant="label">For grown-ups</AppText>
          <AppText variant="body" style={{ marginTop: 6 }}>
            You can help with reading the words. Please let {name} answer in their own words. There are no right or wrong answers.
          </AppText>
        </Card>
        {startError ? (
          <AppText variant="small" color={colors.primaryDark} center style={{ marginTop: 12 }}>
            {startError.offline ? 'No connection. Check the Wi-Fi and try again.' : startError.message}
          </AppText>
        ) : null}
      </View>
      <View style={{ paddingBottom: 20 }}>
        <Button title={`${name} is ready`} icon="arrow-right" onPress={start} loading={busy} />
      </View>
    </Screen>
  );
}
