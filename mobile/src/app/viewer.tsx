import { useIsFocused, useLocalSearchParams } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { goBack, StackHeader } from '@/components/screen';
import { Button, Notice } from '@/components/ui';
import { ViewerFrame } from '@/components/viewer-frame';
import { findGalleryItem, viewerUrl } from '@/lib/gallery';
import { useHydrated } from '@/lib/hydrated';
import { useAppActive } from '@/lib/motion';
import { colors, layout } from '@/theme/tokens';

type Params = { example?: string | string[] };

/**
 * A model from the gallery, shown by the product's own web viewer under the
 * app's header. Only examples listed in the gallery can be opened.
 */
export default function ViewerScreen() {
  const hydrated = useHydrated();
  return hydrated ? <Viewer /> : <View style={styles.screen} />;
}

function Viewer() {
  const params = useLocalSearchParams<Params>();
  const example = Array.isArray(params.example) ? params.example[0] : params.example;
  const item = findGalleryItem(example);
  const insets = useSafeAreaInsets();
  const focused = useIsFocused();
  const appActive = useAppActive();

  return (
    <View style={[styles.screen, { paddingBottom: insets.bottom }]}>
      <StackHeader title={item?.title ?? 'المجسّم'} style={styles.header} />
      {item ? (
        <ViewerFrame url={viewerUrl(item.id)} title={item.title} active={focused && appActive} />
      ) : (
        <View style={styles.missing}>
          <Notice kind="problem">هذا المجسّم مو موجود في المعرض.</Notice>
          <Button label="رجوع" onPress={goBack} />
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.ink },
  header: { paddingBottom: 12 },
  missing: { flex: 1, backgroundColor: colors.surface, padding: layout.gutter, gap: 14 },
});
