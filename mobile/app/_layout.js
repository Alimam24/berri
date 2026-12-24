import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { useFonts, Nunito_400Regular, Nunito_800ExtraBold, Nunito_900Black } from '@expo-google-fonts/nunito';
import { restoreSession } from '../src/auth';
import { initSounds } from '../src/play/sound';
import { colors } from '../src/theme';

export default function RootLayout() {
  const [fontsLoaded] = useFonts({ Nunito_400Regular, Nunito_800ExtraBold, Nunito_900Black });
  const [sessionReady, setSessionReady] = useState(false);
  useEffect(() => {
    Promise.allSettled([initSounds(), restoreSession()]).then(() => setSessionReady(true));
  }, []);
  if (!fontsLoaded || !sessionReady) {
    return <View style={{ flex: 1, backgroundColor: colors.surfaceTint }} />;
  }
  return (
    <SafeAreaProvider>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerShown: false,
          contentStyle: { backgroundColor: colors.surfaceTint },
          animation: 'slide_from_right',
        }}
      />
    </SafeAreaProvider>
  );
}
