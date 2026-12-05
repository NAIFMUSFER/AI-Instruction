/**
 * Starting a design from the home screen.
 *
 * Pure orchestration over the API client, so it can be unit-tested with a
 * mocked `fetch`. A design costs money and counts against the account's daily
 * limit: this must only run after the person confirmed on screen.
 */

import { ApiError, BRIEF_MAX_CHARS, type ApiClient } from './api';
import { toArabicDigits } from './arabic';

/** The requirement chips of the home screen, in the design's order. */
export const BRIEF_OPTIONS = [
  { id: 'basement', label: 'قبو' },
  { id: 'lift', label: 'مصعد' },
  { id: 'parking', label: 'مواقف' },
  { id: 'roof', label: 'سطح مستغل' },
] as const;

export type BriefOptionId = (typeof BRIEF_OPTIONS)[number]['id'];

/** The chips that are on when the home screen opens (reference screen). */
export const DEFAULT_BRIEF_OPTIONS: readonly BriefOptionId[] = ['basement', 'lift'];

/** The description the reference screen opens with. */
export const DEFAULT_BRIEF = 'عمارة سكنية في الرياض، ستة أدوار، شقتان في كل دور، درج ومصعد في المنتصف.';

/** Name given to a project when the description has no usable first words. */
export const FALLBACK_PROJECT_NAME = 'مشروعي';

const PROJECT_NAME_MAX = 60;

/**
 * The text sent to the server: the description, then one line naming the
 * chips that are on. The server only takes text, so the chips travel in it.
 */
export function composeBrief(description: string, selected: readonly BriefOptionId[]): string {
  const base = description.trim();
  const labels = BRIEF_OPTIONS.filter((option) => selected.includes(option.id)).map((option) => option.label);
  if (!base || labels.length === 0) return base;
  return `${base}\nالمطلوب كذلك: ${labels.join('، ')}.`;
}

/** A short project name from the first clause of the description. */
export function projectNameFromBrief(description: string): string {
  const firstClause = description.trim().split(/[،,.\n؛:]/)[0]?.trim() ?? '';
  if (!firstClause) return FALLBACK_PROJECT_NAME;
  if (firstClause.length <= PROJECT_NAME_MAX) return firstClause;
  return `${firstClause.slice(0, PROJECT_NAME_MAX - 1).trimEnd()}…`;
}

export type DesignStart = {
  projectId: string;
  jobId: string;
  projectName: string;
  /** True when a job was already running and no new design was started. */
  resumed: boolean;
};

export type StartDesignFlowInput = {
  /** The full text for the server (see `composeBrief`). */
  brief: string;
  projectName: string;
  /** The person agreed on screen that this counts against the daily limit. */
  confirmed: true;
};

/**
 * 1. Open the project used last (or create the first one).
 * 2. Read its state. If a job is already running there, follow it instead of
 *    starting a second one: the server allows one at a time.
 * 3. An empty project is reused; a project that already holds a design is
 *    left alone and a new project is created, so nothing is overwritten.
 * 4. Start the design.
 */
export async function startDesignFlow(api: ApiClient, input: StartDesignFlowInput): Promise<DesignStart> {
  if (input.confirmed !== true) {
    throw new ApiError({ code: 'CONFIRMATION_REQUIRED', message: 'أكّد بدء التصميم أولاً.' });
  }
  const brief = input.brief.trim();
  if (!brief) throw new ApiError({ code: 'BRIEF_REQUIRED', message: 'اكتب وصف المبنى أولاً.' });
  const projectName = input.projectName.trim() || FALLBACK_PROJECT_NAME;

  const { project } = await api.bootstrapProject({ name: projectName });
  const state = await api.workspaceState(project.id);

  if (state.running_job) {
    return {
      projectId: project.id,
      jobId: state.running_job.id,
      projectName: project.name || projectName,
      resumed: true,
    };
  }
  if (!state.designer_enabled) {
    throw new ApiError({
      code: 'DESIGNER_NOT_ENABLED',
      message: 'التصميم غير مفعّل لحسابك حالياً. تواصل مع فريق ACS لتفعيله.',
    });
  }
  const limit = Math.min(state.designer_brief_max_chars, BRIEF_MAX_CHARS);
  if (brief.length > limit) {
    throw new ApiError({
      code: 'BRIEF_TOO_LONG',
      message: `وصف المبنى أطول من ${toArabicDigits(limit)} حرف. اختصره ثم حاول.`,
    });
  }

  const target = state.head === null ? project : await api.createProject(projectName);
  const job = await api.startDesign(target.id, {
    jobId: api.newJobId(),
    brief,
    expectedHead: null,
    confirmed: true,
  });
  return {
    projectId: target.id,
    jobId: job.id,
    projectName: target.name || projectName,
    resumed: false,
  };
}
