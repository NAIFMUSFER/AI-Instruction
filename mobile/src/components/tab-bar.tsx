/**
 * The bottom navigation: 72 px (plus the device's bottom inset), four items.
 * The active item is cobalt with a 22×3 line above its icon.
 */

import type { BottomTabBarProps } from 'expo-router/js-tabs';
import type { ComponentType } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { CubeIcon, GridIcon, HomeIcon, UserIcon, type IconProps } from '@/components/icons';
import { Txt } from '@/components/ui';
import { colors, layout, radii } from '@/theme/tokens';

type TabDefinition = { label: string; Icon: ComponentType<IconProps> };

/** Route name → what the bar shows for it, in the design's order. */
export const TABS: Record<string, TabDefinition> = {
  index: { label: 'الرئيسية', Icon: HomeIcon },
  projects: { label: 'مشاريعي', Icon: CubeIcon },
  gallery: { label: 'المعرض', Icon: GridIcon },
  account: { label: 'الحساب', Icon: UserIcon },
};

/** Bottom padding of the bar in the reference; a device inset replaces it when larger. */
const BASE_BOTTOM_PADDING = 10;

export function TabBar({ state, emitter, navigateToTab, insets }: BottomTabBarProps) {
  const bottom = Math.max(insets.bottom, BASE_BOTTOM_PADDING);
  return (
    <View
      accessibilityRole="tablist"
      accessibilityLabel="التنقل الرئيسي"
      style={[styles.bar, { height: layout.tabBar - BASE_BOTTOM_PADDING + bottom, paddingBottom: bottom }]}>
      {state.routes.map((route, index) => {
        const tab = TABS[route.name];
        if (!tab) return null;
        const focused = index === state.index;
        const tint = focused ? colors.cobalt : colors.muted;
        const onPress = () => {
          const event = emitter.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
          if (!focused && !event.defaultPrevented) navigateToTab(route.key);
        };
        return (
          <Pressable
            key={route.key}
            accessibilityRole="tab"
            accessibilityLabel={tab.label}
            accessibilityState={{ selected: focused }}
            onPress={onPress}
            style={styles.item}>
            {focused ? <View style={styles.indicator} /> : null}
            <tab.Icon size={22} color={tint} strokeWidth={focused ? 1.8 : 1.6} />
            <Txt variant={focused ? 'tabActive' : 'tab'} color={tint} numberOfLines={1}>
              {tab.label}
            </Txt>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    backgroundColor: colors.surface,
    borderTopWidth: 1,
    borderTopColor: colors.hairline,
  },
  item: {
    flex: 1,
    minHeight: 52,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
  },
  indicator: {
    position: 'absolute',
    top: 0,
    width: 22,
    height: 3,
    borderRadius: radii.mark,
    backgroundColor: colors.cobalt,
  },
});
