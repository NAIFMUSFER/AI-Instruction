/**
 * What the progress screen shows for a job, worked out only from what the
 * server reports: a state and a phase name. The server gives no percentage,
 * so the big number is "phases finished × 20 %" and nothing in between.
 */

import { floorsBuilt, REFERENCE_FLOORS } from './iso';

/** The phases a job goes through, in order, as the server names them. */
export const PHASES = ['UNDERSTANDING', 'LAYOUT', 'ROOM_DETAILS', 'REVIEW', 'SAVING'] as const;

export type Phase = (typeof PHASES)[number];

/** One step of the design per phase, in the design's wording. */
export const STEP_LABELS: Record<Phase, string> = {
  UNDERSTANDING: 'قراءة الوصف',
  LAYOUT: 'توزيع الغرف على الأدوار',
  ROOM_DETAILS: 'الجدران والأبواب والنوافذ',
  REVIEW: 'مراجعة التصميم',
  SAVING: 'تجهيز المجسّم',
};

export type StepStatus = 'done' | 'now' | 'todo';

export type ProgressStep = {
  phase: Phase;
  label: string;
  status: StepStatus;
  /** 1-based position, for the number shown in a step that has not started. */
  number: number;
};

export type ProgressOutcome = 'running' | 'done' | 'failed';

export type ProgressModel = {
  outcome: ProgressOutcome;
  /** Phases the server has finished: 0..5. */
  completed: number;
  /** `completed × 20`. */
  percent: number;
  /** `completed / 5`, for the bar and the building. */
  fraction: number;
  /** Floors standing on the model. */
  floors: number;
  steps: ProgressStep[];
};

export function isPhase(value: unknown): value is Phase {
  return typeof value === 'string' && (PHASES as readonly string[]).includes(value);
}

/** Position of a phase in the order above, or -1 for anything else. */
export function phaseIndex(phase: unknown): number {
  return isPhase(phase) ? PHASES.indexOf(phase) : -1;
}

/**
 * - `SUCCEEDED`: all five phases are finished.
 * - `RUNNING`: the phases before the reported one are finished and the
 *   reported one is running. An unknown or missing phase finishes nothing and
 *   marks no step as running, because the server said nothing we can show.
 * - anything else (`FAILED`, `INTERRUPTED`, `CANCELLED`, an unknown state):
 *   the job stopped; the phases before the reported one stay finished and no
 *   step is running.
 */
export function progressModel(
  job: { state?: string | null; phase?: string | null },
  floorCount: number = REFERENCE_FLOORS
): ProgressModel {
  const index = phaseIndex(job.phase);
  const outcome: ProgressOutcome =
    job.state === 'SUCCEEDED' ? 'done' : job.state === 'RUNNING' ? 'running' : 'failed';
  const completed = outcome === 'done' ? PHASES.length : Math.max(0, index);
  const fraction = completed / PHASES.length;
  const steps = PHASES.map((phase, position): ProgressStep => {
    let status: StepStatus = 'todo';
    if (position < completed) status = 'done';
    else if (outcome === 'running' && position === index) status = 'now';
    return { phase, label: STEP_LABELS[phase], status, number: position + 1 };
  });
  return {
    outcome,
    completed,
    percent: completed * (100 / PHASES.length),
    fraction,
    floors: floorsBuilt(fraction, floorCount),
    steps,
  };
}

// ── Polling ──────────────────────────────────────────────────────────────────

/** The job is read every four seconds while it runs. */
export const POLL_INTERVAL_MS = 4000;

/** Failures that will not go away by asking again. */
const FINAL_CODES = new Set(['AUTH_REQUIRED', 'INVALID_ID', 'REVISION_NOT_FOUND', 'PROJECT_NOT_AVAILABLE']);

export type PollPlan =
  /** Ask again after `delayMs`. */
  | { again: true; delayMs: number }
  /** Stop asking. */
  | { again: false };

/** After a successful read: keep asking only while the job is running. */
export function planAfterJob(job: { state?: string | null }): PollPlan {
  return job.state === 'RUNNING' ? { again: true, delayMs: POLL_INTERVAL_MS } : { again: false };
}

/**
 * After a failed read: a lost connection or a busy server is tried again
 * (waiting as long as `Retry-After` asks, never less than the usual interval);
 * a session that ended or a job that is not ours stops the polling.
 */
export function planAfterError(error: {
  code?: string;
  status?: number;
  retryAfterSeconds?: number | null;
}): PollPlan {
  const status = error.status ?? 0;
  if ((error.code && FINAL_CODES.has(error.code)) || status === 401 || status === 403 || status === 404) {
    return { again: false };
  }
  const asked = typeof error.retryAfterSeconds === 'number' ? error.retryAfterSeconds * 1000 : 0;
  return { again: true, delayMs: Math.max(POLL_INTERVAL_MS, asked) };
}
