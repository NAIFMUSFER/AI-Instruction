import { router, useIsFocused, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { ProgressView, type ProgressFollowing, type ProgressJob } from '@/components/progress-view';
import { goBack } from '@/components/screen';
import { isApiError, isUuid } from '@/lib/api';
import { api } from '@/lib/client';
import { WEBSITE_URL } from '@/lib/gallery';
import { useHydrated } from '@/lib/hydrated';
import { useAppActive } from '@/lib/motion';
import { openExternal } from '@/lib/open-external';
import { planAfterError, planAfterJob, type PollPlan } from '@/lib/progress';
import { useSession } from '@/lib/session';
import { colors } from '@/theme/tokens';

type Params = {
  /** With `jobId`: the job is read from the server every four seconds. */
  projectId?: string | string[];
  jobId?: string | string[];
  /** The project's name, for the header. */
  title?: string | string[];
  /** A state and phase already known when the screen opens. */
  state?: string | string[];
  phase?: string | string[];
};

function one(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

/**
 * Progress of one design job.
 *
 * Given a project and a job id it follows the job on the server while the
 * screen is in front; the server reports a phase name and this screen shows
 * exactly that. There is no cancel route and no notification: leaving the
 * screen stops the asking, not the design.
 *
 * Without ids it shows the `state` and `phase` it was opened with, as they
 * are, and never moves on its own.
 */
export default function ProgressScreen() {
  // The query is read once, when the screen's state is first made.
  const hydrated = useHydrated();
  return hydrated ? <Following /> : <View style={styles.waiting} />;
}

function Following() {
  const params = useLocalSearchParams<Params>();
  const projectId = one(params.projectId);
  const jobId = one(params.jobId);
  const givenState = one(params.state);
  const givenPhase = one(params.phase);

  const followable = isUuid(projectId) && isUuid(jobId);
  const described = givenState !== undefined || givenPhase !== undefined;

  const focused = useIsFocused();
  const appActive = useAppActive();
  const inFront = focused && appActive;

  const [job, setJob] = useState<ProgressJob>({
    state: givenState ?? 'RUNNING',
    phase: givenPhase ?? null,
    error_message: null,
  });
  const [following, setFollowing] = useState<ProgressFollowing>(
    followable || described ? { kind: 'ok' } : { kind: 'none' }
  );

  const running = job.state === 'RUNNING';
  const stopped = following.kind === 'stopped';

  // Signing in again (from the button this screen offers) resumes the asking.
  const { status } = useSession();
  useEffect(() => {
    if (status !== 'signedIn') return;
    setFollowing((current) => (current.kind === 'stopped' && current.needsSignIn ? { kind: 'ok' } : current));
  }, [status]);

  useEffect(() => {
    if (!followable || !inFront || !running || stopped) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const ask = async () => {
      let plan: PollPlan;
      try {
        const next = await api.getJob(projectId, jobId);
        if (cancelled) return;
        setJob({ state: next.state, phase: next.phase, error_message: next.error_message });
        setFollowing({ kind: 'ok' });
        plan = planAfterJob(next);
      } catch (error) {
        if (cancelled) return;
        const failure = isApiError(error) ? error : null;
        plan = planAfterError(failure ?? {});
        if (plan.again) {
          setFollowing({ kind: 'retrying' });
        } else {
          setFollowing({
            kind: 'stopped',
            message: failure?.message ?? 'ما قدرنا نقرأ حالة التصميم.',
            needsSignIn: failure?.code === 'AUTH_REQUIRED' || failure?.status === 401,
          });
        }
      }
      if (!cancelled && plan.again) timer = setTimeout(ask, plan.delayMs);
    };

    void ask();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [followable, inFront, running, stopped, projectId, jobId]);

  return (
    <ProgressView
      projectName={one(params.title)}
      job={job}
      following={following}
      active={inFront}
      onBack={goBack}
      onHome={() => router.replace('/')}
      onSignIn={() => router.push('/sign-in')}
      onOpenWebsite={() => void openExternal(WEBSITE_URL)}
    />
  );
}

const styles = StyleSheet.create({
  waiting: { flex: 1, backgroundColor: colors.ink },
});
