/**
 * Web build of the viewer frame. A web view does not exist in the browser, so
 * this offers the same page as a plain link.
 */

import { Linking, StyleSheet, View } from 'react-native';

import { ExternalIcon } from '@/components/icons';
import { Button, Txt } from '@/components/ui';
import { colors, layout } from '@/theme/tokens';

import type { ViewerFrameProps } from './viewer-frame';

export function ViewerFrame({ url, title }: ViewerFrameProps) {
  return (
    <View style={styles.block}>
      <Txt variant="body" color={colors.muted}>
        في التطبيق يفتح المجسّم هنا داخل الشاشة. في المتصفح يفتح في صفحته.
      </Txt>
      <Button
        label="افتح المجسّم"
        accessibilityHint={`يفتح مجسّم ${title} في صفحته`}
        icon={<ExternalIcon size={18} color={colors.surface} />}
        onPress={() => void Linking.openURL(url)}
        style={styles.button}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  block: {
    flex: 1,
    backgroundColor: colors.surface,
    padding: layout.gutter,
    paddingTop: 22,
    gap: 10,
  },
  button: { marginTop: 10 },
});
