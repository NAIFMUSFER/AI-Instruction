/**
 * Typed client for the ACS backend.
 *
 * Every call is a JSON POST to the engine; the app never talks to Supabase
 * directly and never sends cookies. The signed-in session lives in a
 * `SessionStore` handed in by the caller: `session-store.ts` keeps it in the
 * device keychain (expo-secure-store) and `session-store.web.ts` keeps it in
 * memory. This file imports nothing from React Native, so it runs under plain
 * Node in the unit tests with a mocked `fetch`.
 */

export const API_BASE_URL = 'https://acs-engine.onrender.com';

/** The literal the server requires to delete an account. */
export const ACCOUNT_DELETE_CONFIRM = 'delete-my-account';

/** Longest description the server accepts for a design. */
export const BRIEF_MAX_CHARS = 20000;

/** Password length the server accepts when creating an account. */
export const PASSWORD_MIN_CHARS = 8;
export const PASSWORD_MAX_CHARS = 256;

/** Ordinary calls refresh the token first when it has less than this left. */
export const REFRESH_MARGIN_SECONDS = 60;

/**
 * Starting a design needs a token with more than about 32 minutes left
 * (otherwise 401 SESSION_REFRESH_REQUIRED), so the client refreshes first
 * when less than 35 minutes remain.
 */
export const DESIGN_MIN_TOKEN_SECONDS = 35 * 60;

const DEFAULT_TIMEOUT_MS = 30000;

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

// ── Types ────────────────────────────────────────────────────────────────────

export type SessionUser = { id: string; email: string | null };

export type Session = {
  accessToken: string;
  refreshToken: string;
  /** When the access token ends, in seconds since the epoch. */
  expiresAt: number;
  user: SessionUser;
};

/** Where the session is kept between launches. */
export interface SessionStore {
  load(): Promise<Session | null>;
  save(session: Session): Promise<void>;
  clear(): Promise<void>;
}

export type Project = { id: string; name: string; created_at: string | null };

export type JobState = 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'INTERRUPTED' | 'CANCELLED';

export type JobPhase = 'UNDERSTANDING' | 'LAYOUT' | 'ROOM_DETAILS' | 'REVIEW' | 'SAVING';

export type JobView = {
  id: string;
  /** One of `JobState`; kept as a string so a state added later still parses. */
  state: JobState | (string & {});
  kind: string | null;
  /** One of `JobPhase` while the job runs; the server may add phases later. */
  phase: JobPhase | (string & {}) | null;
  /** Reported by the server as it is; the app shows phases, not this. */
  progress: unknown;
  error_code: string | null;
  /** Arabic, safe to show. */
  error_message: string | null;
  revision_id: string | null;
  created_at: string | null;
};

export type RunningJob = {
  id: string;
  kind: string | null;
  design: boolean;
  created_at: string | null;
};

export type WorkspaceState = {
  /** Revision the project is at; a design must be started from this value. */
  head: string | null;
  running_job: RunningJob | null;
  last_failed_job: { id: string } | null;
  designer_enabled: boolean;
  /** Designs a day this account is told about, or null when none is stated. */
  designer_daily_limit: number | null;
  designer_brief_max_chars: number;
};

export type SignUpResult = {
  /** True while the account waits for the email confirmation link. */
  confirmationPending: boolean;
};

export type StartDesignInput = {
  /** The description of the building. */
  brief: string;
  /** `head` from `workspaceState` of the same project. */
  expectedHead: string | null;
  /** A UUID made on the device; sending it again returns the same job. */
  jobId: string;
  /**
   * The person agreed, on screen, that this design counts against the daily
   * limit. The type only allows `true` so the call cannot be made without it.
   */
  confirmed: true;
};

export type ApiClientOptions = {
  store: SessionStore;
  baseUrl?: string;
  /** Defaults to the global `fetch`. */
  fetch?: typeof fetch;
  /** Milliseconds since the epoch. Defaults to `Date.now`. */
  now?: () => number;
  /** Makes a UUID v4. Defaults to `crypto.randomUUID`. */
  uuid?: () => string;
  timeoutMs?: number;
};

export type SessionListener = (session: Session | null) => void;

export interface ApiClient {
  /** Loads the saved session once; later calls return the same result. */
  restore(): Promise<Session | null>;
  getSession(): Session | null;
  subscribe(listener: SessionListener): () => void;

  signIn(email: string, password: string): Promise<Session>;
  signUp(email: string, password: string, name?: string): Promise<SignUpResult>;
  recover(email: string): Promise<void>;
  /** Signs out on this device. The local session is cleared even if the call fails. */
  signOut(): Promise<void>;
  refresh(): Promise<Session>;

  listProjects(): Promise<Project[]>;
  createProject(name: string): Promise<Project>;
  /** Opens the project used last, or creates the first one with `name`. */
  bootstrapProject(input?: { projectId?: string; name?: string }): Promise<{ project: Project; created: boolean }>;
  /** Deletes the account and its projects, then clears the local session. */
  deleteAccount(): Promise<void>;

  workspaceState(projectId: string): Promise<WorkspaceState>;
  /** Starts a paid design. Only call it after an explicit confirmation on screen. */
  startDesign(projectId: string, input: StartDesignInput): Promise<JobView>;
  getJob(projectId: string, jobId: string): Promise<JobView>;

  newJobId(): string;
}

// ── Errors ───────────────────────────────────────────────────────────────────

export type ApiErrorInit = {
  code: string;
  message: string;
  status?: number;
  requestId?: string | null;
  retryable?: boolean;
  retryAfterSeconds?: number | null;
};

/**
 * Any failure of a call. `message` is Arabic and can be shown as it is: the
 * server's own text when it sent one, otherwise one of the texts below.
 */
export class ApiError extends Error {
  readonly code: string;
  /** HTTP status, or 0 when no response arrived. */
  readonly status: number;
  readonly requestId: string | null;
  readonly retryable: boolean;
  /** From `Retry-After` on a 429 or 503. */
  readonly retryAfterSeconds: number | null;

  constructor(init: ApiErrorInit) {
    super(init.message);
    this.name = 'ApiError';
    this.code = init.code;
    this.status = init.status ?? 0;
    this.requestId = init.requestId ?? null;
    this.retryable = init.retryable ?? false;
    this.retryAfterSeconds = init.retryAfterSeconds ?? null;
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

/** Texts for failures the server did not word itself. */
export const CLIENT_MESSAGES = {
  NETWORK: 'ما قدرنا نوصل للخادم. تأكد من اتصال الإنترنت وحاول مرة ثانية.',
  TIMEOUT: 'الخادم تأخر في الرد. حاول مرة ثانية بعد شوي.',
  BAD_RESPONSE: 'وصلنا رد غير مفهوم من الخادم. حاول مرة ثانية.',
  AUTH_REQUIRED: 'انتهت جلسة الدخول. سجّل دخولك من جديد.',
  RATE_LIMITED: 'طلبات كثيرة في وقت قصير. انتظر شوي ثم حاول مرة ثانية.',
  SERVER: 'الخادم ما رد الحين. حاول مرة ثانية بعد شوي.',
  REQUEST_FAILED: 'ما تم الطلب. حاول مرة ثانية.',
  INVALID_ID: 'رقم المشروع أو المهمة غير صحيح. افتح المشروع من قائمة مشاريعك.',
  BRIEF_REQUIRED: 'اكتب وصف المبنى أولاً.',
  BRIEF_TOO_LONG: 'وصف المبنى أطول من الحد المسموح. اختصره ثم حاول.',
  EMAIL_REQUIRED: 'اكتب بريدك الإلكتروني.',
  PASSWORD_REQUIRED: 'اكتب كلمة المرور.',
  PASSWORD_LENGTH: 'كلمة المرور لازم تكون ٨ أحرف أو أكثر.',
  PROJECT_NAME_REQUIRED: 'اكتب اسم المشروع.',
  CONFIRMATION_REQUIRED: 'أكّد بدء التصميم أولاً.',
} as const;

export type ClientErrorCode = keyof typeof CLIENT_MESSAGES;

function clientError(code: ClientErrorCode, extra: Partial<ApiErrorInit> = {}): ApiError {
  return new ApiError({ code, message: CLIENT_MESSAGES[code], ...extra });
}

// ── Helpers ──────────────────────────────────────────────────────────────────

type Json = Record<string, unknown>;

function isRecord(value: unknown): value is Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function text(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}

export function isUuid(value: unknown): value is string {
  return typeof value === 'string' && UUID_PATTERN.test(value);
}

function requireUuid(value: unknown): string {
  if (!isUuid(value)) throw clientError('INVALID_ID');
  return value;
}

/** Seconds to wait from a `Retry-After` header (a number of seconds or a date). */
export function parseRetryAfter(header: string | null, nowMs: number): number | null {
  if (!header) return null;
  const trimmed = header.trim();
  if (/^\d+$/.test(trimmed)) return Number(trimmed);
  const date = Date.parse(trimmed);
  if (Number.isNaN(date)) return null;
  return Math.max(0, Math.ceil((date - nowMs) / 1000));
}

function fallbackMessage(status: number): string {
  if (status === 401) return CLIENT_MESSAGES.AUTH_REQUIRED;
  if (status === 429) return CLIENT_MESSAGES.RATE_LIMITED;
  if (status >= 500) return CLIENT_MESSAGES.SERVER;
  return CLIENT_MESSAGES.REQUEST_FAILED;
}

function errorFromResponse(status: number, payload: unknown, retryAfter: string | null, nowMs: number): ApiError {
  const envelope = isRecord(payload) && isRecord(payload.error) ? payload.error : null;
  const code = text(envelope?.code) || (status === 429 ? 'RATE_LIMITED' : `HTTP_${status}`);
  const message = text(envelope?.message)?.trim() || fallbackMessage(status);
  const retryable =
    typeof envelope?.retryable === 'boolean' ? envelope.retryable : status === 429 || status >= 500;
  return new ApiError({
    code,
    message,
    status,
    requestId: text(envelope?.request_id),
    retryable,
    retryAfterSeconds: status === 429 || status === 503 ? parseRetryAfter(retryAfter, nowMs) : null,
  });
}

function parseSession(payload: Json, nowMs: number, knownUser: SessionUser | null): Session {
  const accessToken = text(payload.access_token);
  const refreshToken = text(payload.refresh_token);
  if (!accessToken || !refreshToken) throw clientError('BAD_RESPONSE');
  const expiresAtRaw = payload.expires_at;
  const expiresInRaw = payload.expires_in;
  let expiresAt: number;
  if (typeof expiresAtRaw === 'number' && Number.isFinite(expiresAtRaw) && expiresAtRaw > 0) {
    expiresAt = expiresAtRaw;
  } else if (typeof expiresInRaw === 'number' && Number.isFinite(expiresInRaw) && expiresInRaw > 0) {
    expiresAt = Math.floor(nowMs / 1000) + expiresInRaw;
  } else {
    throw clientError('BAD_RESPONSE');
  }
  const rawUser = isRecord(payload.user) ? payload.user : null;
  const id = text(rawUser?.id) ?? knownUser?.id ?? null;
  if (!id) throw clientError('BAD_RESPONSE');
  const email = text(rawUser?.email) ?? knownUser?.email ?? null;
  return { accessToken, refreshToken, expiresAt, user: { id, email } };
}

function parseProject(value: unknown): Project {
  if (!isRecord(value)) throw clientError('BAD_RESPONSE');
  const id = text(value.id);
  if (!id) throw clientError('BAD_RESPONSE');
  return { id, name: text(value.name) ?? '', created_at: text(value.created_at) };
}

function parseJob(payload: Json): JobView {
  const raw = isRecord(payload.job) ? payload.job : payload;
  const id = text(raw.id);
  const state = text(raw.state);
  if (!id || !state) throw clientError('BAD_RESPONSE');
  return {
    id,
    state,
    kind: text(raw.kind),
    phase: text(raw.phase),
    progress: raw.progress ?? null,
    error_code: text(raw.error_code),
    error_message: text(raw.error_message),
    revision_id: text(raw.revision_id),
    created_at: text(raw.created_at),
  };
}

function parseWorkspaceState(payload: Json): WorkspaceState {
  const running = isRecord(payload.running_job) ? payload.running_job : null;
  const runningId = text(running?.id);
  const failed = isRecord(payload.last_failed_job) ? payload.last_failed_job : null;
  const failedId = text(failed?.id);
  const limit = payload.designer_daily_limit;
  const maxChars = payload.designer_brief_max_chars;
  return {
    head: text(payload.head),
    running_job:
      running && runningId
        ? {
            id: runningId,
            kind: text(running.kind),
            design: running.design === true,
            created_at: text(running.created_at),
          }
        : null,
    last_failed_job: failedId ? { id: failedId } : null,
    designer_enabled: payload.designer_enabled === true,
    designer_daily_limit: typeof limit === 'number' && Number.isFinite(limit) ? limit : null,
    designer_brief_max_chars:
      typeof maxChars === 'number' && Number.isFinite(maxChars) && maxChars > 0
        ? Math.min(maxChars, BRIEF_MAX_CHARS)
        : BRIEF_MAX_CHARS,
  };
}

function defaultUuid(): string {
  const source = (globalThis as { crypto?: { randomUUID?: () => string } }).crypto;
  if (source && typeof source.randomUUID === 'function') return source.randomUUID();
  throw new Error('createApiClient: pass a `uuid` function; this runtime has no crypto.randomUUID.');
}

/** A session store that forgets everything when the app closes. */
export function createMemorySessionStore(initial: Session | null = null): SessionStore {
  let saved = initial;
  return {
    async load() {
      return saved;
    },
    async save(session) {
      saved = session;
    },
    async clear() {
      saved = null;
    },
  };
}

// ── Client ───────────────────────────────────────────────────────────────────

export function createApiClient(options: ApiClientOptions): ApiClient {
  const baseUrl = (options.baseUrl ?? API_BASE_URL).replace(/\/+$/, '');
  const now = options.now ?? (() => Date.now());
  const makeUuid = options.uuid ?? defaultUuid;
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const { store } = options;

  let session: Session | null = null;
  /** True once the session is known: read from the store, or set by a call. */
  let known = false;
  let restoring: Promise<Session | null> | null = null;
  let refreshing: Promise<Session> | null = null;
  const listeners = new Set<SessionListener>();

  function notify() {
    for (const listener of listeners) listener(session);
  }

  async function setSession(next: Session | null): Promise<void> {
    known = true;
    session = next;
    try {
      if (next) await store.save(next);
      else await store.clear();
    } catch {
      // The keychain can refuse (locked device, no space). The session still
      // works until the app closes; the person signs in again next time.
    }
    notify();
  }

  function restore(): Promise<Session | null> {
    if (known) return Promise.resolve(session);
    if (!restoring) {
      restoring = (async () => {
        let saved: Session | null = null;
        try {
          saved = await store.load();
        } catch {
          saved = null;
        }
        // A sign-in that finished while the store was being read wins.
        if (!known) {
          known = true;
          session = saved;
          notify();
        }
        return session;
      })();
    }
    return restoring.then(() => session);
  }

  async function post(path: string, body: unknown, token?: string): Promise<Json> {
    const doFetch = options.fetch ?? globalThis.fetch;
    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
    const headers: Record<string, string> = {
      Accept: 'application/json',
      'Content-Type': 'application/json',
    };
    if (token) headers.Authorization = `Bearer ${token}`;

    let status: number;
    let ok: boolean;
    let retryAfter: string | null;
    let raw: string;
    try {
      const response = await doFetch(baseUrl + path, {
        method: 'POST',
        headers,
        body: JSON.stringify(body ?? {}),
        credentials: 'omit',
        signal: controller?.signal,
      });
      status = response.status;
      ok = response.ok;
      retryAfter = response.headers?.get?.('Retry-After') ?? null;
      raw = await response.text();
    } catch {
      if (controller?.signal.aborted) throw clientError('TIMEOUT', { retryable: true });
      throw clientError('NETWORK', { retryable: true });
    } finally {
      if (timer) clearTimeout(timer);
    }

    let payload: unknown = null;
    if (raw) {
      try {
        payload = JSON.parse(raw);
      } catch {
        payload = null;
      }
    }
    if (!ok || (isRecord(payload) && payload.ok === false)) {
      throw errorFromResponse(status, payload, retryAfter, now());
    }
    if (!isRecord(payload)) throw clientError('BAD_RESPONSE', { status });
    return payload;
  }

  function refresh(): Promise<Session> {
    if (!refreshing) {
      refreshing = (async () => {
        const current = await restore();
        if (!current) throw clientError('AUTH_REQUIRED', { status: 401 });
        try {
          const payload = await post('/v1/auth/refresh', { refresh_token: current.refreshToken });
          const next = parseSession(payload, now(), current.user);
          await setSession(next);
          return next;
        } catch (error) {
          // The server refused the refresh token itself: the session is over.
          // A lost connection, a rate limit or a server fault is not that.
          if (isApiError(error) && error.status >= 400 && error.status < 500 && error.status !== 429) {
            await setSession(null);
            throw clientError('AUTH_REQUIRED', { status: 401 });
          }
          throw error;
        }
      })().finally(() => {
        refreshing = null;
      });
    }
    return refreshing;
  }

  async function freshSession(minSeconds: number): Promise<Session> {
    const current = await restore();
    if (!current) throw clientError('AUTH_REQUIRED', { status: 401 });
    const remaining = current.expiresAt - now() / 1000;
    return remaining < minSeconds ? refresh() : current;
  }

  /** A signed-in call: refreshes ahead of time, and once more on a 401. */
  async function authed(path: string, body: unknown, minSeconds = REFRESH_MARGIN_SECONDS): Promise<Json> {
    const first = await freshSession(minSeconds);
    try {
      return await post(path, body, first.accessToken);
    } catch (error) {
      if (!isApiError(error) || error.status !== 401) throw error;
      const moved = session && session.accessToken !== first.accessToken ? session : await refresh();
      return post(path, body, moved.accessToken);
    }
  }

  function workspacePath(projectId: string): string {
    return `/v1/projects/${requireUuid(projectId)}/workspace`;
  }

  function cleanEmail(email: string): string {
    const value = typeof email === 'string' ? email.trim() : '';
    if (!value) throw clientError('EMAIL_REQUIRED');
    return value;
  }

  return {
    restore,

    getSession() {
      return session;
    },

    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },

    async signIn(email, password) {
      const address = cleanEmail(email);
      if (typeof password !== 'string' || !password) throw clientError('PASSWORD_REQUIRED');
      const payload = await post('/v1/auth/signin', { email: address, password });
      const next = parseSession(payload, now(), null);
      await setSession(next);
      return next;
    },

    async signUp(email, password, name) {
      const address = cleanEmail(email);
      if (
        typeof password !== 'string' ||
        password.length < PASSWORD_MIN_CHARS ||
        password.length > PASSWORD_MAX_CHARS
      ) {
        throw clientError('PASSWORD_LENGTH');
      }
      const body: Json = { email: address, password };
      const cleanName = typeof name === 'string' ? name.trim() : '';
      if (cleanName) body.name = cleanName;
      const payload = await post('/v1/auth/signup', body);
      // While the email is unconfirmed the server answers {user, session: null}.
      // If confirmation is off it answers with a session, nested or flat.
      const nested = isRecord(payload.session) ? payload.session : null;
      const source = nested ?? (text(payload.access_token) ? payload : null);
      if (!source) return { confirmationPending: true };
      const user = isRecord(payload.user) ? payload.user : null;
      const known = text(user?.id) ? { id: text(user?.id) as string, email: text(user?.email) } : null;
      await setSession(parseSession(source, now(), known));
      return { confirmationPending: false };
    },

    async recover(email) {
      await post('/v1/auth/recover', { email: cleanEmail(email) });
    },

    async signOut() {
      try {
        if (await restore()) await authed('/v1/auth/signout', {});
      } catch {
        // Signing out must always work on this device, online or not.
      } finally {
        await setSession(null);
      }
    },

    refresh,

    async listProjects() {
      const payload = await authed('/v1/auth/projects', { action: 'list' });
      if (!Array.isArray(payload.projects)) throw clientError('BAD_RESPONSE');
      return payload.projects.map(parseProject);
    },

    async createProject(name) {
      const cleanName = typeof name === 'string' ? name.trim().slice(0, 200) : '';
      if (!cleanName) throw clientError('PROJECT_NAME_REQUIRED');
      const payload = await authed('/v1/auth/projects', { action: 'create', name: cleanName });
      if (!Array.isArray(payload.projects) || payload.projects.length !== 1) {
        throw clientError('BAD_RESPONSE');
      }
      return parseProject(payload.projects[0]);
    },

    async bootstrapProject(input = {}) {
      const body: Json = {};
      if (input.projectId !== undefined) body.project_id = requireUuid(input.projectId);
      const cleanName = typeof input.name === 'string' ? input.name.trim().slice(0, 200) : '';
      if (cleanName) body.name = cleanName;
      const payload = await authed('/v1/auth/bootstrap-project', body);
      return { project: parseProject(payload.project), created: payload.created === true };
    },

    async deleteAccount() {
      const payload = await authed('/v1/auth/projects', {
        action: 'delete_account',
        confirm: ACCOUNT_DELETE_CONFIRM,
      });
      if (payload.account_deleted !== true) throw clientError('BAD_RESPONSE');
      await setSession(null);
    },

    async workspaceState(projectId) {
      return parseWorkspaceState(await authed(workspacePath(projectId), { action: 'state' }));
    },

    async startDesign(projectId, input) {
      const path = workspacePath(projectId);
      if (input.confirmed !== true) throw clientError('CONFIRMATION_REQUIRED');
      const jobId = requireUuid(input.jobId);
      const brief = typeof input.brief === 'string' ? input.brief.trim() : '';
      if (!brief) throw clientError('BRIEF_REQUIRED');
      if (brief.length > BRIEF_MAX_CHARS) throw clientError('BRIEF_TOO_LONG');
      const payload = await authed(
        path,
        {
          action: 'design',
          job_id: jobId,
          brief,
          expected_head: input.expectedHead,
          confirmed: true,
        },
        DESIGN_MIN_TOKEN_SECONDS
      );
      return parseJob(payload);
    },

    async getJob(projectId, jobId) {
      const path = workspacePath(projectId);
      return parseJob(await authed(path, { action: 'job', job_id: requireUuid(jobId) }));
    },

    newJobId() {
      return makeUuid().toLowerCase();
    },
  };
}
