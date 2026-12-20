// Parent · Welcome
import { View } from 'react-native';
import { router } from 'expo-router';
import { useSession } from '../src/auth';
import { AppText, Button, Logo, Screen } from '../src/components';
import { colors } from '../src/theme';
import { useLayout } from '../src/useLayout';

export default function Welcome() {
  const { isTablet } = useLayout();
  const session = useSession();
  return (
    <Screen>
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
        <Logo size={isTablet ? 140 : 104} />
        <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 24, maxWidth: 420 }}>
          Stories that build friendship skills, and drawing challenges that grow big ideas. For children aged 9 to 12.
        </AppText>
      </View>
      <View style={{ paddingBottom: 24, gap: 8 }}>
        {session ? (
          <>
            <AppText variant="small" color={colors.inkMuted} center>
              Logged in as {session.email}
            </AppText>
            <Button title="Continue" icon="arrow-right" onPress={() => router.push('/children')} />
          </>
        ) : (
          <>
            <AppText variant="small" color={colors.inkMuted} center>
              For grown-ups: create an account, then set up your child.
            </AppText>
            <Button title="Get started" icon="arrow-right" onPress={() => router.push('/signup')} />
            <Button title="I already have an account" variant="text" onPress={() => router.push('/login')} />
          </>
        )}
      </View>
    </Screen>
  );
}
