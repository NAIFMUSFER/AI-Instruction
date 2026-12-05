/**
 * Web has no keychain, so the session is kept in memory and ends when the
 * page is closed or reloaded. The web build exists for review, not for use.
 */

import { createMemorySessionStore, type SessionStore } from './api';

export const sessionStore: SessionStore = createMemorySessionStore();
