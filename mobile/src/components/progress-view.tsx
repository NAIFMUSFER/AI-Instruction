/**
 * The progress screen, as a picture of what it is given.
 *
 * It shows only what the server said about the job: a state and a phase name.
 * It has no clock of its own: nothing here moves forward unless the `job`
 * prop changes.
 */

import { ScrollView, StyleSheet, View } from 'react-native';

import { ExternalIcon } from '@/components/icons';
import { IsoBuilding } from '@/components/iso-building';
import { StackHeader, useBottomSpace, useHeaderTop } from '@/components/screen';
import { Button, Notice, ProgressBar, Sheet, StepsList, Txt } from '@/components/ui';
import { formatPercent } from '@/lib/arabic';
import { progressModel } from '@/lib/progress';
import { colors, layout } from '@/theme/tokens';

/**
 * The sheet starts 430 px from the top, as in the reference. The drawing
 * starts at 90, not the reference's 74: at 74 the roof of the finished
 * building runs into the project's name in the header.
 */
const MODEL_TOP = 90;

export type ProgressJob = {
  state?: string | null;
  phase?: string | null;
  /** Arabic, from the server, for a job that stopped. */
  error_message?: string | null;
};

export type ProgressFollowing =
  /** `job` is what the server said last. */
  | { kind: 'ok' }
  /** The last read failed and another one is coming. */
  | { kind: 'retrying' }
  /** The job cannot be read any more (the session ended, or it is not ours). */
  | { kind: 'stopped'; message: string; needsSignIn: boolean }
  /** There is no job to follow. */
  | { kind: 'none' };

export type ProgressViewProps = {
  /** The project's name, shown quietly in the header. */
  projectName?: string;
  job: ProgressJob;
  following: ProgressFollowing;
  /** False stops all motion: the screen is not focused or the app is not active. */
  active: boolean;
  onBack: () => void;
  onHome: () => void;
  onSignIn: () => void;
  onOpenWebsite: () => void;
};

const STOPPED_FALLBACK = 'توقف التصميم قبل ما يكتمل. ارجع للرئيسية وابدأ من جديد.';

export function ProgressView({
  projectName,
  job,
  following,
  active,
  onBack,
  onHome,
  onSignIn,
  onOpenWebsite,
}: ProgressViewProps) {
  const headerTop = useHeaderTop();
  const bottom = useBottomSpace(20);
  const model = progressModel(job);

  const nothing = following.kind === 'none';
  const lost = following.kind === 'stopped';
  const done = !nothing && !lost && model.outcome === 'done';
  const failed = !nothing && !lost && model.outcome === 'failed';
  const running = !nothing && !lost && model.outcome === 'running';

  const title = nothing
    ? 'ما فيه تصميم نتابعه'
    : lost
      ? 'ما قدرنا نتابع التصميم'
      : done
        ? 'مبناك جاهز'
        : failed
          ? 'ما اكتمل التصميم'
          : 'جارٍ تصميم مبناك';

  const built = nothing ? 0 : model.floors;

  return (
    <View style={styles.screen}>
      <ScrollView
        bounces={false}
        overScrollMode="never"
        showsVerticalScrollIndicator={false}
        contentContainerStyle={styles.scroll}>
        <View style={styles.model}>
          <IsoBuilding
            entrance="none"
            built={built}
            lit={done}
            scan={nothing ? 'off' : 'rest'}
            footprint
            active={active}
            accessibilityLabel="المبنى يُبنى دوراً بعد دور حسب تقدّم التصميم"
            style={{ marginTop: headerTop - layout.headerTop + MODEL_TOP }}
          />
          <StackHeader tone="caption" title={projectName} onBack={onBack} style={styles.header} />
        </View>

        <Sheet style={[styles.sheet, { paddingBottom: bottom }]}>
          <View style={styles.titleRow}>
            <Txt accessibilityRole="header" variant="sheetTitle" style={styles.title}>
              {title}
            </Txt>
            {nothing ? null : (
              <Txt variant="bigNumber" color={colors.cobalt} accessibilityLiveRegion="polite">
                {formatPercent(model.percent)}
              </Txt>
            )}
          </View>

          {nothing ? null : <ProgressBar fraction={model.fraction} active={active} />}

          {running || done ? (
            <View style={styles.steps}>
              <StepsList steps={model.steps} active={active} />
            </View>
          ) : null}

          {failed ? <Notice kind="problem">{job.error_message?.trim() || STOPPED_FALLBACK}</Notice> : null}
          {lost ? <Notice kind="problem">{following.message}</Notice> : null}
          {nothing ? (
            <Notice>ابدأ تصميماً من الرئيسية، أو افتح مشروعاً جارياً من «مشاريعي».</Notice>
          ) : null}

          <View style={styles.actions}>
            {running ? (
              <Txt variant="link" color={colors.muted} center accessibilityLiveRegion="polite">
                {following.kind === 'retrying'
                  ? 'انقطع الاتصال، ونحاول مرة ثانية. التصميم مكمّل على الخادم.'
                  : 'التصميم يكمل على الخادم حتى لو قفلت التطبيق. ترجع له من «مشاريعي».'}
              </Txt>
            ) : null}

            {done ? (
              <Button
                label="افتح مشروعك في موقع ACS"
                icon={<ExternalIcon size={18} color={colors.surface} />}
                accessibilityHint="يفتح الموقع في المتصفح، وتدخل بحسابك نفسه"
                onPress={onOpenWebsite}
              />
            ) : null}

            {failed || nothing ? <Button label="رجوع للرئيسية" onPress={onHome} /> : null}

            {lost ? (
              <>
                <Txt variant="link" color={colors.muted} center>
                  إذا كان التصميم بدأ، فهو مكمّل على الخادم.
                </Txt>
                {following.needsSignIn ? (
                  <Button label="سجّل الدخول" onPress={onSignIn} />
                ) : (
                  <Button label="رجوع للرئيسية" onPress={onHome} />
                )}
              </>
            ) : null}
          </View>
        </Sheet>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.surface },
  scroll: { flexGrow: 1 },
  model: {
    backgroundColor: colors.ink,
    overflow: 'hidden',
    paddingBottom: layout.sheetOverlap,
  },
  header: { position: 'absolute', top: 0, start: 0, end: 0 },
  sheet: { flexGrow: 1, gap: 12 },
  titleRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', gap: 12 },
  title: { flexShrink: 1 },
  steps: { marginTop: 4 },
  actions: { marginTop: 'auto', gap: 12 },
});
