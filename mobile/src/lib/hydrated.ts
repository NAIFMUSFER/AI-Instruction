import { useSyncExternalStore } from 'react';

const subscribe = () => () => {};

/**
 * False only while a statically rendered web page is being taken over by the
 * app; true everywhere else, including the very first render on a phone.
 *
 * A static page is rendered ahead of time without the address's query, so a
 * screen that draws from the query must wait for this before it reads it, or
 * the first live render would not match the page already on screen.
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false
  );
}
