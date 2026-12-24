// Parent · Skill report: the server's latest percentages for both skills.
import { View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../src/api';
import { useLoad } from '../../src/useLoad';
import { AppText, Button, Card, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../src/components';
import { colors } from '../../src/theme';
import SkillResults from '../../src/path1/SkillResults';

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
      <AppText variant="small" color={colors.inkMuted}>From the latest quiz or story.</AppText>
      {error ? (
        <Card tone="blush" style={{ marginTop: 16, padding: 16, gap: 10 }}>
          <AppText variant="small">We couldn’t load the newest results. These may be out of date.</AppText>
          <Button title="Load again" variant="secondary" icon="refresh-cw" onPress={reload} loading={loading} />
        </Card>
      ) : null}
      <View style={{ marginTop: 16, gap: 14 }}>
        {data.skills.map((skill) => {
          const checking = skill.assessment?.status === 'evaluating';
          return (
            <Card key={skill.id}>
              <AppText variant="label">{skill.name}</AppText>
              {skill.complete ? <Chip label="Completed" icon="check" style={{ marginTop: 8 }} /> : null}
              {checking ? <Chip label="Quiz being checked" icon="clock" style={{ marginTop: 8 }} /> : null}
              <SkillResults skill={skill} bars />
            </Card>
          );
        })}
      </View>
    </Screen>
  );
}
