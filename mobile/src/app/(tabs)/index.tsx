import { router, useIsFocused } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';

import { CubeIcon, ExternalIcon, ForwardIcon } from '@/components/icons';
import { IsoBuilding } from '@/components/iso-building';
import { useHeaderTop } from '@/components/screen';
import { Button, Chip, Field, Notice, Sheet, TextLink, Txt } from '@/components/ui';
import { BRIEF_MAX_CHARS, isApiError } from '@/lib/api';
import { api } from '@/lib/client';
import {
  BRIEF_OPTIONS,
  composeBrief,
  DEFAULT_BRIEF,
  DEFAULT_BRIEF_OPTIONS,
  projectNameFromBrief,
  startDesignFlow,
  type BriefOptionId,
} from '@/lib/design-flow';
import { WEBSITE_URL } from '@/lib/gallery';
import { useAppActive } from '@/lib/motion';
import { openExternal } from '@/lib/open-external';
import { useSession } from '@/lib/session';
import { colors, layout, radii } from '@/theme/tokens';

/** In the reference the drawing starts 34 px from the top and overhangs the dark area by 2. */
const MODEL_TOP = 34;
const MODEL_OVERHANG = 2;

type Step = 'describe' | 'confirm';

export default function HomeScreen() {
  const headerTop = useHeaderTop();
  const focused = useIsFocused();
  const appActive = useAppActive();
  const { status } = useSession();

  const [description, setDescription] = useState(DEFAULT_BRIEF);
  const [selected, setSelected] = useState<readonly BriefOptionId[]>(DEFAULT_BRIEF_OPTIONS);
  const [step, setStep] = useState<Step>('describe');
  const [starting, setStarting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const brief = composeBrief(description, selected);

  const toggle = (id: BriefOptionId) => {
    setSelected((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]));
  };

  const onDesign = () => {
    setProblem(null);
    if (!description.trim()) {
      setProblem('اكتب وصف المبنى أولاً: نوعه، عدد أدواره، وأي شيء تبيه فيه.');
      return;
    }
    if (status === 'loading') return;
    if (status === 'signedOut') {
      router.push('/sign-in');
      return;
    }
    setStep('confirm');
  };

  // Runs only from the confirmation step: a design counts against the
  // account's daily limit and cannot be stopped once it starts.
  const onConfirm = async () => {
    setProblem(null);
    setStarting(true);
    try {
      const started = await startDesignFlow(api, {
        brief,
        projectName: projectNameFromBrief(description),
        confirmed: true,
      });
      setStep('describe');
      router.push({
        pathname: '/progress',
        params: { projectId: started.projectId, jobId: started.jobId, title: started.projectName },
      });
    } catch (error) {
      setProblem(isApiError(error) ? error.message : 'ما بدأ التصميم. حاول مرة ثانية.');
    } finally {
      setStarting(false);
    }
  };

  return (
    <View style={styles.screen}>
      <ScrollView
        bounces={false}
        overScrollMode="never"
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets
        showsVerticalScrollIndicator={false}
        contentContainerStyle={styles.scroll}>
        <View style={styles.model}>
          <IsoBuilding
            entrance="rise"
            lit
            scan="loop"
            dimensions={{ front: '٢٠ م', side: '١٤ م' }}
            active={focused && appActive}
            accessibilityLabel="مجسّم عمارة من ستة أدوار يُبنى دوراً بعد دور"
            style={{ marginTop: headerTop - layout.headerTop + MODEL_TOP, marginBottom: -MODEL_OVERHANG }}
          />
          <View style={[styles.header, { paddingTop: headerTop }]}>
            <View style={styles.brand}>
              <CubeIcon size={26} color={colors.onInk} />
              <Txt variant="brand" color={colors.onInk} style={styles.brandWord}>
                ACS
              </Txt>
            </View>
          </View>
        </View>

        <Sheet style={styles.sheet}>
          {step === 'describe' ? (
            <>
              <Txt accessibilityRole="header" variant="screenTitle">
                صِف المبنى، وشوفه يقوم قدامك
              </Txt>
              <Field
                label="وصف المبنى"
                lines={3}
                value={description}
                onChangeText={setDescription}
                maxLength={BRIEF_MAX_CHARS}
              />
              {/* One row that slides sideways when the chips are wider than the screen. */}
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                keyboardShouldPersistTaps="handled"
                style={styles.chipStrip}
                contentContainerStyle={styles.chips}>
                {BRIEF_OPTIONS.map((option) => (
                  <Chip
                    key={option.id}
                    label={option.label}
                    selected={selected.includes(option.id)}
                    onToggle={() => toggle(option.id)}
                  />
                ))}
              </ScrollView>
              {problem ? <Notice kind="problem">{problem}</Notice> : null}
              <Button
                label="صمّم المبنى"
                icon={<ForwardIcon color={colors.surface} />}
                onPress={onDesign}
                style={styles.mainButton}
              />
              <TextLink
                label="أو ارفع مخططك: PDF أو صورة أو DXF"
                icon={<ExternalIcon size={14} color={colors.muted} />}
                accessibilityHint="يفتح موقع ACS في المتصفح، والرفع يتم من هناك"
                onPress={() => openExternal(WEBSITE_URL)}
              />
            </>
          ) : (
            <>
              <Txt accessibilityRole="header" variant="sheetTitle">
                تبدأ التصميم الحين؟
              </Txt>
              <Txt variant="secondary" color={colors.muted}>
                كل تصميم ينحسب من حدّك اليومي، وما يتوقف بعد ما يبدأ. راجع وصفك قبل ما تبدأ.
              </Txt>
              <View style={styles.quote}>
                <Txt variant="body" numberOfLines={5}>
                  {brief}
                </Txt>
              </View>
              {problem ? <Notice kind="problem">{problem}</Notice> : null}
              <Button
                label={starting ? 'نجهّز التصميم…' : 'ابدأ التصميم'}
                busy={starting}
                onPress={onConfirm}
                style={styles.mainButton}
              />
              <Button
                label="رجوع للوصف"
                variant="secondary"
                disabled={starting}
                onPress={() => {
                  setProblem(null);
                  setStep('describe');
                }}
              />
            </>
          )}
        </Sheet>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.surface },
  scroll: { flexGrow: 1 },
  model: { backgroundColor: colors.ink, overflow: 'hidden' },
  header: {
    position: 'absolute',
    top: 0,
    start: 0,
    end: 0,
    paddingHorizontal: layout.gutter,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: layout.minTap },
  brandWord: { letterSpacing: 0.5 },
  sheet: { flexGrow: 1, gap: 14, paddingBottom: 12 },
  // The strip runs edge to edge; its content keeps the sheet's side margin.
  // Each chip's tap target is 44 high around a 40 px chip, hence the -2.
  chipStrip: { flexGrow: 0, marginHorizontal: -layout.gutter, marginVertical: -2 },
  chips: { flexDirection: 'row', gap: 6, paddingHorizontal: layout.gutter },
  mainButton: { marginTop: 4 },
  quote: {
    backgroundColor: colors.field,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radii.control,
    paddingVertical: 12,
    paddingHorizontal: 14,
  },
});
