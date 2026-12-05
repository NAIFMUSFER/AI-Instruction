/**
 * Line icons, 1.6 to 2 px strokes on a 24-unit grid (design file).
 * The paths of the logo, tab icons, back chevron, arrow and check are the
 * reference screens' own.
 *
 * The app is Arabic-only and right-to-left, so the directional icons are
 * drawn for that: "back" points right and "forward" points left.
 */

import type { ReactNode } from 'react';
import { Platform } from 'react-native';
import Svg, { Circle, Path, Rect } from 'react-native-svg';

import { colors } from '@/theme/tokens';

export type IconProps = {
  size?: number;
  color?: string;
  strokeWidth?: number;
};

/**
 * Icons are decoration: the control around them carries the label. Each
 * platform has its own way to keep them away from assistive tech.
 */
const DECORATIVE =
  Platform.OS === 'web'
    ? ({ 'aria-hidden': true } as const)
    : ({ accessibilityElementsHidden: true, importantForAccessibility: 'no-hide-descendants' } as const);

type FrameProps = IconProps & { children: ReactNode; defaultStroke: number; defaultSize?: number };

function Frame({ size, color = colors.ink, strokeWidth, defaultStroke, defaultSize = 22, children }: FrameProps) {
  const side = size ?? defaultSize;
  return (
    <Svg
      width={side}
      height={side}
      viewBox="0 0 24 24"
      fill="none"
      stroke={color}
      strokeWidth={strokeWidth ?? defaultStroke}
      strokeLinecap="round"
      strokeLinejoin="round"
      {...DECORATIVE}>
      {children}
    </Svg>
  );
}

/** The ACS mark: an isometric block. Also the "my projects" tab icon. */
export function CubeIcon(props: IconProps) {
  return (
    <Frame defaultStroke={1.6} {...props}>
      <Path d="M12 2.5l8.5 4.9v9.2L12 21.5l-8.5-4.9V7.4z" />
      <Path d="M3.5 7.4L12 12.3l8.5-4.9M12 12.3v9.2" />
    </Frame>
  );
}

export function HomeIcon(props: IconProps) {
  return (
    <Frame defaultStroke={1.6} {...props}>
      <Path d="M4 11l8-7 8 7v8.5a.5.5 0 0 1-.5.5H15v-6H9v6H4.5a.5.5 0 0 1-.5-.5z" />
    </Frame>
  );
}

export function GridIcon(props: IconProps) {
  return (
    <Frame defaultStroke={1.6} {...props}>
      <Rect x={3.5} y={4} width={7} height={7} rx={1.5} />
      <Rect x={13.5} y={4} width={7} height={7} rx={1.5} />
      <Rect x={3.5} y={13.5} width={7} height={7} rx={1.5} />
      <Rect x={13.5} y={13.5} width={7} height={7} rx={1.5} />
    </Frame>
  );
}

export function UserIcon(props: IconProps) {
  return (
    <Frame defaultStroke={1.6} {...props}>
      <Circle cx={12} cy={8} r={4} />
      <Path d="M4 20c1.5-4 4.5-5 8-5s6.5 1 8 5" />
    </Frame>
  );
}

/** Back, in a right-to-left screen: points right. */
export function BackIcon(props: IconProps) {
  return (
    <Frame defaultStroke={1.8} defaultSize={20} {...props}>
      <Path d="M9 6l6 6-6 6" />
    </Frame>
  );
}

/** Forward, in a right-to-left screen: points left. */
export function ForwardIcon(props: IconProps) {
  return (
    <Frame defaultStroke={2} defaultSize={18} {...props}>
      <Path d="M19 12H5m0 0l6-6m-6 6l6 6" />
    </Frame>
  );
}

/** A quiet "opens this" chevron at the end of a row: points left. */
export function RowChevronIcon(props: IconProps) {
  return (
    <Frame defaultStroke={1.8} defaultSize={20} {...props}>
      <Path d="M15 6l-6 6 6 6" />
    </Frame>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <Frame defaultStroke={2} defaultSize={14} {...props}>
      <Path d="M5 12.5l4.5 4.5L19 7.5" />
    </Frame>
  );
}

/** Leaves the app for the browser. */
export function ExternalIcon(props: IconProps) {
  return (
    <Frame defaultStroke={1.8} defaultSize={16} {...props}>
      <Path d="M10 5H7a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3" />
      <Path d="M14 5h5v5M19 5l-8 8" />
    </Frame>
  );
}

/** Marks a message that needs attention. */
export function NoticeIcon(props: IconProps) {
  return (
    <Frame defaultStroke={1.8} defaultSize={20} {...props}>
      <Circle cx={12} cy={12} r={9} />
      <Path d="M12 7.5v5.5M12 16.4v.1" />
    </Frame>
  );
}
