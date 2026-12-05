import { router } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { TitledScreen } from '@/components/screen';
import { Button, Txt } from '@/components/ui';
import { colors } from '@/theme/tokens';

/** An address the app has no screen for. */
export default function NotFoundScreen() {
  return (
    <TitledScreen title="الصفحة مو موجودة">
      <View style={styles.block}>
        <Txt variant="body" color={colors.muted}>
          الرابط اللي فتحته ما يودّي لشاشة في التطبيق.
        </Txt>
        <Button label="رجوع للرئيسية" onPress={() => router.replace('/')} style={styles.button} />
      </View>
    </TitledScreen>
  );
}

const styles = StyleSheet.create({
  block: { gap: 10 },
  button: { marginTop: 10 },
});
