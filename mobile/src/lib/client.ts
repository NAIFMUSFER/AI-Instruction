/** The one API client of the app. */

import { uuid } from 'expo';

import { createApiClient } from './api';
import { sessionStore } from './session-store';

export const api = createApiClient({
  store: sessionStore,
  uuid: () => uuid.v4(),
});
