import assert from 'node:assert/strict';

import { API_BASE_URL, type Session, type SessionStore } from '../api';

export type RecordedCall = {
  url: string;
  path: string;
  method: string;
  headers: Record<string, string>;
  body: Record<string, unknown>;
  credentials: string | undefined;
  signal: AbortSignal | null | undefined;
};

export type Reply = Response | Error | ((call: RecordedCall) => Response | Promise<Response>);

/** A JSON response, as the engine sends them. */
export function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  });
}

/** The engine's error envelope. */
export function failure(
  status: number,
  code: string,
  message: string,
  extra: Record<string, unknown> = {},
  headers: Record<string, string> = {}
): Response {
  return json({ ok: false, error: { code, message, ...extra } }, status, headers);
}

/**
 * A `fetch` that never touches the network: it answers from a queue, records
 * every call, and fails the test on a call nobody queued a reply for or on a
 * call to any host other than the engine.
 */
export function mockFetch(replies: Reply[] = []) {
  const queue = [...replies];
  const calls: RecordedCall[] = [];
  const fetchMock = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    assert.ok(url.startsWith(`${API_BASE_URL}/`), `unexpected host in ${url}`);
    const call: RecordedCall = {
      url,
      path: url.slice(API_BASE_URL.length),
      method: init?.method ?? 'GET',
      headers: { ...(init?.headers as Record<string, string> | undefined) },
      body: typeof init?.body === 'string' ? JSON.parse(init.body) : {},
      credentials: init?.credentials,
      signal: init?.signal,
    };
    calls.push(call);
    const reply = queue.shift();
    assert.ok(reply !== undefined, `unexpected request ${call.method} ${call.path}`);
    if (reply instanceof Error) throw reply;
    return typeof reply === 'function' ? reply(call) : reply;
  }) as typeof fetch;
  return {
    fetch: fetchMock,
    calls,
    queue(...more: Reply[]) {
      queue.push(...more);
    },
    get pending() {
      return queue.length;
    },
  };
}

/** A store that records what was saved, to check persistence. */
export function recordingStore(initial: Session | null = null) {
  const state = { saved: initial, saves: 0, clears: 0 };
  const store: SessionStore = {
    async load() {
      return state.saved;
    },
    async save(session) {
      state.saved = session;
      state.saves += 1;
    },
    async clear() {
      state.saved = null;
      state.clears += 1;
    },
  };
  return { store, state };
}

export const NOW_MS = Date.UTC(2026, 11, 5, 12, 0, 0);
export const NOW_S = NOW_MS / 1000;

export const PROJECT_ID = '11111111-2222-4333-8444-555555555555';
export const OTHER_PROJECT_ID = '99999999-8888-4777-8666-555555555555';
export const JOB_ID = 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee';

/** A session with `secondsLeft` on its access token. */
export function sessionWith(secondsLeft: number, label = 'old'): Session {
  return {
    accessToken: `access-${label}`,
    refreshToken: `refresh-${label}`,
    expiresAt: NOW_S + secondsLeft,
    user: { id: 'user-1', email: 'owner@example.com' },
  };
}

/** What the engine answers to a sign-in or a refresh. */
export function tokenPayload(label: string, secondsLeft = 3600) {
  return {
    access_token: `access-${label}`,
    refresh_token: `refresh-${label}`,
    expires_in: secondsLeft,
    expires_at: NOW_S + secondsLeft,
    token_type: 'bearer',
    user: { id: 'user-1', email: 'owner@example.com' },
  };
}
