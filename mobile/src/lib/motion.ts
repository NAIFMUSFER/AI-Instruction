/**
 * When motion is allowed, and the one easing curve.
 *
 * Motion stops when the OS asks for reduced motion, when the screen is not
 * the focused one, and when the app is in the background.
 */

import { useEffect, useState } from 'react';
import { AccessibilityInfo, AppState, Platform } from 'react-native';
import { Easing, useReducedMotion } from 'react-native-reanimated';

import { motion } from '@/theme/tokens';

/** cubic-bezier(.2,.8,.2,1): every transition in the app. */
export const standardEasing = Easing.bezier(...motion.easing);

/** Constant rate, for the spinner only. */
export const linearEasing = Easing.linear;

/** The OS "reduce motion" setting, followed while the app runs. */
export function useReduceMotion(): boolean {
  // Reanimated reads the setting once at launch; on a phone start from that,
  // so the very first frame is already right, then follow changes.
  //
  // A statically rendered web page is drawn ahead of time without knowing the
  // setting, and the first live render has to match that page, so on web the
  // first render does not know it either and the effect below corrects it at
  // once. (Starting from the real value there left the lit windows hidden.)
  const atLaunch = useReducedMotion();
  const [reduce, setReduce] = useState(Platform.OS === 'web' ? false : atLaunch);

  useEffect(() => {
    let mounted = true;
    AccessibilityInfo.isReduceMotionEnabled()
      .then((value) => {
        if (mounted) setReduce(value);
      })
      .catch(() => {});
    const subscription = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduce);
    return () => {
      mounted = false;
      subscription.remove();
    };
  }, []);

  return reduce;
}

/** Whether the app is in the foreground. */
export function useAppActive(): boolean {
  const [active, setActive] = useState(AppState.currentState !== 'background');

  useEffect(() => {
    const subscription = AppState.addEventListener('change', (next) => {
      setActive(next === 'active');
    });
    return () => subscription.remove();
  }, []);

  return active;
}
