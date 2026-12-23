import { View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../src/api';
import { useLoad } from '../../src/useLoad';
import { AppText, Card, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../src/components';

const labels = {
  SK1: ['Recognizing different points of view', 'Accepting differences', 'Disagreeing respectfully'],
  SK2: ['Working toward a shared goal', 'Taking a personal role', 'Encouraging teammates'],
};

export default function Report() {
  const { childId, child = childId } = useLocalSearchParams();
  const { data, error, loading, reload } = useLoad(() => api.report(child), [child], { reloadOnFocus: true });
  const back = () => router.back();
  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (!data) return <Screen><ErrorView error={error} onRetry={reload} onBack={back} /></Screen>;

  return (
    <Screen scroll>
      <TopBar onExit={back} exitIcon="arrow-left" exitLabel="Back" />
      <AppText variant="display">Skill report</AppText>
      <View style={{ marginTop: 16, gap: 12 }}>
        {data.skills.map((skill) => (
          <Card key={skill.id} style={{ gap: 10 }}>
            <AppText variant="heading">{skill.name}</AppText>
            {skill.complete ? <Chip label="Completed" /> : null}
            {['C1', 'C2', 'C3'].map((component, index) => (
              <View key={component} style={{ flexDirection: 'row', gap: 10 }}>
                <AppText variant="body" style={{ flex: 1 }}>{labels[skill.id]?.[index] || component}</AppText>
                <AppText variant="label">{skill.components[component] == null ? 'Not assessed' : skill.components[component] + '%'}</AppText>
              </View>
            ))}
          </Card>
        ))}
      </View>
    </Screen>
  );
}
