import { Alexandria_200ExtraLight } from '@expo-google-fonts/alexandria/200ExtraLight';
import { Alexandria_300Light } from '@expo-google-fonts/alexandria/300Light';
import { Alexandria_400Regular } from '@expo-google-fonts/alexandria/400Regular';
import { Alexandria_500Medium } from '@expo-google-fonts/alexandria/500Medium';
import { Alexandria_600SemiBold } from '@expo-google-fonts/alexandria/600SemiBold';
import { Alexandria_700Bold } from '@expo-google-fonts/alexandria/700Bold';
import { useFonts } from 'expo-font';
import { LocaleProvider, Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { I18nManager, Platform, StyleSheet, View } from 'react-native';

import { SessionProvider } from '@/lib/session';
import { colors } from '@/theme/tokens';

// Keep the splash screen up until the fonts are in (or have failed).
SplashScreen.preventAutoHideAsync().catch(() => {});

// The app is Arabic-only. The expo-localization plugin (`forcesRTL` in
// app.json) makes native builds right-to-left from the first launch; this
// covers a host without the plugin applied, such as Expo Go, where it takes
// effect on the next launch.
if (Platform.OS !== 'web' && !I18nManager.isRTL) {
  I18nManager.allowRTL(true);
  I18nManager.forceRTL(true);
}

export default function RootLayout() {
  // One family name per weight: the name alone selects the face on iOS,
  // Android and web, with no reliance on fontWeight matching.
  const [fontsLoaded, fontError] = useFonts({
    Alexandria_200ExtraLight,
    Alexandria_300Light,
    Alexandria_400Regular,
    Alexandria_500Medium,
    Alexandria_600SemiBold,
    Alexandria_700Bold,
  });
  const fontsSettled = fontsLoaded || fontError !== null;

  useEffect(() => {
    if (fontsSettled) SplashScreen.hideAsync().catch(() => {});
  }, [fontsSettled]);

  // If the fonts failed the app still opens, in the system font.
  if (!fontsSettled) return null;

  return (
    <View style={styles.backdrop}>
      <View style={styles.frame}>
        <LocaleProvider direction="rtl">
          <SessionProvider>
            <StatusBar style="light" />
            <Stack screenOptions={{ headerShown: false, contentStyle: styles.content }}>
              <Stack.Screen name="(tabs)" />
              <Stack.Screen name="sign-in" />
              <Stack.Screen name="progress" />
              <Stack.Screen name="viewer" />
            </Stack>
          </SessionProvider>
        </LocaleProvider>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.ink },
  // A phone-width column when the web build is opened on a wide screen.
  frame: {
    flex: 1,
    width: '100%',
    alignSelf: 'center',
    ...Platform.select({ web: { maxWidth: 480 }, default: {} }),
  },
  content: { backgroundColor: colors.surface },
});
