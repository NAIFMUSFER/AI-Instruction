/**
 * Where the signed-in session is kept on a phone: the device keychain
 * (iOS Keychain / Android Keystore) through expo-secure-store.
 *
 * On web Metro picks `session-store.web.ts` instead, which keeps the session
 * in memory only.
 */

import * as SecureStore from 'expo-secure-store';

import type { Session, SessionStore } from './api';

// The tokens are stored under separate keys so no single value grows large.
const ACCESS_KEY = 'acs.session.access';
const REFRESH_KEY = 'acs.session.refresh';
const META_KEY = 'acs.session.meta';

/** Readable only while the device is unlocked, and never copied to another device. */
const OPTIONS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

type Meta = { expiresAt: number; userId: string; email: string | null };

function parseMeta(raw: string | null): Meta | null {
  if (!raw) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== 'object' || value === null) return null;
    const { expiresAt, userId, email } = value as Record<string, unknown>;
    if (typeof expiresAt !== 'number' || !Number.isFinite(expiresAt)) return null;
    if (typeof userId !== 'string' || !userId) return null;
    return { expiresAt, userId, email: typeof email === 'string' ? email : null };
  } catch {
    return null;
  }
}

export const sessionStore: SessionStore = {
  async load(): Promise<Session | null> {
    const [accessToken, refreshToken, rawMeta] = await Promise.all([
      SecureStore.getItemAsync(ACCESS_KEY, OPTIONS),
      SecureStore.getItemAsync(REFRESH_KEY, OPTIONS),
      SecureStore.getItemAsync(META_KEY, OPTIONS),
    ]);
    const meta = parseMeta(rawMeta);
    if (!accessToken || !refreshToken || !meta) return null;
    return {
      accessToken,
      refreshToken,
      expiresAt: meta.expiresAt,
      user: { id: meta.userId, email: meta.email },
    };
  },

  async save(session: Session): Promise<void> {
    const meta: Meta = {
      expiresAt: session.expiresAt,
      userId: session.user.id,
      email: session.user.email,
    };
    await Promise.all([
      SecureStore.setItemAsync(ACCESS_KEY, session.accessToken, OPTIONS),
      SecureStore.setItemAsync(REFRESH_KEY, session.refreshToken, OPTIONS),
      SecureStore.setItemAsync(META_KEY, JSON.stringify(meta), OPTIONS),
    ]);
  },

  async clear(): Promise<void> {
    await Promise.all([
      SecureStore.deleteItemAsync(ACCESS_KEY, OPTIONS),
      SecureStore.deleteItemAsync(REFRESH_KEY, OPTIONS),
      SecureStore.deleteItemAsync(META_KEY, OPTIONS),
    ]);
  },
};
