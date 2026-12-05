/**
 * The shared pieces of the interface, as the design file describes them:
 * text styles, buttons (with the 0.97 press), chip, sheet, segmented control,
 * steps list, field, progress bar and spinner.
 *
 * Layout uses logical sides (start/end) only, so everything follows the
 * right-to-left direction of the app. Every pressable is at least 44×44.
 */

import { useEffect, useState, type ReactNode } from 'react';
import {
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
  type StyleProp,
  type TextInputProps,
  type TextProps,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import Animated, {
  cancelAnimation,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Circle, Path } from 'react-native-svg';

import { CheckIcon, NoticeIcon } from '@/components/icons';
import { toArabicDigits } from '@/lib/arabic';
import { linearEasing, standardEasing, useReduceMotion } from '@/lib/motion';
import type { ProgressStep } from '@/lib/progress';
import { colors, layout, motion, opacity, radii, typography, type TypeName } from '@/theme/tokens';

// ── Text ─────────────────────────────────────────────────────────────────────

export type TxtProps = TextProps & {
  variant?: TypeName;
  color?: string;
  center?: boolean;
};

/** Text in one of the type styles. Arabic, right-to-left. */
export function Txt({ variant = 'body', color = colors.ink, center = false, style, ...rest }: TxtProps) {
  return (
    <Text
      {...rest}
      style={[typography[variant], styles.text, { color }, center ? styles.textCenter : null, style]}
    />
  );
}

// ── Press feedback ───────────────────────────────────────────────────────────

/** Shrinks to 0.97 in 0.15 s while pressed. */
function usePressScale() {
  const pressed = useSharedValue(0);
  const style = useAnimatedStyle(() => ({
    transform: [{ scale: 1 - pressed.get() * (1 - motion.pressScale) }],
  }));
  const timing = { duration: motion.pressMs, easing: standardEasing };
  return {
    style,
    onPressIn: () => pressed.set(withTiming(1, timing)),
    onPressOut: () => pressed.set(withTiming(0, timing)),
  };
}

// ── Buttons ──────────────────────────────────────────────────────────────────

export type ButtonProps = {
  label: string;
  onPress?: () => void;
  variant?: 'primary' | 'secondary';
  /** Drawn after the label on a primary button and before it on a secondary one. */
  icon?: ReactNode;
  disabled?: boolean;
  /** Work in progress: the button cannot be pressed and says so to assistive tech. */
  busy?: boolean;
  accessibilityHint?: string;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/**
 * Primary: cobalt, white 16/600, 52 high, radius 14.
 * Secondary: white with a `line` border, ink 15/500.
 */
export function Button({
  label,
  onPress,
  variant = 'primary',
  icon,
  disabled = false,
  busy = false,
  accessibilityHint,
  style,
  testID,
}: ButtonProps) {
  const press = usePressScale();
  const primary = variant === 'primary';
  const blocked = disabled || busy;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: blocked, busy }}
      disabled={blocked}
      onPress={onPress}
      onPressIn={press.onPressIn}
      onPressOut={press.onPressOut}
      testID={testID}
      style={style}>
      {({ pressed }) => (
        <Animated.View
          style={[
            styles.button,
            primary ? styles.buttonPrimary : styles.buttonSecondary,
            primary && pressed ? styles.buttonPrimaryPressed : null,
            !primary && pressed ? styles.buttonSecondaryPressed : null,
            blocked ? styles.blocked : null,
            press.style,
          ]}>
          {!primary ? icon : null}
          <Txt variant={primary ? 'button' : 'buttonSecondary'} color={primary ? colors.surface : colors.ink}>
            {label}
          </Txt>
          {primary ? icon : null}
        </Animated.View>
      )}
    </Pressable>
  );
}

export type IconButtonProps = {
  /** Read by assistive tech: the button has no visible text. */
  accessibilityLabel: string;
  onPress?: () => void;
  children: ReactNode;
};

/** A round 44 px button with an `inkLine` border, for the dark area. */
export function IconButtonOnInk({ accessibilityLabel, onPress, children }: IconButtonProps) {
  const press = usePressScale();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      onPress={onPress}
      onPressIn={press.onPressIn}
      onPressOut={press.onPressOut}>
      <Animated.View style={[styles.iconButton, press.style]}>{children}</Animated.View>
    </Pressable>
  );
}

export type TextLinkProps = {
  label: string;
  onPress?: () => void;
  color?: string;
  icon?: ReactNode;
  accessibilityHint?: string;
  style?: StyleProp<ViewStyle>;
};

/** A quiet text link, 44 high. */
export function TextLink({ label, onPress, color = colors.muted, icon, accessibilityHint, style }: TextLinkProps) {
  return (
    <Pressable
      accessibilityRole="link"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      onPress={onPress}
      style={[styles.textLink, style]}>
      {({ pressed }) => (
        <>
          <Txt variant="link" color={pressed ? colors.cobaltDeep : color} center>
            {label}
          </Txt>
          {icon}
        </>
      )}
    </Pressable>
  );
}

// ── Chip ─────────────────────────────────────────────────────────────────────

export type ChipProps = {
  label: string;
  selected: boolean;
  onToggle: () => void;
};

/**
 * A choice chip: 40 high with a `line` border; selected, it takes the
 * cobalt tint, cobalt-deep text and a check. The pressable around it is 44
 * high so the tap target meets the minimum.
 */
export function Chip({ label, selected, onToggle }: ChipProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected }}
      aria-pressed={selected}
      onPress={onToggle}
      style={styles.chipTarget}>
      <View style={[styles.chip, selected ? styles.chipSelected : null]}>
        {selected ? <CheckIcon size={14} strokeWidth={2.6} color={colors.cobaltDeep} /> : null}
        <Txt variant="chip" color={selected ? colors.cobaltDeep : colors.ink}>
          {label}
        </Txt>
      </View>
    </Pressable>
  );
}

// ── Sheet ────────────────────────────────────────────────────────────────────

export type SheetProps = {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
};

/** The white sheet: rides 24 px over the dark area, 28 px top corners. */
export function Sheet({ children, style }: SheetProps) {
  return <View style={[styles.sheet, style]}>{children}</View>;
}

// ── Segmented control ────────────────────────────────────────────────────────

export type SegmentedOption<T extends string> = { value: T; label: string };

export type SegmentedProps<T extends string> = {
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  accessibilityLabel: string;
};

/** A capsule on the dark area; the active option is `onInk` with ink text. */
export function Segmented<T extends string>({ options, value, onChange, accessibilityLabel }: SegmentedProps<T>) {
  return (
    <View accessibilityRole="tablist" accessibilityLabel={accessibilityLabel} style={styles.segmented}>
      {options.map((option) => {
        const on = option.value === value;
        return (
          <Pressable
            key={option.value}
            accessibilityRole="tab"
            accessibilityLabel={option.label}
            accessibilityState={{ selected: on }}
            onPress={() => onChange(option.value)}
            style={styles.segmentTarget}>
            <View style={[styles.segment, on ? styles.segmentOn : null]}>
              <Txt variant="segment" color={on ? colors.ink : colors.onInkSoft}>
                {option.label}
              </Txt>
            </View>
          </Pressable>
        );
      })}
    </View>
  );
}

// ── Field ────────────────────────────────────────────────────────────────────

export type FieldProps = TextInputProps & {
  label: string;
  /** Height in lines for a multi-line field. */
  lines?: number;
  /**
   * The value is Latin text (an email, a password): it is written left to
   * right, so what is typed last (a dot, an @) stays at the end where it is
   * expected, instead of jumping to the other side.
   */
  latin?: boolean;
};

/** A labelled input: `field` background, `line` border, radius 14. */
export function Field({ label, lines, latin = false, style, onFocus, onBlur, ...input }: FieldProps) {
  const multiline = lines !== undefined && lines > 1;
  const [focused, setFocused] = useState(false);
  return (
    <View style={[styles.field, focused ? styles.fieldFocused : null]}>
      <Txt variant="label" color={colors.muted}>
        {label}
      </Txt>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={colors.muted}
        selectionColor={colors.cobalt}
        multiline={multiline}
        textAlignVertical={multiline ? 'top' : 'center'}
        {...input}
        onFocus={(event) => {
          setFocused(true);
          onFocus?.(event);
        }}
        onBlur={(event) => {
          setFocused(false);
          onBlur?.(event);
        }}
        style={[
          typography.body,
          styles.input,
          latin ? styles.inputLatin : null,
          WEB_NO_FOCUS_RING,
          multiline ? { height: typography.body.lineHeight * (lines ?? 1) } : styles.inputSingle,
          style,
        ]}
      />
    </View>
  );
}

/**
 * The field's own border turns cobalt on focus, so the browser's ring around
 * the bare input is turned off. `none` is a web-only value, hence the cast.
 */
const WEB_NO_FOCUS_RING =
  Platform.OS === 'web' ? ({ outlineStyle: 'none' } as unknown as TextStyle) : null;

// ── Notice ───────────────────────────────────────────────────────────────────

export type NoticeProps = {
  children: string;
  /** 'problem' is announced at once by screen readers. */
  kind?: 'info' | 'problem';
};

/** A message in place: what happened and what to do about it. */
export function Notice({ children, kind = 'info' }: NoticeProps) {
  return (
    <View
      accessibilityRole={kind === 'problem' ? 'alert' : 'text'}
      accessibilityLiveRegion={kind === 'problem' ? 'assertive' : 'polite'}
      style={styles.notice}>
      <View style={styles.noticeIcon}>
        <NoticeIcon size={18} color={kind === 'problem' ? colors.ink : colors.muted} />
      </View>
      <Txt variant="secondary" color={colors.ink} style={styles.noticeText}>
        {children}
      </Txt>
    </View>
  );
}

// ── Spinner ──────────────────────────────────────────────────────────────────

export type SpinnerProps = {
  /** False stops the turning (screen not focused, app in the background). */
  active?: boolean;
  size?: number;
};

/** The running-step mark: an amber arc turning once a second. */
export function Spinner({ active = true, size = 24 }: SpinnerProps) {
  const reduceMotion = useReduceMotion();
  const turning = active && !reduceMotion;
  const turn = useSharedValue(0);

  useEffect(() => {
    cancelAnimation(turn);
    turn.set(0);
    if (!turning) return;
    turn.set(withRepeat(withTiming(1, { duration: motion.spinnerMs, easing: linearEasing }), -1, false));
    return () => cancelAnimation(turn);
  }, [turning, turn]);

  const style = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.get() * 360}deg` }] }));

  return (
    <Animated.View style={[{ width: size, height: size }, style]}>
      <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
        <Circle cx={12} cy={12} r={9} stroke={colors.amberTrack} strokeWidth={2.4} />
        <Path d="M12 3a9 9 0 0 1 9 9" stroke={colors.amberSpinner} strokeWidth={2.4} strokeLinecap="round" />
      </Svg>
    </Animated.View>
  );
}

// ── Progress bar ─────────────────────────────────────────────────────────────

export type ProgressBarProps = {
  /** 0..1 */
  fraction: number;
  /** False applies changes at once instead of animating. */
  active?: boolean;
};

/** A 4 px bar that grows from the start side in 0.8 s. */
export function ProgressBar({ fraction, active = true }: ProgressBarProps) {
  const reduceMotion = useReduceMotion();
  const animate = active && !reduceMotion;
  const clamped = Math.min(1, Math.max(0, fraction));
  const shown = useSharedValue(clamped);

  useEffect(() => {
    if (!animate) {
      cancelAnimation(shown);
      shown.set(clamped);
      return;
    }
    shown.set(withTiming(clamped, { duration: motion.progressBarMs, easing: standardEasing }));
  }, [clamped, animate, shown]);

  const style = useAnimatedStyle(() => ({ width: `${shown.get() * 100}%` }));

  return (
    <View
      accessibilityRole="progressbar"
      accessibilityValue={{ min: 0, max: 100, now: Math.round(clamped * 100) }}
      style={styles.barTrack}>
      <Animated.View style={[styles.barFill, style]} />
    </View>
  );
}

// ── Steps list ───────────────────────────────────────────────────────────────

export type StepsListProps = {
  steps: readonly ProgressStep[];
  /** False stops the spinner of the running step. */
  active?: boolean;
};

const STATUS_WORDS = { done: 'انتهت', now: 'جارية الآن', todo: 'ما بدأت' } as const;

/**
 * Rows of 40 px. Done: a cobalt disc with a check. Running: the amber
 * spinner. Not started: a grey ring with the step number.
 */
export function StepsList({ steps, active = true }: StepsListProps) {
  return (
    <View accessibilityRole="list">
      {steps.map((step) => (
        <View
          key={step.phase}
          accessible
          accessibilityLabel={`${step.label}، ${STATUS_WORDS[step.status]}`}
          style={styles.stepRow}>
          {step.status === 'done' ? (
            <View style={styles.stepDone}>
              <CheckIcon size={13} strokeWidth={3} color={colors.surface} />
            </View>
          ) : null}
          {step.status === 'now' ? <Spinner active={active} /> : null}
          {step.status === 'todo' ? (
            <View style={styles.stepTodo}>
              <Txt variant="stepNumber" color={colors.muted}>
                {toArabicDigits(step.number)}
              </Txt>
            </View>
          ) : null}
          <Txt
            variant={step.status === 'now' ? 'stepNow' : 'step'}
            color={step.status === 'todo' ? colors.muted : colors.ink}
            style={styles.stepLabel}>
            {step.label}
          </Txt>
        </View>
      ))}
    </View>
  );
}

// ── Styles ───────────────────────────────────────────────────────────────────

const text: TextStyle = { writingDirection: 'rtl' };

const styles = StyleSheet.create({
  text,
  textCenter: { textAlign: 'center' },

  button: {
    minHeight: layout.buttonHeight,
    borderRadius: radii.control,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 16,
  },
  buttonPrimary: { backgroundColor: colors.cobalt, gap: 10 },
  buttonPrimaryPressed: { backgroundColor: colors.cobaltDeep },
  buttonSecondary: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
    gap: 8,
  },
  buttonSecondaryPressed: { backgroundColor: colors.field },
  blocked: { opacity: opacity.disabled },

  iconButton: {
    width: layout.minTap,
    height: layout.minTap,
    borderRadius: radii.round,
    borderWidth: 1,
    borderColor: colors.inkLine,
    alignItems: 'center',
    justifyContent: 'center',
  },

  textLink: {
    minHeight: layout.minTap,
    minWidth: layout.minTap,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    alignSelf: 'center',
    gap: 6,
    paddingHorizontal: 8,
  },

  chipTarget: {
    minHeight: layout.minTap,
    minWidth: layout.minTap,
    justifyContent: 'center',
  },
  chip: {
    height: layout.chipHeight,
    // 12, not the reference's 14: with 14 the four home chips are a few
    // points wider than a 390-point screen allows in one row.
    paddingHorizontal: 12,
    borderRadius: radii.chip,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.surface,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  chipSelected: {
    backgroundColor: colors.cobaltTint,
    borderColor: colors.cobaltTintLine,
  },

  sheet: {
    marginTop: -layout.sheetOverlap,
    backgroundColor: colors.surface,
    borderTopStartRadius: radii.sheet,
    borderTopEndRadius: radii.sheet,
    paddingTop: 22,
    paddingHorizontal: layout.gutter,
  },

  // The capsule is 44 high with 4 px around and between the options. The
  // padding sits on each pressable, so every option is a full 44 px target.
  segmented: {
    height: layout.minTap,
    paddingHorizontal: 2,
    borderRadius: radii.segmented,
    backgroundColor: colors.inkRaised,
    flexDirection: 'row',
  },
  segmentTarget: { flex: 1, paddingVertical: 4, paddingHorizontal: 2 },
  segment: {
    flex: 1,
    borderRadius: radii.segmented - 4,
    alignItems: 'center',
    justifyContent: 'center',
  },
  segmentOn: { backgroundColor: colors.onInk },

  field: {
    backgroundColor: colors.field,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radii.control,
    paddingVertical: 12,
    paddingHorizontal: 14,
    gap: 6,
  },
  fieldFocused: { borderColor: colors.cobalt },
  input: {
    color: colors.ink,
    padding: 0,
    margin: 0,
    borderWidth: 0,
    backgroundColor: 'transparent',
    writingDirection: 'rtl',
  },
  inputLatin: { writingDirection: 'ltr' },
  inputSingle: { height: 28 },

  notice: {
    flexDirection: 'row',
    gap: 10,
    backgroundColor: colors.field,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radii.control,
    paddingVertical: 12,
    paddingHorizontal: 14,
  },
  noticeIcon: { paddingTop: 3 },
  noticeText: { flex: 1 },

  barTrack: {
    height: 4,
    borderRadius: radii.mark,
    backgroundColor: colors.hairline,
    overflow: 'hidden',
    flexDirection: 'row',
  },
  barFill: {
    height: 4,
    borderRadius: radii.mark,
    backgroundColor: colors.cobalt,
  },

  stepRow: {
    height: layout.stepRow,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  stepDone: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: colors.cobalt,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepTodo: {
    width: 24,
    height: 24,
    borderRadius: 12,
    borderWidth: 1.5,
    borderColor: colors.stepTodoRing,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepLabel: { flex: 1 },
});
