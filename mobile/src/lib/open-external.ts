/** Opens a web address outside the app's own screens. */

import * as WebBrowser from 'expo-web-browser';
import { Linking, Platform } from 'react-native';

/**
 * On a phone: the in-app browser sheet, so closing it returns to the app.
 * On web, or if the sheet cannot open: the system's handler for the link.
 */
export async function openExternal(url: string): Promise<void> {
  if (Platform.OS !== 'web') {
    try {
      await WebBrowser.openBrowserAsync(url);
      return;
    } catch {
      // Fall through to the system browser.
    }
  }
  try {
    await Linking.openURL(url);
  } catch {
    // Nothing can open the link on this device; there is nothing more to do.
  }
}
