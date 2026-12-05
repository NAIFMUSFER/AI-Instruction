import assert from 'node:assert/strict';
import { test } from 'node:test';

import { ApiError, createApiClient } from '../api';
import {
  BRIEF_OPTIONS,
  composeBrief,
  DEFAULT_BRIEF,
  DEFAULT_BRIEF_OPTIONS,
  FALLBACK_PROJECT_NAME,
  projectNameFromBrief,
  startDesignFlow,
} from '../design-flow';
import {
  failure,
  JOB_ID,
  json,
  mockFetch,
  NOW_MS,
  OTHER_PROJECT_ID,
  PROJECT_ID,
  recordingStore,
  sessionWith,
  type Reply,
} from './helpers';

function setup(replies: Reply[]) {
  const net = mockFetch(replies);
  const { store } = recordingStore(sessionWith(3600));
  const api = createApiClient({ store, fetch: net.fetch, now: () => NOW_MS, uuid: () => JOB_ID });
  return { api, net };
}

const project = { id: PROJECT_ID, name: 'مشروعي', created_at: '2026-12-01T10:00:00Z' };
const emptyState = {
  ok: true,
  head: null,
  running_job: null,
  last_failed_job: null,
  designer_enabled: true,
  designer_daily_limit: 1,
  designer_brief_max_chars: 20000,
};
const runningJob = { ok: true, job: { id: JOB_ID, state: 'RUNNING', kind: 'design', phase: 'UNDERSTANDING' } };

test('the home screen opens with the reference description and chips', () => {
  assert.equal(DEFAULT_BRIEF, 'عمارة سكنية في الرياض، ستة أدوار، شقتان في كل دور، درج ومصعد في المنتصف.');
  assert.deepEqual(
    BRIEF_OPTIONS.map((option) => option.label),
    ['قبو', 'مصعد', 'مواقف', 'سطح مستغل']
  );
  assert.deepEqual([...DEFAULT_BRIEF_OPTIONS], ['basement', 'lift']);
});

test('composeBrief adds one line naming the chips that are on, in the design order', () => {
  assert.equal(composeBrief('  فيلا دورين  ', []), 'فيلا دورين');
  assert.equal(composeBrief('فيلا دورين', ['lift']), 'فيلا دورين\nالمطلوب كذلك: مصعد.');
  assert.equal(composeBrief('فيلا دورين', ['roof', 'basement']), 'فيلا دورين\nالمطلوب كذلك: قبو، سطح مستغل.');
  assert.equal(composeBrief('   ', ['lift']), '');
});

test('projectNameFromBrief takes the first clause and keeps it short', () => {
  assert.equal(projectNameFromBrief(DEFAULT_BRIEF), 'عمارة سكنية في الرياض');
  assert.equal(projectNameFromBrief('فيلا.\nدورين'), 'فيلا');
  assert.equal(projectNameFromBrief('   '), FALLBACK_PROJECT_NAME);
  assert.equal(projectNameFromBrief('، ثم شيء'), FALLBACK_PROJECT_NAME);
  const long = projectNameFromBrief('ب'.repeat(200));
  assert.equal(long.length, 60);
  assert.ok(long.endsWith('…'));
});

test('an empty project is reused: bootstrap, state, then one design call', async () => {
  const { api, net } = setup([json({ ok: true, project, created: false }), json(emptyState), json(runningJob, 202)]);
  const started = await startDesignFlow(api, { brief: ' عمارة ستة أدوار ', projectName: 'عمارة', confirmed: true });

  assert.deepEqual(started, { projectId: PROJECT_ID, jobId: JOB_ID, projectName: 'مشروعي', resumed: false });
  assert.deepEqual(
    net.calls.map((call) => [call.path, call.body.action ?? null]),
    [
      ['/v1/auth/bootstrap-project', null],
      [`/v1/projects/${PROJECT_ID}/workspace`, 'state'],
      [`/v1/projects/${PROJECT_ID}/workspace`, 'design'],
    ]
  );
  assert.deepEqual(net.calls[0].body, { name: 'عمارة' });
  assert.deepEqual(net.calls[2].body, {
    action: 'design',
    job_id: JOB_ID,
    brief: 'عمارة ستة أدوار',
    expected_head: null,
    confirmed: true,
  });
});

test('a project that already holds a design is left alone: a new project gets the design', async () => {
  const created = { id: OTHER_PROJECT_ID, name: 'عمارة', created_at: '2026-12-05T12:00:00Z' };
  const { api, net } = setup([
    json({ ok: true, project, created: false }),
    json({ ...emptyState, head: 'rev-3' }),
    json({ ok: true, projects: [created] }),
    json(runningJob, 202),
  ]);
  const started = await startDesignFlow(api, { brief: 'عمارة', projectName: 'عمارة', confirmed: true });

  assert.deepEqual(started, { projectId: OTHER_PROJECT_ID, jobId: JOB_ID, projectName: 'عمارة', resumed: false });
  assert.deepEqual(net.calls[2].body, { action: 'create', name: 'عمارة' });
  assert.equal(net.calls[3].path, `/v1/projects/${OTHER_PROJECT_ID}/workspace`);
  assert.equal(net.calls[3].body.expected_head, null);
});

test('a job already running is followed: no design call is made', async () => {
  const { api, net } = setup([
    json({ ok: true, project, created: false }),
    json({ ...emptyState, head: 'rev-3', running_job: { id: JOB_ID, design: true, kind: 'design', created_at: null } }),
  ]);
  const started = await startDesignFlow(api, { brief: 'عمارة', projectName: 'عمارة', confirmed: true });
  assert.deepEqual(started, { projectId: PROJECT_ID, jobId: JOB_ID, projectName: 'مشروعي', resumed: true });
  assert.equal(net.calls.length, 2);
  assert.ok(net.calls.every((call) => call.body.action !== 'design'));
});

test('an account without the designer is told so, with no design call', async () => {
  const { api, net } = setup([json({ ok: true, project, created: false }), json({ ...emptyState, designer_enabled: false })]);
  await assert.rejects(
    startDesignFlow(api, { brief: 'عمارة', projectName: 'عمارة', confirmed: true }),
    (error: unknown) => error instanceof ApiError && error.code === 'DESIGNER_NOT_ENABLED'
  );
  assert.equal(net.calls.length, 2);
});

test('a description over the server limit is refused with the limit in Arabic digits', async () => {
  const { api, net } = setup([json({ ok: true, project, created: false }), json({ ...emptyState, designer_brief_max_chars: 50 })]);
  await assert.rejects(
    startDesignFlow(api, { brief: 'ب'.repeat(51), projectName: 'عمارة', confirmed: true }),
    (error: unknown) => error instanceof ApiError && error.code === 'BRIEF_TOO_LONG' && error.message.includes('٥٠')
  );
  assert.equal(net.calls.length, 2);
});

test('nothing is requested without the confirmation or without a description', async () => {
  const { api, net } = setup([]);
  await assert.rejects(
    startDesignFlow(api, { brief: 'عمارة', projectName: 'عمارة', confirmed: false as unknown as true }),
    (error: unknown) => error instanceof ApiError && error.code === 'CONFIRMATION_REQUIRED'
  );
  await assert.rejects(
    startDesignFlow(api, { brief: '  ', projectName: 'عمارة', confirmed: true }),
    (error: unknown) => error instanceof ApiError && error.code === 'BRIEF_REQUIRED'
  );
  assert.equal(net.calls.length, 0);
});

test('the daily limit stops the flow with the server text and no retry', async () => {
  const message = 'وصلت حد التصاميم اليومي لحسابك. حاول غدًا.';
  const { api, net } = setup([
    json({ ok: true, project, created: false }),
    json(emptyState),
    failure(409, 'DESIGNER_ACCOUNT_DAILY_LIMIT', message),
  ]);
  await assert.rejects(
    startDesignFlow(api, { brief: 'عمارة', projectName: 'عمارة', confirmed: true }),
    (error: unknown) => error instanceof ApiError && error.status === 409 && error.message === message
  );
  assert.equal(net.calls.length, 3);
});
