/**
 * The signed-in state for screens.
 *
 * `status` is 'loading' until the saved session has been read from the
 * keychain, so a signed-in person never sees a flash of the signed-out screen.
 */

import { createContext, use, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';

import type { Session, SessionUser } from './api';
import { api } from './client';

export type SessionStatus = 'loading' | 'signedOut' | 'signedIn';

export type SessionValue = {
  status: SessionStatus;
  user: SessionUser | null;
};

const SessionContext = createContext<SessionValue>({ status: 'loading', user: null });

function getServerSnapshot(): Session | null {
  return null;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const session = useSyncExternalStore(api.subscribe, api.getSession, getServerSnapshot);
  const [restored, setRestored] = useState(false);

  useEffect(() => {
    let mounted = true;
    api.restore().finally(() => {
      if (mounted) setRestored(true);
    });
    return () => {
      mounted = false;
    };
  }, []);

  const status: SessionStatus = session ? 'signedIn' : restored ? 'signedOut' : 'loading';
  return <SessionContext value={{ status, user: session?.user ?? null }}>{children}</SessionContext>;
}

export function useSession(): SessionValue {
  return use(SessionContext);
}
