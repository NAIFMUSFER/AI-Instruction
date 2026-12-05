/**
 * The product viewer inside the app: a web view on the live viewer page.
 * (The web build has its own file, `viewer-frame.web.tsx`.)
 */

import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { WebView } from 'react-native-webview';

import { Button, Notice, Spinner, Txt } from '@/components/ui';
import { isViewerUrl } from '@/lib/gallery';
import { openExternal } from '@/lib/open-external';
import { colors, layout } from '@/theme/tokens';

export type ViewerFrameProps = {
  /** Address of the viewer page. */
  url: string;
  /** Name of the model, for assistive tech. */
  title: string;
  /** False stops the loading mark turning. */
  active?: boolean;
};

export function ViewerFrame({ url, title, active = true }: ViewerFrameProps) {
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  if (failed) {
    return (
      <View style={styles.message}>
        <Notice kind="problem">ما فتح المجسّم. تأكد من اتصالك بالإنترنت وحاول مرة ثانية.</Notice>
        <Button
          label="حاول مرة ثانية"
          onPress={() => {
            setFailed(false);
            setLoading(true);
            setAttempt((count) => count + 1);
          }}
        />
      </View>
    );
  }

  return (
    <View style={styles.fill}>
      <WebView
        key={attempt}
        source={{ uri: url }}
        accessibilityLabel={`مجسّم ${title}`}
        originWhitelist={['https://*']}
        // The viewer stays on its own site; any other link the person taps
        // opens in the browser instead of inside the app.
        onShouldStartLoadWithRequest={(request) => {
          if (isViewerUrl(request.url)) return true;
          if (!request.isTopFrame) return true;
          if (/^https?:\/\//i.test(request.url)) void openExternal(request.url);
          return false;
        }}
        setSupportMultipleWindows={false}
        onLoadEnd={() => setLoading(false)}
        onError={() => setFailed(true)}
        onHttpError={(event) => {
          if (event.nativeEvent.statusCode >= 400 && isViewerUrl(event.nativeEvent.url)) setFailed(true);
        }}
        onContentProcessDidTerminate={() => setFailed(true)}
        onRenderProcessGone={() => setFailed(true)}
        style={styles.web}
        containerStyle={styles.web}
      />
      {loading ? (
        <View accessibilityLiveRegion="polite" style={styles.loading}>
          <Spinner active={active} />
          <Txt variant="secondary" color={colors.onInkMuted}>
            نفتح المجسّم…
          </Txt>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1, backgroundColor: colors.ink },
  web: { flex: 1, backgroundColor: colors.ink },
  loading: {
    ...StyleSheet.absoluteFill,
    backgroundColor: colors.ink,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 12,
  },
  message: {
    flex: 1,
    backgroundColor: colors.surface,
    padding: layout.gutter,
    gap: 14,
  },
});
