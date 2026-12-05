/**
 * ACS mobile design tokens.
 *
 * Source: the owner's DESIGN.md (colours, type, radii, motion) plus the seven
 * extra shades that only appear in the three reference screens. Nothing in the
 * app may use a colour, font or easing that is not defined here.
 *
 * This file is plain data: it imports nothing, so pure modules and tests can
 * read it without loading React Native.
 */

export const colors = {
  // Dark model area
  /** Model-area background, and primary text on white. */
  ink: '#0E1A24',
  /** Ground shadow under the model, segmented-control track on dark. */
  inkRaised: '#16263A',
  /** Button borders on dark. */
  inkLine: '#2C3B48',
  /** Text on dark. */
  onInk: '#E8ECEB',
  /** Secondary text on dark. */
  onInkMuted: '#93A0A8',
  /** Secondary text on dark when the text is very small. */
  onInkSoft: '#C3CCD1',

  // White sheet
  /** The bottom sheet. */
  surface: '#FFFFFF',
  /** Input background. */
  field: '#F3F5F4',
  /** Input and secondary-button borders. */
  line: '#D5DAD8',
  /** Secondary text on white. */
  muted: '#56626B',

  // Accent
  /** Primary colour: main button, active item, progress. */
  cobalt: '#2B45D6',
  /** Text on cobaltTint, and the pressed state. */
  cobaltDeep: '#1F33A8',
  /** Background of selected chips and badges. */
  cobaltTint: '#E8ECFF',

  // Scan plane (the measuring plane that travels over the model)
  scanLine: '#7D90FF',
  /** Used at `opacity.scanFill`. */
  scanFill: '#4D66FF',

  // Amber
  /** Lit windows only. */
  amber: '#F0A31A',
  /** The spinner arc. */
  amberSpinner: '#D98B05',

  // Model faces
  facadeFront: '#E4E8E6',
  facadeSide: '#AEB9B6',
  facadeRoof: '#F7F8F7',
  facadeWindow: '#3A4A5C',

  // The seven extra shades used by the reference screens
  /** #E3E7E5: tab-bar top border and the progress-bar track. */
  hairline: '#E3E7E5',
  /** #B7C2FF: border of a selected chip. */
  cobaltTintLine: '#B7C2FF',
  /** #C7CDCB: ring around the number of a step that has not started. */
  stepTodoRing: '#C7CDCB',
  /** #F4E3C2: the spinner track. */
  amberTrack: '#F4E3C2',
  /** #DCE2FF: front face of the selected floor. */
  facadeFrontSelected: '#DCE2FF',
  /** #9FAEF2: side face of the selected floor. */
  facadeSideSelected: '#9FAEF2',
  /** #F1F3FF: roof of the selected floor. */
  facadeRoofSelected: '#F1F3FF',
} as const;

export type ColorName = keyof typeof colors;

export const opacity = {
  /** Fill of the scan plane on the home screen. */
  scanFill: 0.14,
  /** Fill of the scan plane on the progress screen (reference value). */
  scanFillResting: 0.16,
  /** Floors that are not the selected one in the model view. */
  floorDimmed: 0.38,
  /** A control that cannot be used right now. */
  disabled: 0.45,
} as const;

export const radii = {
  /** Top corners of the sheet. */
  sheet: 28,
  /** Buttons and fields. */
  control: 14,
  /** Floor-rail buttons. */
  floorButton: 12,
  /** Chips: half of their 40 px height. */
  chip: 20,
  /** Segmented control: half of its 44 px height. */
  segmented: 22,
  /** Round 44 px icon buttons. */
  round: 22,
  /** Small marks: the tab indicator and the progress bar. */
  mark: 2,
} as const;

export const layout = {
  /** Side margin of every screen. */
  gutter: 20,
  /** How far the sheet rides over the dark area. */
  sheetOverlap: 24,
  /** Height of full-width buttons. */
  buttonHeight: 52,
  /** Smallest allowed tap target. */
  minTap: 44,
  /** Visual height of a chip (its tap area is still minTap). */
  chipHeight: 40,
  /** Rows of the steps list. */
  stepRow: 40,
  /** Tab bar height before the bottom safe-area inset is added. */
  tabBar: 72,
  /** Design width of the reference screens. */
  designWidth: 390,
  /** Dark model area of the home screen in the reference. */
  homeModelHeight: 372,
  /** Header top padding in the reference (status bar included). */
  headerTop: 52,
} as const;

/** The only typeface. Each weight is registered under its own family name. */
export const fonts = {
  200: 'Alexandria_200ExtraLight',
  300: 'Alexandria_300Light',
  400: 'Alexandria_400Regular',
  500: 'Alexandria_500Medium',
  600: 'Alexandria_600SemiBold',
  700: 'Alexandria_700Bold',
} as const;

export type FontWeight = keyof typeof fonts;

type TypeStyle = {
  fontFamily: string;
  fontSize: number;
  lineHeight: number;
};

function type(size: number, weight: FontWeight, lineHeight: number): TypeStyle {
  return { fontFamily: fonts[weight], fontSize: size, lineHeight: Math.round(size * lineHeight) };
}

/**
 * Type scale. Sizes and weights are the design file's; line heights are the
 * reference screens' where they give one, and 1.5 otherwise (Arabic needs the
 * room: marks above and below the line clip at tighter values).
 */
export const typography = {
  /** Screen title: 24 / 600. */
  screenTitle: type(24, 600, 1.4),
  /** Sheet title: 20 / 600. */
  sheetTitle: type(20, 600, 1.5),
  /** Body: 15 / 300 / 1.6. */
  body: type(15, 300, 1.6),
  /** Secondary text: 14 / 300, drawn in `muted`. */
  secondary: type(14, 300, 1.7),
  /** Field label: 12 / 500. */
  label: type(12, 500, 1.5),
  /** Tab bar label: 11. */
  tab: type(11, 400, 1.5),
  tabActive: type(11, 600, 1.5),
  /** Large numbers (the percentage): 34 / 200, drawn in `cobalt`. */
  bigNumber: type(34, 200, 1.3),
  /** Primary button: 16 / 600. */
  button: type(16, 600, 1.5),
  /** Secondary button: 15 / 500. */
  buttonSecondary: type(15, 500, 1.5),
  /** Chip: 13 / 500. */
  chip: type(13, 500, 1.5),
  /** Text link under the main button: 13. */
  link: type(13, 400, 1.5),
  /** Steps list: 14 / 400, and 600 for the running step. */
  step: type(14, 400, 1.5),
  stepNow: type(14, 600, 1.5),
  /** Number inside the ring of a step that has not started: 11. */
  stepNumber: type(11, 400, 1.4),
  /** Brand word next to the logo: 17 / 600. */
  brand: type(17, 600, 1.4),
  /** Title in a dark header: 16 / 500. */
  headerTitle: type(16, 500, 1.5),
  /** Quiet caption in a dark header: 14 / 400. */
  headerCaption: type(14, 400, 1.5),
  /** Segmented control: 14 / 500. */
  segment: type(14, 500, 1.5),
  /** Dimension labels under the model: 11. */
  dimension: type(11, 400, 1.4),
  /** Emphasised row text (a list title): 15 / 500. */
  rowTitle: type(15, 500, 1.6),
} as const;

export type TypeName = keyof typeof typography;

/**
 * Motion. Every transition uses `easing` (cubic-bezier(.2,.8,.2,1)); the one
 * exception is the spinner, which turns at a constant rate.
 */
export const motion = {
  easing: [0.2, 0.8, 0.2, 1] as const,
  /** 1. Home: each floor drops in from -44 px, 0.7 s, 0.16 s apart, from 0.25 s. */
  floorRiseMs: 700,
  floorRiseDrop: 44,
  floorRiseStartMs: 250,
  floorRiseStaggerMs: 160,
  /** 2. Lit windows fade in over 1.6 s once the floors are up. */
  litFadeMs: 1600,
  litStartMs: 1400,
  litStaggerMs: 120,
  /** 3. Scan plane: ground to roof in 3.6 s, repeating, after 2 s. */
  scanCycleMs: 3600,
  scanStartMs: 2000,
  /** 4. Progress: floors follow real progress. */
  progressFloorMoveMs: 750,
  progressFloorFadeMs: 600,
  progressFloorDrop: 40,
  progressPlaneMs: 750,
  progressBarMs: 800,
  /** 5. Model view: picking a floor, switching model/plan. */
  floorPickMs: 600,
  floorPickLift: 46,
  viewSwitchMs: 450,
  viewSwitchRise: 8,
  /** 6. Pressed buttons shrink to 0.97 in 0.15 s. */
  pressScale: 0.97,
  pressMs: 150,
  /** Spinner: one turn a second, linear. */
  spinnerMs: 1000,
} as const;
