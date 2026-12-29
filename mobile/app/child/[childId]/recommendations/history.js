import { useState } from 'react';
import { View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../../../src/api';
import { AppText, Button, Card, ErrorView, LoadingView, Screen, TopBar } from '../../../../src/components';
import { BatchActivities } from '../../../../src/recommendations/Activities';
import { useLoad } from '../../../../src/useLoad';

const pageSize = 10;

export default function RecommendationHistory() {
  const { childId } = useLocalSearchParams();
  const [page, setPage] = useState(0);
  const { data, loading, error, reload } = useLoad(
    () => api.recommendationHistory(childId, pageSize, page * pageSize), [childId, page], { reloadOnFocus: true },
  );

  return (
    <Screen scroll>
      <TopBar onExit={() => router.dismissTo('/child/' + childId + '/recommendations')} exitIcon="arrow-left" exitLabel="Back to suggestions" />
      <AppText variant="display">Recommendation history</AppText>
      {loading ? <LoadingView /> : error ? <ErrorView error={error} onRetry={reload} /> : (
        <View style={{ gap: 16, marginTop: 16 }}>
          {!data?.length && <AppText>{page ? 'There are no more requests.' : 'No recommendations have been requested yet.'}</AppText>}
          {data?.map((batch) => (
            <Card key={batch.request_id} tone="tint" style={{ gap: 12 }}>
              <AppText variant="label">{new Date(batch.created_at).toLocaleString()}</AppText>
              <BatchActivities batch={batch} childId={childId} />
            </Card>
          ))}
          {page > 0 && <Button title="Newer requests" variant="secondary" onPress={() => setPage(page - 1)} />}
          {data?.length === pageSize && <Button title="Older requests" variant="secondary" onPress={() => setPage(page + 1)} />}
        </View>
      )}
    </Screen>
  );
}
