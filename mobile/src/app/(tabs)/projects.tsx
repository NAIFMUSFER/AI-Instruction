import { router, useIsFocused } from 'expo-router';
import { useEffect, useState } from 'react';
import { FlatList, Pressable, RefreshControl, StyleSheet, View } from 'react-native';

import { CubeIcon, ExternalIcon, RowChevronIcon } from '@/components/icons';
import { TitledScreen } from '@/components/screen';
import { SignInInvite } from '@/components/sign-in-invite';
import { Button, Notice, Spinner, TextLink, Txt } from '@/components/ui';
import { isApiError, type Project } from '@/lib/api';
import { formatDate } from '@/lib/arabic';
import { api } from '@/lib/client';
import { WEBSITE_URL } from '@/lib/gallery';
import { useAppActive } from '@/lib/motion';
import { openExternal } from '@/lib/open-external';
import { useSession } from '@/lib/session';
import { colors, layout, radii } from '@/theme/tokens';

export default function ProjectsScreen() {
  const { status } = useSession();
  return (
    <TitledScreen title="مشاريعي">
      {status === 'signedIn' ? <ProjectList /> : null}
      {status === 'signedOut' ? (
        <SignInInvite
          title="مشاريعك تنحفظ في حسابك"
          text="سجّل الدخول وتلقى هنا كل مبنى صمّمته، وترجع له متى ما بغيت."
        />
      ) : null}
    </TitledScreen>
  );
}

type Load =
  | { kind: 'loading' }
  | { kind: 'ready'; projects: Project[] }
  | { kind: 'error'; message: string };

type OpenNote = { text: string; problem: boolean; website: boolean };

async function readProjects(): Promise<Load> {
  try {
    return { kind: 'ready', projects: await api.listProjects() };
  } catch (error) {
    return {
      kind: 'error',
      message: isApiError(error) ? error.message : 'ما قدرنا نحمّل مشاريعك. تأكد من الاتصال وحاول مرة ثانية.',
    };
  }
}

function ProjectList() {
  const focused = useIsFocused();
  const appActive = useAppActive();
  const [load, setLoad] = useState<Load>({ kind: 'loading' });
  const [refreshing, setRefreshing] = useState(false);
  const [opening, setOpening] = useState<string | null>(null);
  const [note, setNote] = useState<OpenNote | null>(null);

  // Read the list each time the tab comes to the front, so a project made
  // from the home screen is here on return.
  useEffect(() => {
    if (!focused) return;
    let cancelled = false;
    void readProjects().then((next) => {
      if (cancelled) return;
      // A quiet re-read that fails keeps the list already on screen.
      setLoad((current) => (next.kind === 'error' && current.kind === 'ready' ? current : next));
    });
    return () => {
      cancelled = true;
    };
  }, [focused]);

  const onRefresh = async () => {
    setRefreshing(true);
    setNote(null);
    setLoad(await readProjects());
    setRefreshing(false);
  };

  const onRetry = async () => {
    setLoad({ kind: 'loading' });
    setLoad(await readProjects());
  };

  // A project with a design running opens its progress. The app cannot show
  // a finished project's own model yet, so it says where that opens.
  const onOpen = async (project: Project) => {
    if (opening) return;
    setNote(null);
    setOpening(project.id);
    try {
      const state = await api.workspaceState(project.id);
      if (state.running_job?.design) {
        router.push({
          pathname: '/progress',
          params: { projectId: project.id, jobId: state.running_job.id, title: project.name },
        });
      } else if (state.running_job) {
        setNote({
          text: `«${project.name}» عليه عملية جارية الحين. تابعها من موقع ACS بحسابك نفسه.`,
          problem: false,
          website: true,
        });
      } else {
        setNote({
          text: `«${project.name}» ما عليه تصميم جارٍ الحين. مجسّمه يفتح من موقع ACS بحسابك نفسه.`,
          problem: false,
          website: true,
        });
      }
    } catch (error) {
      setNote({
        text: isApiError(error) ? error.message : 'ما قدرنا نفتح المشروع. حاول مرة ثانية.',
        problem: true,
        website: false,
      });
    } finally {
      setOpening(null);
    }
  };

  if (load.kind === 'loading') {
    return (
      <View accessibilityLiveRegion="polite" style={styles.loading}>
        <Spinner active={focused && appActive} />
        <Txt variant="secondary" color={colors.muted}>
          نحمّل مشاريعك…
        </Txt>
      </View>
    );
  }

  if (load.kind === 'error') {
    return (
      <View style={styles.block}>
        <Notice kind="problem">{load.message}</Notice>
        <Button label="حاول مرة ثانية" variant="secondary" onPress={onRetry} />
      </View>
    );
  }

  // The wrapper, not the list, runs edge to edge: with a refresh control the
  // web build applies the list's own style twice.
  return (
    <View style={styles.bleed}>
      <FlatList
        data={load.projects}
        keyExtractor={(project) => project.id}
        style={styles.list}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            tintColor={colors.cobalt}
            colors={[colors.cobalt]}
          />
        }
        ListHeaderComponent={
          note ? (
            <View style={styles.note}>
              <Notice kind={note.problem ? 'problem' : 'info'}>{note.text}</Notice>
              {note.website ? (
                <TextLink
                  label="افتح موقع ACS"
                  color={colors.cobalt}
                  icon={<ExternalIcon size={14} color={colors.cobalt} />}
                  accessibilityHint="يفتح الموقع في المتصفح"
                  onPress={() => void openExternal(WEBSITE_URL)}
                />
              ) : null}
            </View>
          ) : undefined
        }
        ListEmptyComponent={
          <View style={styles.block}>
            <Txt accessibilityRole="header" variant="sheetTitle">
              ما عندك مشاريع للحين
            </Txt>
            <Txt variant="body" color={colors.muted}>
              صِف مبناك في الرئيسية، وأول ما يبدأ تصميمه تلقاه هنا.
            </Txt>
            <Button label="ابدأ من الرئيسية" onPress={() => router.navigate('/')} style={styles.emptyButton} />
          </View>
        }
        renderItem={({ item }) => {
          const date = formatDate(item.created_at);
          const busy = opening === item.id;
          return (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={date ? `${item.name}، ${date}` : item.name}
              accessibilityHint="يفتح المشروع"
              accessibilityState={{ busy }}
              onPress={() => void onOpen(item)}
              style={({ pressed }) => [styles.row, pressed ? styles.rowPressed : null]}>
              <View style={styles.rowMark}>
                <CubeIcon size={22} color={colors.cobalt} />
              </View>
              <View style={styles.rowText}>
                <Txt variant="rowTitle" numberOfLines={1}>
                  {item.name}
                </Txt>
                {date ? (
                  <Txt variant="label" color={colors.muted}>
                    {date}
                  </Txt>
                ) : null}
              </View>
              {busy ? <Spinner size={20} active={focused && appActive} /> : <RowChevronIcon color={colors.muted} />}
            </Pressable>
          );
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  loading: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: layout.minTap },
  block: { gap: 10 },
  emptyButton: { marginTop: 10 },
  bleed: { flex: 1, marginHorizontal: -layout.gutter },
  list: { flex: 1 },
  listContent: { flexGrow: 1, paddingHorizontal: layout.gutter, paddingBottom: 20 },
  note: { gap: 2, marginBottom: 8 },
  row: {
    minHeight: 68,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: colors.hairline,
  },
  rowPressed: { backgroundColor: colors.field },
  rowMark: {
    width: 44,
    height: 44,
    borderRadius: radii.floorButton,
    backgroundColor: colors.cobaltTint,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rowText: { flex: 1, gap: 2 },
});
