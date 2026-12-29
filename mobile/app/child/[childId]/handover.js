// Parent · Hand over the device to the child
import { useCallback } from 'react';
import { View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { useOperation } from '../../../src/path1/useOperation';
import { useLoad } from '../../../src/useLoad';
import { AppText, Button, Card, ErrorView, LoadingView, Screen, TopBar } from '../../../src/components';
import { colors } from '../../../src/theme';

export default function Handover() {
  const { childId, skill } = useLocalSearchParams();
  const { data, error, loading, reload } = useLoad(() => api.childOverview(childId), [childId]);
  const { run, busy, error: startError } = useOperation();
  const key = 'start:' + skill;
  const start = () => run(async (visible) => {
    const a = await api.path1Run(childId, key, { action: 'start_assessment', skill_id: skill });
    if (visible()) router.replace('/quiz/' + a.id + '?child=' + childId);
  });
  useFocusEffect(useCallback(() => {
    run(async (visible) => {
      if (await api.path1Pending(childId, key) !== 'pending') return;
      const a = await api.path1Run(childId, key);
      if (a && visible()) router.replace('/quiz/' + a.id + '?child=' + childId);
    });
  }, [childId, key, run]));

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const name = data.child.name;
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
        <Button title={startError?.pending ? 'Check progress' : 'Hand over and start quiz'} icon="arrow-right" onPress={start} loading={busy} />
      </View>
    </Screen>
  );
}
