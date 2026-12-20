// Parent · My children (empty state + list)
import { Pressable, StyleSheet, View } from 'react-native';
import { router } from 'expo-router';
import { Feather } from '@expo/vector-icons';
import { api } from '../../src/api';
import { logOut } from '../../src/auth';
import { useLoad } from '../../src/useLoad';
import { AppText, Button, ErrorView, LoadingView, Screen, TopBar } from '../../src/components';
import { colors, radius } from '../../src/theme';

export default function MyChildren() {
  const { data, error, loading, reload } = useLoad(() => api.listChildren(), [], { reloadOnFocus: true });

  if (loading && !data) return <Screen><LoadingView /></Screen>;
  if (error && !data) return <Screen><ErrorView error={error} onRetry={reload} onBack={() => router.back()} /></Screen>;

  const kids = data || [];
  return (
    <Screen scroll>
      <TopBar
        onExit={() => (router.canGoBack() ? router.back() : router.replace('/'))}
        exitIcon="arrow-left"
        exitLabel="Back"
        right={<Button title="Log out" icon="log-out" variant="text" onPress={logOut} />}
      />
      <AppText variant="display">My children</AppText>
      {kids.length === 0 ? (
        <View style={styles.empty}>
          <View style={styles.emptyBadge}>
            <Feather name="user-plus" size={40} color={colors.primaryDark} />
          </View>
          <AppText variant="heading" center style={{ marginTop: 16 }}>
            No children yet
          </AppText>
          <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 8 }}>
            Add your child to start. We only ask for a first name or nickname.
          </AppText>
        </View>
      ) : (
        <View style={{ marginTop: 20, gap: 12 }}>
          {kids.map((kid) => (
            <Pressable
              key={kid.id}
              onPress={() => router.push(`/child/${kid.id}`)}
              accessibilityRole="button"
              accessibilityLabel={`Open ${kid.name}`}
              style={({ pressed }) => [styles.row, pressed && { backgroundColor: colors.secondary }]}
            >
              <View style={styles.avatar}>
                <AppText variant="heading" color="#FFFFFF">
                  {kid.name.charAt(0).toUpperCase()}
                </AppText>
              </View>
              <AppText variant="heading" style={{ flex: 1, marginLeft: 16 }}>
                {kid.name}
              </AppText>
              <Feather name="chevron-right" size={28} color={colors.primaryDark} />
            </Pressable>
          ))}
        </View>
      )}
      <View style={{ marginTop: 28 }}>
        <Button title="Add a child" icon="plus" onPress={() => router.push('/children/new')} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  empty: { alignItems: 'center', paddingVertical: 48 },
  emptyBadge: { width: 96, height: 96, borderRadius: 48, backgroundColor: colors.secondary, alignItems: 'center', justifyContent: 'center' },
  row: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: radius.card, padding: 16, minHeight: 80 },
  avatar: { width: 52, height: 52, borderRadius: 26, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
});
