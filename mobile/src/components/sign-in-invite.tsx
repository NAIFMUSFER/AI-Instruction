import { router } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { Button, Txt } from '@/components/ui';
import { colors } from '@/theme/tokens';

export type SignInInviteProps = {
  title: string;
  text: string;
};

/** What a signed-out person sees where an account is needed: why, and one button. */
export function SignInInvite({ title, text }: SignInInviteProps) {
  return (
    <View style={styles.block}>
      <Txt accessibilityRole="header" variant="sheetTitle">
        {title}
      </Txt>
      <Txt variant="body" color={colors.muted}>
        {text}
      </Txt>
      <Button label="سجّل الدخول" onPress={() => router.push('/sign-in')} style={styles.button} />
    </View>
  );
}

const styles = StyleSheet.create({
  block: { gap: 10 },
  button: { marginTop: 10 },
});
