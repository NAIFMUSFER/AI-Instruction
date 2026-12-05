import { Tabs } from 'expo-router/js-tabs';

import { TabBar, TABS } from '@/components/tab-bar';
import { colors } from '@/theme/tokens';

export default function TabsLayout() {
  return (
    <Tabs
      tabBar={(props) => <TabBar {...props} />}
      screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: colors.surface } }}>
      <Tabs.Screen name="index" options={{ title: TABS.index.label }} />
      <Tabs.Screen name="projects" options={{ title: TABS.projects.label }} />
      <Tabs.Screen name="gallery" options={{ title: TABS.gallery.label }} />
      <Tabs.Screen name="account" options={{ title: TABS.account.label }} />
    </Tabs>
  );
}
