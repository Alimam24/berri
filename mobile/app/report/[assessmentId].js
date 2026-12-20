// Parent · Report for one skill quiz (scrolls). Children never see this.
import { View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '../../src/api';
import { useLoad } from '../../src/useLoad';
import { AppText, Card, Chip, ErrorView, LoadingView, Screen, TopBar } from '../../src/components';
import { colors } from '../../src/theme';
import { ANSWER_STATUS_LABEL, LEVEL_LABEL } from '../../src/labels';

export default function Report() {
  const { assessmentId, child } = useLocalSearchParams();
  const { data, error, loading, reload } = useLoad(() => api.report(child, assessmentId), [assessmentId], { reloadOnFocus: true });

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  return (
    <Screen scroll>
      <TopBar onExit={() => router.back()} exitIcon="arrow-left" exitLabel="Back" />
      <AppText variant="caption" color={colors.inkMuted}>
        REPORT · {data.child_name.toUpperCase()}
      </AppText>
      <AppText variant="display" style={{ marginTop: 4 }}>
        {data.skill.name}
      </AppText>

      <Card tone="blush" style={{ marginTop: 16 }}>
        <AppText variant="label">Starting level</AppText>
        <AppText variant="heading" color={colors.primaryDark} style={{ marginTop: 4 }}>
          {LEVEL_LABEL[data.level] || 'Not available yet'}
        </AppText>
        {!data.has_rubric ? (
          <AppText variant="small" color={colors.inkMuted} style={{ marginTop: 6 }}>
            The answers are saved. They will be scored when the team’s rubric is added.
          </AppText>
        ) : null}
        {data.provider === 'mock' && data.has_rubric ? (
          <AppText variant="small" color={colors.primaryDark} style={{ marginTop: 6 }}>
            Test mode: scores come from a pretend model that only counts words. Do not use them as results.
          </AppText>
        ) : null}
      </Card>

      <View style={{ marginTop: 16, gap: 12 }}>
        {data.items.map((item, i) => (
          <Card key={item.id}>
            <AppText variant="caption" color={colors.inkMuted}>
              {i + 1}. {item.title} · {item.component}
            </AppText>
            <AppText variant="small" style={{ marginTop: 8 }}>
              {item.scenario}
            </AppText>
            <AppText variant="label" style={{ marginTop: 8 }}>
              {item.question}
            </AppText>
            <View style={{ backgroundColor: colors.surfaceTint, borderRadius: 14, padding: 12, marginTop: 10 }}>
              <AppText variant="small">{item.answer || '—'}</AppText>
            </View>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 10 }}>
              <Chip label={ANSWER_STATUS_LABEL[item.status] || item.status} />
              {item.score !== null && item.score !== undefined ? <Chip tone="tint" label={`Score ${item.score}`} /> : null}
            </View>
            {item.status === 'error' && item.note ? (
              <AppText variant="small" color={colors.inkMuted} style={{ marginTop: 6 }}>
                {item.note}
              </AppText>
            ) : null}
            <AppText variant="small" color={colors.inkMuted} style={{ marginTop: 8, fontSize: 14 }}>
              Source: {item.source}
            </AppText>
          </Card>
        ))}
      </View>
    </Screen>
  );
}
