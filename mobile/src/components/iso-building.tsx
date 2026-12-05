/**
 * The isometric building: the hero of the app.
 *
 * Geometry comes from `lib/iso.ts` (a port of the reference screens). Each
 * floor is its own animated layer (a view holding a small SVG), so a floor can
 * fade and drop in on its own; the lit windows of a floor and the scan plane
 * are layers too. Layers are placed with percentages of the canvas, so the
 * drawing scales to any width without measuring; only the drop distances need
 * the measured scale.
 *
 * Motion stops when `active` is false (screen not focused, app in the
 * background) and when the OS asks for reduced motion: everything then shows
 * its final state at once and the travelling scan plane is hidden.
 */

import { useEffect, useState, type ReactNode } from 'react';
import { StyleSheet, View, type LayoutChangeEvent, type StyleProp, type ViewStyle } from 'react-native';
import Animated, {
  cancelAnimation,
  interpolate,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Ellipse, Polygon } from 'react-native-svg';

import { Txt } from '@/components/ui';
import {
  buildBuilding,
  placeInside,
  REFERENCE_FLOORS,
  toPointsAttr,
  toViewBoxAttr,
  type Box,
  type IsoBuilding as Building,
  type IsoFloor,
} from '@/lib/iso';
import { linearEasing, standardEasing, useReduceMotion } from '@/lib/motion';
import { colors, motion, opacity } from '@/theme/tokens';

export type IsoBuildingProps = {
  /** Floors of the whole building. Default 6, the reference building. */
  floors?: number;
  /** Floors standing now. Default: all of them. */
  built?: number;
  /**
   * 'rise': on mount each floor drops in after the one below (home screen).
   * 'none': floors standing at mount are simply there; later changes of
   * `built` animate (progress screen).
   */
  entrance?: 'rise' | 'none';
  /** Whether the lit (amber) windows are on. They fade in. */
  lit?: boolean;
  /**
   * 'loop': the scan plane travels from the ground to the roof again and again.
   * 'rest': it stands on the last built floor.
   */
  scan?: 'loop' | 'rest' | 'off';
  /** Dashed outline of the footprint on the ground. */
  footprint?: boolean;
  /** Dimension labels under the front and side faces. */
  dimensions?: { front: string; side: string } | null;
  /** False stops all motion: the screen is not focused or the app is not active. */
  active?: boolean;
  accessibilityLabel: string;
  style?: StyleProp<ViewStyle>;
};

export function IsoBuilding({
  floors = REFERENCE_FLOORS,
  built,
  entrance = 'none',
  lit = false,
  scan = 'off',
  footprint = false,
  dimensions = null,
  active = true,
  accessibilityLabel,
  style,
}: IsoBuildingProps) {
  const building = buildBuilding(floors);
  const frame = building.viewBox;
  const standing = Math.min(building.floors.length, Math.max(0, built ?? building.floors.length));
  const reduceMotion = useReduceMotion();
  const animate = active && !reduceMotion;
  const rise = entrance === 'rise';

  // Canvas units → points. 1 until measured, which is right at the design width.
  const [scale, setScale] = useState(1);
  const onLayout = (event: LayoutChangeEvent) => {
    const next = event.nativeEvent.layout.width / frame.width;
    if (next > 0 && Math.abs(next - scale) > 0.001) setScale(next);
  };

  return (
    <View
      accessible
      accessibilityRole="image"
      accessibilityLabel={accessibilityLabel}
      onLayout={onLayout}
      style={[styles.canvas, { aspectRatio: frame.width / frame.height }, style]}>
      <Layer box={building.shadowBounds} frame={frame}>
        <Ellipse
          cx={building.shadow.cx}
          cy={building.shadow.cy}
          rx={building.shadow.rx}
          ry={building.shadow.ry}
          fill={colors.inkRaised}
        />
      </Layer>

      {footprint ? (
        <Layer box={building.footprintBounds} frame={frame}>
          <Polygon
            points={toPointsAttr(building.footprint)}
            fill="none"
            stroke={colors.inkLine}
            strokeWidth={1}
            strokeDasharray="4 4"
          />
        </Layer>
      ) : null}

      {building.floors.map((floor) => (
        <FloorLayer
          key={floor.index}
          floor={floor}
          frame={frame}
          scale={scale}
          shown={floor.index < standing}
          lit={lit}
          animate={animate}
          rise={rise}
        />
      ))}

      {scan === 'loop' ? <ScanLoop building={building} scale={scale} animate={animate} /> : null}
      {scan === 'rest' ? (
        <ScanRest building={building} scale={scale} animate={animate} level={standing} />
      ) : null}

      {dimensions ? (
        <>
          <DimensionLabel x={132} y={316} frame={frame} text={dimensions.front} />
          <DimensionLabel x={276} y={320} frame={frame} text={dimensions.side} />
        </>
      ) : null}
    </View>
  );
}

// ── Layers ───────────────────────────────────────────────────────────────────

function placement(box: Box, frame: Box): ViewStyle {
  const placed = placeInside(box, frame);
  return {
    position: 'absolute',
    left: `${placed.left}%`,
    top: `${placed.top}%`,
    width: `${placed.width}%`,
    height: `${placed.height}%`,
  };
}

/** A still layer: a view the size of `box` holding an SVG that shows `box`. */
function Layer({ box, frame, children }: { box: Box; frame: Box; children: ReactNode }) {
  return (
    <View style={[placement(box, frame), styles.noTouch]}>
      <Svg width="100%" height="100%" viewBox={toViewBoxAttr(box)}>
        {children}
      </Svg>
    </View>
  );
}

type FloorLayerProps = {
  floor: IsoFloor;
  frame: Box;
  scale: number;
  shown: boolean;
  lit: boolean;
  animate: boolean;
  rise: boolean;
};

function FloorLayer({ floor, frame, scale, shown, lit, animate, rise }: FloorLayerProps) {
  // 1 = standing in place, 0 = lifted and invisible.
  const startHidden = rise && animate;
  const fade = useSharedValue(shown && !startHidden ? 1 : 0);
  const seat = useSharedValue(shown && !startHidden ? 1 : 0);
  const glow = useSharedValue(shown && lit && !startHidden ? 1 : 0);

  const dropFrom = rise ? motion.floorRiseDrop : motion.progressFloorDrop;
  const moveMs = rise ? motion.floorRiseMs : motion.progressFloorMoveMs;
  const fadeMs = rise ? motion.floorRiseMs : motion.progressFloorFadeMs;
  const delayMs = rise ? motion.floorRiseStartMs + floor.index * motion.floorRiseStaggerMs : 0;
  const glowDelayMs = rise ? motion.litStartMs + floor.index * motion.litStaggerMs : 0;

  useEffect(() => {
    const target = shown ? 1 : 0;
    if (!animate) {
      cancelAnimation(fade);
      cancelAnimation(seat);
      fade.set(target);
      seat.set(target);
      return;
    }
    fade.set(withDelay(delayMs, withTiming(target, { duration: fadeMs, easing: standardEasing })));
    seat.set(withDelay(delayMs, withTiming(target, { duration: moveMs, easing: standardEasing })));
  }, [shown, animate, delayMs, fadeMs, moveMs, fade, seat]);

  useEffect(() => {
    const target = shown && lit ? 1 : 0;
    if (!animate) {
      cancelAnimation(glow);
      glow.set(target);
      return;
    }
    glow.set(withDelay(glowDelayMs, withTiming(target, { duration: motion.litFadeMs, easing: standardEasing })));
  }, [shown, lit, animate, glowDelayMs, glow]);

  const floorStyle = useAnimatedStyle(() => ({
    opacity: fade.get(),
    transform: [{ translateY: -(1 - seat.get()) * dropFrom * scale }],
  }));
  const glowStyle = useAnimatedStyle(() => ({ opacity: glow.get() }));

  const viewBox = toViewBoxAttr(floor.bounds);
  const litWindows = floor.windows.filter((window) => window.lit);

  return (
    <Animated.View style={[placement(floor.bounds, frame), styles.noTouch, floorStyle]}>
      <Svg width="100%" height="100%" viewBox={viewBox}>
        <Polygon points={toPointsAttr(floor.front)} fill={colors.facadeFront} stroke={colors.ink} strokeWidth={0.6} />
        <Polygon points={toPointsAttr(floor.side)} fill={colors.facadeSide} stroke={colors.ink} strokeWidth={0.6} />
        <Polygon points={toPointsAttr(floor.roof)} fill={colors.facadeRoof} stroke={colors.ink} strokeWidth={0.6} />
        {floor.windows.map((window, index) => (
          <Polygon key={index} points={toPointsAttr(window.points)} fill={colors.facadeWindow} />
        ))}
      </Svg>
      {litWindows.length > 0 ? (
        <Animated.View style={[StyleSheet.absoluteFill, glowStyle]}>
          <Svg width="100%" height="100%" viewBox={viewBox}>
            {litWindows.map((window, index) => (
              <Polygon key={index} points={toPointsAttr(window.points)} fill={colors.amber} />
            ))}
          </Svg>
        </Animated.View>
      ) : null}
    </Animated.View>
  );
}

type ScanProps = { building: Building; scale: number; animate: boolean };

function ScanPlane({ building, fillOpacity }: { building: Building; fillOpacity: number }) {
  return (
    <Svg width="100%" height="100%" viewBox={toViewBoxAttr(building.footprintBounds)}>
      <Polygon
        points={toPointsAttr(building.footprint)}
        fill={colors.scanFill}
        fillOpacity={fillOpacity}
        stroke={colors.scanLine}
        strokeWidth={1.2}
      />
    </Svg>
  );
}

/**
 * The plane rises from the ground to the roof in `scanCycleMs`, fading in over
 * the first 12 % and out over the last 12 %, then starts again.
 */
function ScanLoop({ building, scale, animate }: ScanProps) {
  /** Position along the travel, eased. */
  const travel = useSharedValue(0);
  /** Plain time through the cycle, for the fade at both ends. */
  const clock = useSharedValue(0);

  useEffect(() => {
    cancelAnimation(travel);
    cancelAnimation(clock);
    travel.set(0);
    clock.set(0);
    if (!animate) return;
    travel.set(
      withDelay(
        motion.scanStartMs,
        withRepeat(withTiming(1, { duration: motion.scanCycleMs, easing: standardEasing }), -1, false)
      )
    );
    clock.set(
      withDelay(
        motion.scanStartMs,
        withRepeat(withTiming(1, { duration: motion.scanCycleMs, easing: linearEasing }), -1, false)
      )
    );
    return () => {
      cancelAnimation(travel);
      cancelAnimation(clock);
    };
  }, [animate, travel, clock]);

  const height = building.height;
  const style = useAnimatedStyle(() => ({
    opacity: interpolate(clock.get(), [0, 0.12, 0.88, 1], [0, 1, 1, 0]),
    transform: [{ translateY: -travel.get() * height * scale }],
  }));

  return (
    <Animated.View style={[placement(building.footprintBounds, building.viewBox), styles.noTouch, style]}>
      <ScanPlane building={building} fillOpacity={opacity.scanFill} />
    </Animated.View>
  );
}

/** The plane stands on the last built floor and follows it as floors arrive. */
function ScanRest({ building, scale, animate, level }: ScanProps & { level: number }) {
  const at = useSharedValue(level);

  useEffect(() => {
    if (!animate) {
      cancelAnimation(at);
      at.set(level);
      return;
    }
    at.set(withTiming(level, { duration: motion.progressPlaneMs, easing: standardEasing }));
  }, [level, animate, at]);

  const floorHeight = building.spec.floorHeight;
  const style = useAnimatedStyle(() => ({
    transform: [{ translateY: -at.get() * floorHeight * scale }],
  }));

  return (
    <Animated.View style={[placement(building.footprintBounds, building.viewBox), styles.noTouch, style]}>
      <ScanPlane building={building} fillOpacity={opacity.scanFillResting} />
    </Animated.View>
  );
}

/** A dimension label centred on a canvas point (`y` is the text baseline). */
function DimensionLabel({ x, y, frame, text }: { x: number; y: number; frame: Box; text: string }) {
  const box: Box = { x: x - 40, y: y - 13, width: 80, height: 18 };
  return (
    <View style={[placement(box, frame), styles.label]}>
      <Txt variant="dimension" color={colors.onInkMuted} numberOfLines={1}>
        {text}
      </Txt>
    </View>
  );
}

const styles = StyleSheet.create({
  canvas: {
    width: '100%',
    // The drawing has its own coordinates: it must not mirror in a
    // right-to-left layout.
    direction: 'ltr',
  },
  noTouch: {
    pointerEvents: 'none',
  },
  label: {
    alignItems: 'center',
    justifyContent: 'center',
    pointerEvents: 'none',
  },
});
