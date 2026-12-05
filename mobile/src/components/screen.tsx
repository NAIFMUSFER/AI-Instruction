/**
 * Screen scaffolding shared by the routes: the dark top area with its header,
 * and the white sheet that rides over it.
 */

import { router } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { BackIcon } from '@/components/icons';
import { IconButtonOnInk, Sheet, Txt } from '@/components/ui';
import { colors, layout } from '@/theme/tokens';

/**
 * Top padding of a header: 52 px in the reference (an iPhone status bar plus
 * 5), and never less than the device's own inset plus 5.
 */
export function useHeaderTop(): number {
  const insets = useSafeAreaInsets();
  return Math.max(insets.top + 5, layout.headerTop);
}

/** Bottom padding that clears the home indicator. */
export function useBottomSpace(minimum = 20): number {
  const insets = useSafeAreaInsets();
  return Math.max(insets.bottom, minimum);
}

/** Goes back, or to the home tab when there is nothing to go back to. */
export function goBack() {
  if (router.canGoBack()) router.back();
  else router.replace('/');
}

export type StackHeaderProps = {
  /** Shown in the middle of the header. */
  title?: string;
  /** 'title': 16/500 on-ink. 'caption': 14/400, quieter. */
  tone?: 'title' | 'caption';
  onBack?: () => void;
  style?: StyleProp<ViewStyle>;
};

/** Header of a pushed screen: round back button, centred title. */
export function StackHeader({ title, tone = 'title', onBack = goBack, style }: StackHeaderProps) {
  const top = useHeaderTop();
  return (
    <View style={[styles.stackHeader, { paddingTop: top }, style]}>
      <IconButtonOnInk accessibilityLabel="رجوع" onPress={onBack}>
        <BackIcon color={colors.onInk} />
      </IconButtonOnInk>
      {title ? (
        <Txt
          accessibilityRole="header"
          variant={tone === 'title' ? 'headerTitle' : 'headerCaption'}
          color={tone === 'title' ? colors.onInk : colors.onInkMuted}
          numberOfLines={1}
          center
          style={styles.stackTitle}>
          {title}
        </Txt>
      ) : (
        <View style={styles.stackTitle} />
      )}
      <View style={styles.headerSpacer} />
    </View>
  );
}

export type TitledScreenProps = {
  title: string;
  children: ReactNode;
};

/**
 * A tab screen without the model: a short dark band with the screen title,
 * and the sheet over it holding the content.
 */
export function TitledScreen({ title, children }: TitledScreenProps) {
  const top = useHeaderTop();
  return (
    <View style={styles.screen}>
      <View style={[styles.band, { paddingTop: top }]}>
        <View style={styles.bandTitle}>
          <Txt accessibilityRole="header" variant="screenTitle" color={colors.onInk} numberOfLines={1}>
            {title}
          </Txt>
        </View>
      </View>
      <Sheet style={styles.fill}>{children}</Sheet>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.surface },
  fill: { flex: 1 },
  stackHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: layout.gutter,
    gap: 12,
  },
  stackTitle: { flex: 1 },
  headerSpacer: { width: layout.minTap },
  band: {
    backgroundColor: colors.ink,
    paddingHorizontal: layout.gutter,
    paddingBottom: layout.sheetOverlap + 20,
  },
  bandTitle: { minHeight: layout.minTap, justifyContent: 'center' },
});
