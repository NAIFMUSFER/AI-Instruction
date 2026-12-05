import { router } from 'expo-router';
import { FlatList, Pressable, StyleSheet, View } from 'react-native';

import { CubeIcon, RowChevronIcon } from '@/components/icons';
import { TitledScreen } from '@/components/screen';
import { Txt } from '@/components/ui';
import { GALLERY, type GalleryItem } from '@/lib/gallery';
import { colors, layout, radii } from '@/theme/tokens';

/** Ready models anyone can open. The cards come from `GALLERY`; add an item there to add a card. */
export default function GalleryScreen() {
  return (
    <TitledScreen title="المعرض">
      <FlatList
        data={GALLERY}
        keyExtractor={(item) => item.id}
        style={styles.list}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
        ListHeaderComponent={
          <Txt variant="body" color={colors.muted} style={styles.intro}>
            مبانٍ جاهزة تفتحها وتلف حولها وتدخل أدوارها.
          </Txt>
        }
        renderItem={({ item }) => <GalleryCard item={item} />}
      />
    </TitledScreen>
  );
}

function GalleryCard({ item }: { item: GalleryItem }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${item.title}، ${item.note}`}
      accessibilityHint="يفتح المجسّم"
      onPress={() => router.push({ pathname: '/viewer', params: { example: item.id } })}
      style={({ pressed }) => [styles.card, pressed ? styles.cardPressed : null]}>
      <View style={styles.mark}>
        <CubeIcon size={28} color={colors.onInk} />
      </View>
      <View style={styles.text}>
        <Txt variant="rowTitle" numberOfLines={1}>
          {item.title}
        </Txt>
        <Txt variant="secondary" color={colors.muted} numberOfLines={2}>
          {item.note}
        </Txt>
      </View>
      <RowChevronIcon color={colors.muted} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  list: { flex: 1, marginHorizontal: -layout.gutter },
  listContent: { paddingHorizontal: layout.gutter, paddingBottom: 20, gap: 12 },
  intro: { marginBottom: 4 },
  card: {
    minHeight: 84,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    padding: 12,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radii.control,
    backgroundColor: colors.surface,
  },
  cardPressed: { backgroundColor: colors.field },
  mark: {
    width: 60,
    height: 60,
    borderRadius: radii.floorButton,
    backgroundColor: colors.ink,
    alignItems: 'center',
    justifyContent: 'center',
  },
  text: { flex: 1, gap: 2 },
});
