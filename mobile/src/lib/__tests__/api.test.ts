import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  ACCOUNT_DELETE_CONFIRM,
  API_BASE_URL,
  ApiError,
  BRIEF_MAX_CHARS,
  CLIENT_MESSAGES,
  createApiClient,
  createMemorySessionStore,
  isUuid,
  parseRetryAfter,
  type Session,
} from '../api';
import {
  failure,
  JOB_ID,
  json,
  mockFetch,
  NOW_MS,
  NOW_S,
  PROJECT_ID,
  recordingStore,
  sessionWith,
  tokenPayload,
  type Reply,
} from './helpers';

function setup(initial: Session | null, replies: Reply[] = [], extra: { timeoutMs?: number } = {}) {
  const net = mockFetch(replies);
  const { store, state } = recordingStore(initial);
  const api = createApiClient({
    store,
    fetch: net.fetch,
    now: () => NOW_MS,
    uuid: () => JOB_ID,
    ...extra,
  });
  return { api, net, state };
}

async function rejection(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise;
  } catch (error) {
    assert.ok(error instanceof ApiError, `expected an ApiError, got ${String(error)}`);
    return error;
  }
  throw new assert.AssertionError({ message: 'expected the call to fail' });
}

const WORKSPACE = `/v1/projects/${PROJECT_ID}/workspace`;
const HOUR = 3600;

// ── Signing in ───────────────────────────────────────────────────────────────

test('the client talks to the production engine by default', () => {
  assert.equal(API_BASE_URL, 'https://acs-engine.onrender.com');
});

test('signIn posts JSON without cookies or a bearer, then keeps the session', async () => {
  const { api, net, state } = setup(null, [json(tokenPayload('new'))]);
  const session = await api.signIn('  owner@example.com ', 'correct horse');

  assert.equal(net.calls.length, 1);
  const [call] = net.calls;
  assert.equal(call.url, 'https://acs-engine.onrender.com/v1/auth/signin');
  assert.equal(call.method, 'POST');
  assert.equal(call.headers['Content-Type'], 'application/json');
  assert.equal(call.headers.Authorization, undefined);
  assert.equal(call.credentials, 'omit');
  assert.deepEqual(call.body, { email: 'owner@example.com', password: 'correct horse' });

  assert.deepEqual(session, {
    accessToken: 'access-new',
    refreshToken: 'refresh-new',
    expiresAt: NOW_S + HOUR,
    user: { id: 'user-1', email: 'owner@example.com' },
  });
  assert.deepEqual(api.getSession(), session);
  assert.deepEqual(state.saved, session);
});

test('signIn works out the expiry from expires_in when expires_at is missing', async () => {
  const payload = { ...tokenPayload('new', 1800), expires_at: undefined };
  const { api } = setup(null, [json(payload)]);
  const session = await api.signIn('owner@example.com', 'pw');
  assert.equal(session.expiresAt, NOW_S + 1800);
});

test('signIn passes on the server error: code, Arabic message, status, request id', async () => {
  const { api, net, state } = setup(null, [
    failure(400, 'invalid_credentials', 'البريد الإلكتروني أو كلمة المرور غير صحيحة.', {
      request_id: 'req-7',
      retryable: false,
    }),
  ]);
  const error = await rejection(api.signIn('owner@example.com', 'wrong'));
  assert.equal(error.code, 'invalid_credentials');
  assert.equal(error.message, 'البريد الإلكتروني أو كلمة المرور غير صحيحة.');
  assert.equal(error.status, 400);
  assert.equal(error.requestId, 'req-7');
  assert.equal(error.retryable, false);
  assert.equal(api.getSession(), null);
  assert.equal(state.saved, null);
  assert.equal(net.calls.length, 1);
});

test('signIn refuses an empty email or password before any request', async () => {
  const { api, net } = setup(null);
  assert.equal((await rejection(api.signIn('   ', 'pw'))).code, 'EMAIL_REQUIRED');
  assert.equal((await rejection(api.signIn('owner@example.com', ''))).code, 'PASSWORD_REQUIRED');
  assert.equal(net.calls.length, 0);
});

test('a sign-in answer without tokens is a bad response, not a session', async () => {
  const { api } = setup(null, [json({ ok: true })]);
  const error = await rejection(api.signIn('owner@example.com', 'pw'));
  assert.equal(error.code, 'BAD_RESPONSE');
  assert.equal(api.getSession(), null);
});

test('signUp reports a pending email confirmation and signs nobody in', async () => {
  const { api, net, state } = setup(null, [json({ user: { id: 'user-2', email: 'new@example.com' }, session: null })]);
  const result = await api.signUp('new@example.com', 'long enough', '  سارة ');
  assert.deepEqual(result, { confirmationPending: true });
  assert.equal(net.calls[0].path, '/v1/auth/signup');
  assert.deepEqual(net.calls[0].body, { email: 'new@example.com', password: 'long enough', name: 'سارة' });
  assert.equal(api.getSession(), null);
  assert.equal(state.saves, 0);
});

test('signUp leaves the name out when there is none, and keeps a session if one comes back', async () => {
  const { api, net } = setup(null, [json({ user: { id: 'user-2', email: 'new@example.com' }, session: tokenPayload('fresh') })]);
  const result = await api.signUp('new@example.com', '12345678');
  assert.deepEqual(result, { confirmationPending: false });
  assert.deepEqual(net.calls[0].body, { email: 'new@example.com', password: '12345678' });
  assert.equal(api.getSession()?.accessToken, 'access-fresh');
});

test('signUp checks the password length (8 to 256) before any request', async () => {
  const { api, net } = setup(null);
  assert.equal((await rejection(api.signUp('a@example.com', '1234567'))).code, 'PASSWORD_LENGTH');
  assert.equal((await rejection(api.signUp('a@example.com', 'x'.repeat(257)))).code, 'PASSWORD_LENGTH');
  assert.equal(net.calls.length, 0);
});

test('recover posts the email', async () => {
  const { api, net } = setup(null, [json({ ok: true })]);
  await api.recover(' owner@example.com ');
  assert.equal(net.calls[0].path, '/v1/auth/recover');
  assert.deepEqual(net.calls[0].body, { email: 'owner@example.com' });
});

// ── Restoring and signing out ────────────────────────────────────────────────

test('restore loads the saved session once and tells subscribers', async () => {
  const saved = sessionWith(HOUR);
  const { api, net } = setup(saved);
  const seen: (Session | null)[] = [];
  const unsubscribe = api.subscribe((value) => seen.push(value));
  assert.equal(api.getSession(), null);
  assert.deepEqual(await api.restore(), saved);
  assert.deepEqual(await api.restore(), saved);
  assert.deepEqual(seen, [saved]);
  unsubscribe();
  assert.equal(net.calls.length, 0);
});

test('a store that throws on load means signed out, not a crash', async () => {
  const net = mockFetch();
  const api = createApiClient({
    fetch: net.fetch,
    now: () => NOW_MS,
    store: {
      load: async () => {
        throw new Error('keychain locked');
      },
      save: async () => {},
      clear: async () => {},
    },
  });
  assert.equal(await api.restore(), null);
  assert.equal((await rejection(api.listProjects())).code, 'AUTH_REQUIRED');
  assert.equal(net.calls.length, 0);
});

test('a store that throws on save still leaves the session usable', async () => {
  const net = mockFetch([json(tokenPayload('new')), json({ ok: true, projects: [] })]);
  const api = createApiClient({
    fetch: net.fetch,
    now: () => NOW_MS,
    store: {
      load: async () => null,
      save: async () => {
        throw new Error('no space');
      },
      clear: async () => {},
    },
  });
  await api.signIn('owner@example.com', 'pw');
  assert.deepEqual(await api.listProjects(), []);
  assert.equal(net.calls[1].headers.Authorization, 'Bearer access-new');
});

test('signOut calls the server with the bearer and clears the device', async () => {
  const { api, net, state } = setup(sessionWith(HOUR), [json({ ok: true })]);
  await api.signOut();
  assert.equal(net.calls[0].path, '/v1/auth/signout');
  assert.equal(net.calls[0].headers.Authorization, 'Bearer access-old');
  assert.equal(api.getSession(), null);
  assert.equal(state.saved, null);
  assert.equal(state.clears, 1);
});

test('signOut clears the device even when the server cannot be reached', async () => {
  const { api, state } = setup(sessionWith(HOUR), [new TypeError('Network request failed')]);
  await api.signOut();
  assert.equal(api.getSession(), null);
  assert.equal(state.saved, null);
});

test('signOut when already signed out makes no request', async () => {
  const { api, net } = setup(null);
  await api.signOut();
  assert.equal(net.calls.length, 0);
});

// ── Signed-in calls and token refresh ────────────────────────────────────────

test('a signed-in call sends Authorization: Bearer and no cookies', async () => {
  const projects = [{ id: PROJECT_ID, name: 'عمارة الرياض', created_at: '2026-12-01T10:00:00Z' }];
  const { api, net } = setup(sessionWith(HOUR), [json({ ok: true, projects })]);
  assert.deepEqual(await api.listProjects(), projects);
  assert.equal(net.calls.length, 1);
  assert.equal(net.calls[0].path, '/v1/auth/projects');
  assert.deepEqual(net.calls[0].body, { action: 'list' });
  assert.equal(net.calls[0].headers.Authorization, 'Bearer access-old');
  assert.equal(net.calls[0].credentials, 'omit');
});

test('a signed-in call without a session fails with AUTH_REQUIRED and no request', async () => {
  const { api, net } = setup(null);
  const error = await rejection(api.listProjects());
  assert.equal(error.code, 'AUTH_REQUIRED');
  assert.equal(error.message, CLIENT_MESSAGES.AUTH_REQUIRED);
  assert.equal(net.calls.length, 0);
});

test('a token about to end is refreshed first, and the new pair is saved', async () => {
  const { api, net, state } = setup(sessionWith(30), [json(tokenPayload('new')), json({ ok: true, projects: [] })]);
  await api.listProjects();
  assert.deepEqual(
    net.calls.map((call) => call.path),
    ['/v1/auth/refresh', '/v1/auth/projects']
  );
  assert.deepEqual(net.calls[0].body, { refresh_token: 'refresh-old' });
  assert.equal(net.calls[0].headers.Authorization, undefined);
  assert.equal(net.calls[1].headers.Authorization, 'Bearer access-new');
  assert.equal(state.saved?.refreshToken, 'refresh-new');
  assert.equal(state.saved?.expiresAt, NOW_S + HOUR);
});

test('a refresh answer without a user keeps the user already known', async () => {
  const payload = { ...tokenPayload('new'), user: undefined };
  const { api } = setup(sessionWith(30), [json(payload), json({ ok: true, projects: [] })]);
  await api.listProjects();
  assert.deepEqual(api.getSession()?.user, { id: 'user-1', email: 'owner@example.com' });
});

test('a 401 refreshes the token and retries the call exactly once', async () => {
  const { api, net } = setup(sessionWith(HOUR), [
    failure(401, 'AUTH_REQUIRED', 'انتهت جلسة الدخول. سجّل الدخول مجددًا.'),
    json(tokenPayload('new')),
    json({ ok: true, projects: [] }),
  ]);
  assert.deepEqual(await api.listProjects(), []);
  assert.deepEqual(
    net.calls.map((call) => call.path),
    ['/v1/auth/projects', '/v1/auth/refresh', '/v1/auth/projects']
  );
  assert.equal(net.calls[2].headers.Authorization, 'Bearer access-new');
});

test('a second 401 after the refresh is reported, with no third try', async () => {
  const { api, net } = setup(sessionWith(HOUR), [
    failure(401, 'AUTH_REQUIRED', 'انتهت جلسة الدخول. سجّل الدخول مجددًا.'),
    json(tokenPayload('new')),
    failure(401, 'AUTH_REQUIRED', 'انتهت جلسة الدخول. سجّل الدخول مجددًا.'),
  ]);
  const error = await rejection(api.listProjects());
  assert.equal(error.status, 401);
  assert.equal(net.calls.length, 3);
  assert.equal(net.pending, 0);
});

test('a refused refresh token ends the session and clears the device', async () => {
  const { api, net, state } = setup(sessionWith(30), [failure(400, 'refresh_token_not_found', 'تعذّر إكمال تسجيل الدخول.')]);
  const seen: (Session | null)[] = [];
  api.subscribe((value) => seen.push(value));
  const error = await rejection(api.listProjects());
  assert.equal(error.code, 'AUTH_REQUIRED');
  assert.equal(error.message, CLIENT_MESSAGES.AUTH_REQUIRED);
  assert.equal(api.getSession(), null);
  assert.equal(state.saved, null);
  assert.equal(seen.at(-1), null);
  assert.equal(net.calls.length, 1);
});

test('a refresh that fails for another reason keeps the session', async () => {
  for (const reply of [
    new TypeError('Network request failed'),
    failure(503, 'AUTH_UPSTREAM_UNAVAILABLE', 'تعذّر الاتصال بخدمة الدخول. حاول مجددًا بعد قليل.'),
    failure(429, 'RATE_LIMITED', 'محاولات كثيرة خلال وقت قصير.', {}, { 'Retry-After': '20' }),
  ]) {
    const { api, state } = setup(sessionWith(30), [reply]);
    const error = await rejection(api.listProjects());
    assert.notEqual(error.code, 'AUTH_REQUIRED');
    assert.equal(api.getSession()?.refreshToken, 'refresh-old');
    assert.equal(state.saved?.refreshToken, 'refresh-old');
  }
});

test('calls made at the same time share one refresh', async () => {
  const { api, net } = setup(sessionWith(30), [
    json(tokenPayload('new')),
    json({ ok: true, projects: [] }),
    json({ ok: true, projects: [] }),
  ]);
  await Promise.all([api.listProjects(), api.listProjects()]);
  assert.equal(net.calls.filter((call) => call.path === '/v1/auth/refresh').length, 1);
  assert.equal(net.calls.length, 3);
  assert.ok(net.calls.slice(1).every((call) => call.headers.Authorization === 'Bearer access-new'));
});

// ── Projects and account ─────────────────────────────────────────────────────

test('createProject sends the trimmed name and returns the one project', async () => {
  const row = { id: PROJECT_ID, name: 'فيلا جدة', created_at: '2026-12-05T09:00:00Z' };
  const { api, net } = setup(sessionWith(HOUR), [json({ ok: true, projects: [row] })]);
  assert.deepEqual(await api.createProject('  فيلا جدة  '), row);
  assert.deepEqual(net.calls[0].body, { action: 'create', name: 'فيلا جدة' });
});

test('createProject refuses an empty name and an answer that is not one project', async () => {
  const { api, net } = setup(sessionWith(HOUR), [json({ ok: true, projects: [] })]);
  assert.equal((await rejection(api.createProject('   '))).code, 'PROJECT_NAME_REQUIRED');
  assert.equal(net.calls.length, 0);
  assert.equal((await rejection(api.createProject('اسم'))).code, 'BAD_RESPONSE');
});

test('listProjects rejects an answer that is not a list of projects', async () => {
  const { api } = setup(sessionWith(HOUR), [json({ ok: true, projects: 'none' }), json({ ok: true, projects: [{ name: 'بلا رقم' }] })]);
  assert.equal((await rejection(api.listProjects())).code, 'BAD_RESPONSE');
  assert.equal((await rejection(api.listProjects())).code, 'BAD_RESPONSE');
});

test('bootstrapProject sends only what it was given', async () => {
  const project = { id: PROJECT_ID, name: 'مشروعي', created_at: null };
  const { api, net } = setup(sessionWith(HOUR), [
    json({ ok: true, project, created: true }),
    json({ ok: true, project, created: false }),
  ]);
  assert.deepEqual(await api.bootstrapProject({ name: ' مشروعي ' }), { project, created: true });
  assert.equal(net.calls[0].path, '/v1/auth/bootstrap-project');
  assert.deepEqual(net.calls[0].body, { name: 'مشروعي' });
  assert.deepEqual(await api.bootstrapProject({ projectId: PROJECT_ID }), { project, created: false });
  assert.deepEqual(net.calls[1].body, { project_id: PROJECT_ID });
});

test('deleteAccount sends the exact confirmation, then signs out on the device', async () => {
  const { api, net, state } = setup(sessionWith(HOUR), [json({ ok: true, account_deleted: true, projects_deleted: 2 })]);
  await api.deleteAccount();
  assert.equal(ACCOUNT_DELETE_CONFIRM, 'delete-my-account');
  assert.equal(net.calls[0].path, '/v1/auth/projects');
  assert.deepEqual(net.calls[0].body, { action: 'delete_account', confirm: 'delete-my-account' });
  assert.equal(net.calls[0].headers.Authorization, 'Bearer access-old');
  assert.equal(api.getSession(), null);
  assert.equal(state.saved, null);
});

test('a refused account deletion keeps the session and shows the server text', async () => {
  const message = 'بقي مشروع لم يُحذف، فلم يُحذف الحساب. حاول مرة أخرى.';
  const { api, state } = setup(sessionWith(HOUR), [failure(409, 'ACS_ACCOUNT_HAS_PROJECTS', message)]);
  const error = await rejection(api.deleteAccount());
  assert.equal(error.code, 'ACS_ACCOUNT_HAS_PROJECTS');
  assert.equal(error.message, message);
  assert.notEqual(api.getSession(), null);
  assert.notEqual(state.saved, null);
});

// ── Workspace: state, design, job ────────────────────────────────────────────

test('workspaceState reads the fields the app uses', async () => {
  const { api, net } = setup(sessionWith(HOUR), [
    json({
      ok: true,
      head: 'rev-9',
      history: [],
      running_job: { id: JOB_ID, design: true, kind: 'design', created_at: '2026-12-05T11:00:00Z', brief: 'x' },
      last_failed_job: null,
      designer_enabled: true,
      designer_unlimited: false,
      designer_daily_limit: 1,
      designer_brief_max_chars: 20000,
    }),
  ]);
  const state = await api.workspaceState(PROJECT_ID);
  assert.equal(net.calls[0].path, WORKSPACE);
  assert.deepEqual(net.calls[0].body, { action: 'state' });
  assert.deepEqual(state, {
    head: 'rev-9',
    running_job: { id: JOB_ID, kind: 'design', design: true, created_at: '2026-12-05T11:00:00Z' },
    last_failed_job: null,
    designer_enabled: true,
    designer_daily_limit: 1,
    designer_brief_max_chars: 20000,
  });
});

test('workspaceState of an empty project has safe defaults', async () => {
  const { api } = setup(sessionWith(HOUR), [json({ ok: true, head: null, baseline: null, history: [] })]);
  assert.deepEqual(await api.workspaceState(PROJECT_ID), {
    head: null,
    running_job: null,
    last_failed_job: null,
    designer_enabled: false,
    designer_daily_limit: null,
    designer_brief_max_chars: BRIEF_MAX_CHARS,
  });
});

test('startDesign sends job_id, brief, expected_head and confirmed:true and reads the 202 job view', async () => {
  const { api, net } = setup(sessionWith(40 * 60), [
    json({ ok: true, job: { id: JOB_ID, state: 'RUNNING', kind: 'design', phase: 'UNDERSTANDING', progress: null, error_code: null, error_message: null } }, 202),
  ]);
  const job = await api.startDesign(PROJECT_ID, { jobId: JOB_ID, brief: '  عمارة ستة أدوار  ', expectedHead: null, confirmed: true });
  assert.equal(net.calls.length, 1, 'forty minutes left: no refresh');
  assert.equal(net.calls[0].path, WORKSPACE);
  assert.deepEqual(net.calls[0].body, {
    action: 'design',
    job_id: JOB_ID,
    brief: 'عمارة ستة أدوار',
    expected_head: null,
    confirmed: true,
  });
  assert.deepEqual(job, {
    id: JOB_ID,
    state: 'RUNNING',
    kind: 'design',
    phase: 'UNDERSTANDING',
    progress: null,
    error_code: null,
    error_message: null,
    revision_id: null,
    created_at: null,
  });
});

test('startDesign refreshes first when less than 35 minutes remain', async () => {
  const { api, net } = setup(sessionWith(34 * 60), [
    json(tokenPayload('new')),
    json({ ok: true, job: { id: JOB_ID, state: 'RUNNING', phase: 'UNDERSTANDING' } }, 202),
  ]);
  await api.startDesign(PROJECT_ID, { jobId: JOB_ID, brief: 'وصف', expectedHead: 'rev-1', confirmed: true });
  assert.deepEqual(
    net.calls.map((call) => call.path),
    ['/v1/auth/refresh', WORKSPACE]
  );
  assert.equal(net.calls[1].headers.Authorization, 'Bearer access-new');
  assert.equal(net.calls[1].body.expected_head, 'rev-1');
});

test('startDesign answers SESSION_REFRESH_REQUIRED by refreshing and retrying once with the same job id', async () => {
  const { api, net } = setup(sessionWith(50 * 60), [
    failure(401, 'SESSION_REFRESH_REQUIRED', 'جدّد جلسة الدخول ثم أعد المحاولة.'),
    json(tokenPayload('new')),
    json({ ok: true, job: { id: JOB_ID, state: 'RUNNING', phase: 'UNDERSTANDING' } }, 202),
  ]);
  const job = await api.startDesign(PROJECT_ID, { jobId: JOB_ID, brief: 'وصف', expectedHead: null, confirmed: true });
  assert.equal(job.id, JOB_ID);
  assert.deepEqual(
    net.calls.map((call) => call.path),
    [WORKSPACE, '/v1/auth/refresh', WORKSPACE]
  );
  assert.equal(net.calls[0].body.job_id, JOB_ID);
  assert.equal(net.calls[2].body.job_id, JOB_ID);
  assert.equal(net.calls[2].headers.Authorization, 'Bearer access-new');
});

test('startDesign gives up after one retry', async () => {
  const { api, net } = setup(sessionWith(50 * 60), [
    failure(401, 'SESSION_REFRESH_REQUIRED', 'جدّد جلسة الدخول ثم أعد المحاولة.'),
    json(tokenPayload('new')),
    failure(401, 'SESSION_REFRESH_REQUIRED', 'جدّد جلسة الدخول ثم أعد المحاولة.'),
  ]);
  const error = await rejection(
    api.startDesign(PROJECT_ID, { jobId: JOB_ID, brief: 'وصف', expectedHead: null, confirmed: true })
  );
  assert.equal(error.code, 'SESSION_REFRESH_REQUIRED');
  assert.equal(net.calls.length, 3);
});

test('startDesign checks its input before any request', async () => {
  const { api, net } = setup(sessionWith(HOUR));
  const ok = { jobId: JOB_ID, brief: 'وصف', expectedHead: null, confirmed: true as const };
  assert.equal((await rejection(api.startDesign('not-a-uuid', ok))).code, 'INVALID_ID');
  assert.equal((await rejection(api.startDesign('../../v1/auth/signout', ok))).code, 'INVALID_ID');
  assert.equal((await rejection(api.startDesign(PROJECT_ID, { ...ok, jobId: 'JOB' }))).code, 'INVALID_ID');
  assert.equal((await rejection(api.startDesign(PROJECT_ID, { ...ok, brief: '   ' }))).code, 'BRIEF_REQUIRED');
  assert.equal(
    (await rejection(api.startDesign(PROJECT_ID, { ...ok, brief: 'ب'.repeat(BRIEF_MAX_CHARS + 1) }))).code,
    'BRIEF_TOO_LONG'
  );
  assert.equal(
    (await rejection(api.startDesign(PROJECT_ID, { ...ok, confirmed: false as unknown as true }))).code,
    'CONFIRMATION_REQUIRED'
  );
  assert.equal(net.calls.length, 0);
});

test('the daily limit arrives as 409 DESIGNER_ACCOUNT_DAILY_LIMIT with the server text', async () => {
  const message = 'وصلت حد التصاميم اليومي لحسابك. حاول غدًا.';
  const { api, net } = setup(sessionWith(HOUR), [
    failure(409, 'DESIGNER_ACCOUNT_DAILY_LIMIT', message, { request_id: 'req-9', retryable: false }),
  ]);
  const error = await rejection(
    api.startDesign(PROJECT_ID, { jobId: JOB_ID, brief: 'وصف', expectedHead: null, confirmed: true })
  );
  assert.equal(error.status, 409);
  assert.equal(error.code, 'DESIGNER_ACCOUNT_DAILY_LIMIT');
  assert.equal(error.message, message);
  assert.equal(error.requestId, 'req-9');
  assert.equal(error.retryable, false);
  assert.equal(net.calls.length, 1, 'a refused design is not retried');
});

test('getJob posts the job id and unwraps the job view', async () => {
  const { api, net } = setup(sessionWith(HOUR), [
    json({
      ok: true,
      job: {
        id: JOB_ID,
        state: 'FAILED',
        kind: 'design',
        phase: 'REVIEW',
        progress: { done: 3 },
        error_code: 'DESIGNER_TIMEOUT',
        error_message: 'انتهت مهلة التصميم.',
        revision_id: null,
        created_at: '2026-12-05T11:00:00Z',
        can_resume: false,
      },
    }),
  ]);
  const job = await api.getJob(PROJECT_ID, JOB_ID);
  assert.deepEqual(net.calls[0].body, { action: 'job', job_id: JOB_ID });
  assert.equal(net.calls[0].path, WORKSPACE);
  assert.deepEqual(job, {
    id: JOB_ID,
    state: 'FAILED',
    kind: 'design',
    phase: 'REVIEW',
    progress: { done: 3 },
    error_code: 'DESIGNER_TIMEOUT',
    error_message: 'انتهت مهلة التصميم.',
    revision_id: null,
    created_at: '2026-12-05T11:00:00Z',
  });
});

test('getJob also reads a job view that is not wrapped', async () => {
  const { api } = setup(sessionWith(HOUR), [json({ id: JOB_ID, state: 'SUCCEEDED', phase: 'SAVING' })]);
  const job = await api.getJob(PROJECT_ID, JOB_ID);
  assert.equal(job.state, 'SUCCEEDED');
  assert.equal(job.phase, 'SAVING');
});

test('getJob rejects ids that are not UUIDs and answers without a job', async () => {
  const { api, net } = setup(sessionWith(HOUR), [json({ ok: true })]);
  assert.equal((await rejection(api.getJob(PROJECT_ID, 'x'))).code, 'INVALID_ID');
  assert.equal((await rejection(api.getJob('x', JOB_ID))).code, 'INVALID_ID');
  assert.equal(net.calls.length, 0);
  assert.equal((await rejection(api.getJob(PROJECT_ID, JOB_ID))).code, 'BAD_RESPONSE');
});

test('newJobId gives a lower-case UUID from the injected source', () => {
  const api = createApiClient({ store: createMemorySessionStore(), uuid: () => JOB_ID.toUpperCase() });
  assert.equal(api.newJobId(), JOB_ID);
  assert.ok(isUuid(api.newJobId()));
  const builtIn = createApiClient({ store: createMemorySessionStore() });
  assert.ok(isUuid(builtIn.newJobId()));
});

// ── Failures ─────────────────────────────────────────────────────────────────

test('a rate limit carries Retry-After in seconds', async () => {
  const { api } = setup(sessionWith(HOUR), [
    failure(429, 'RATE_LIMITED', 'طلبات كثيرة. انتظر قليلًا.', { retryable: true }, { 'Retry-After': '12' }),
  ]);
  const error = await rejection(api.getJob(PROJECT_ID, JOB_ID));
  assert.equal(error.status, 429);
  assert.equal(error.retryAfterSeconds, 12);
  assert.equal(error.retryable, true);
});

test('parseRetryAfter reads seconds and HTTP dates', () => {
  assert.equal(parseRetryAfter('30', NOW_MS), 30);
  assert.equal(parseRetryAfter(' 5 ', NOW_MS), 5);
  assert.equal(parseRetryAfter(new Date(NOW_MS + 90_000).toUTCString(), NOW_MS), 90);
  assert.equal(parseRetryAfter(new Date(NOW_MS - 90_000).toUTCString(), NOW_MS), 0);
  assert.equal(parseRetryAfter('soon', NOW_MS), null);
  assert.equal(parseRetryAfter(null, NOW_MS), null);
});

test('no connection is NETWORK, with a text that says what to do', async () => {
  const { api } = setup(sessionWith(HOUR), [new TypeError('Network request failed')]);
  const error = await rejection(api.getJob(PROJECT_ID, JOB_ID));
  assert.equal(error.code, 'NETWORK');
  assert.equal(error.status, 0);
  assert.equal(error.retryable, true);
  assert.equal(error.message, CLIENT_MESSAGES.NETWORK);
});

test('a slow server is TIMEOUT: the request is aborted', async () => {
  const hang: Reply = (call) =>
    new Promise<Response>((_, reject) => {
      call.signal?.addEventListener('abort', () => reject(new Error('aborted')));
    });
  const { api } = setup(sessionWith(HOUR), [hang], { timeoutMs: 20 });
  const error = await rejection(api.getJob(PROJECT_ID, JOB_ID));
  assert.equal(error.code, 'TIMEOUT');
  assert.equal(error.retryable, true);
});

test('an error page that is not JSON becomes HTTP_<status> with a plain text', async () => {
  const { api } = setup(sessionWith(HOUR), [new Response('<html>Bad Gateway</html>', { status: 502 })]);
  const error = await rejection(api.getJob(PROJECT_ID, JOB_ID));
  assert.equal(error.code, 'HTTP_502');
  assert.equal(error.status, 502);
  assert.equal(error.retryable, true);
  assert.equal(error.message, CLIENT_MESSAGES.SERVER);
});

test('a 200 that is not JSON is BAD_RESPONSE', async () => {
  const { api } = setup(sessionWith(HOUR), [new Response('ok', { status: 200 })]);
  assert.equal((await rejection(api.getJob(PROJECT_ID, JOB_ID))).code, 'BAD_RESPONSE');
});

test('ok:false with a 200 status is still an error', async () => {
  const { api } = setup(sessionWith(HOUR), [failure(200, 'STALE_REVISION', 'افتح آخر نسخة قبل التصميم.')]);
  const error = await rejection(api.getJob(PROJECT_ID, JOB_ID));
  assert.equal(error.code, 'STALE_REVISION');
  assert.equal(error.message, 'افتح آخر نسخة قبل التصميم.');
});

test('an error without a message gets a text for its status', async () => {
  const { api } = setup(sessionWith(HOUR), [json({ ok: false, error: { code: 'X' } }, 403)]);
  const error = await rejection(api.getJob(PROJECT_ID, JOB_ID));
  assert.equal(error.code, 'X');
  assert.equal(error.message, CLIENT_MESSAGES.REQUEST_FAILED);
});

test('signing in before the saved session was read is not undone by reading it', async () => {
  // The store is empty; the first signed-in call must use the fresh session.
  const { api, net } = setup(null, [json(tokenPayload('new')), json({ ok: true, projects: [] })]);
  await api.signIn('owner@example.com', 'pw');
  assert.deepEqual(await api.listProjects(), []);
  assert.equal(net.calls[1].headers.Authorization, 'Bearer access-new');
  assert.equal((await api.restore())?.accessToken, 'access-new');
});

test('a sign-in that finishes while the store is still loading wins over the stored session', async () => {
  let release: (value: Session | null) => void = () => {};
  const net = mockFetch([json(tokenPayload('new'))]);
  const api = createApiClient({
    fetch: net.fetch,
    now: () => NOW_MS,
    store: {
      load: () =>
        new Promise<Session | null>((resolve) => {
          release = resolve;
        }),
      save: async () => {},
      clear: async () => {},
    },
  });
  const restoring = api.restore();
  await api.signIn('owner@example.com', 'pw');
  release(sessionWith(3600, 'stale'));
  assert.equal((await restoring)?.accessToken, 'access-new');
  assert.equal(api.getSession()?.accessToken, 'access-new');
});
