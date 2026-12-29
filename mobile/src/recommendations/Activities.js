import { StyleSheet, View } from 'react-native';
import { router } from 'expo-router';
import { AppText, Button, Card, Chip } from '../components';
import { colors, fonts } from '../theme';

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
      <View style={styles.chips}>
        <Chip label={item.details.estimated_duration_min + ' min'} />
        {item.details.number_of_participants ? <Chip label={item.details.number_of_participants} /> : null}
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

const styles = StyleSheet.create({
  stack: { gap: 8 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
});
