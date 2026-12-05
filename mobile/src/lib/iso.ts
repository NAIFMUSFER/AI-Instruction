/**
 * Pure geometry of the isometric building.
 *
 * Ported from the owner's reference screens (Main / Progress / Viewer), which
 * all draw the same building in a 390-unit-wide canvas:
 *
 *   x_screen = cx + (x - y) * 0.866 * s
 *   y_screen = cy + (x + y) * 0.5 * s - z
 *
 * with s = 8 px per metre. The reference rounds 0.866 * 8 to 6.93, and this
 * module uses the same 6.93 and 4 so every coordinate matches it exactly.
 *
 * Axes: `x` runs along the front face (20 m), `y` runs into the page along
 * the side face (so the side face has negative y), `z` is height in canvas
 * units (one floor is 28).
 *
 * No React and no React Native in here: the drawing component and the unit
 * tests both read this file.
 */

export type Point = readonly [x: number, y: number];

export type Box = { x: number; y: number; width: number; height: number };

export type IsoSpec = {
  /** Screen position of the front-left ground corner. */
  originX: number;
  originY: number;
  /** Screen units per metre along the horizontal and vertical screen axes. */
  stepX: number;
  stepY: number;
  /** Footprint in metres. */
  width: number;
  depth: number;
  /** Height of one floor in screen units. */
  floorHeight: number;
  /** Window bands: bottom and top of the glass above the floor's base. */
  windowBottom: number;
  windowTop: number;
  /** Windows of the front face: start positions (m) and width (m). */
  frontWindows: readonly number[];
  frontWindowWidth: number;
  /** Windows of the side face: start positions (m) and width (m). */
  sideWindows: readonly number[];
  sideWindowWidth: number;
  /** Width of the canvas the building is drawn in. */
  canvasWidth: number;
  /** Bottom edge of the canvas. */
  canvasBottom: number;
  /** Empty space kept above the roof. */
  canvasTopPadding: number;
  /** The ground shadow. */
  shadow: { cx: number; cy: number; rx: number; ry: number };
};

/** The building of the reference screens. */
export const REFERENCE_SPEC: IsoSpec = {
  originX: 77,
  originY: 246,
  stepX: 6.93,
  stepY: 4,
  width: 20,
  depth: 14,
  floorHeight: 28,
  windowBottom: 8,
  windowTop: 20,
  frontWindows: [2.5, 7, 11.5, 16],
  frontWindowWidth: 2.4,
  sideWindows: [2, 6.2, 10.4],
  sideWindowWidth: 2.2,
  canvasWidth: 390,
  canvasBottom: 360,
  canvasTopPadding: 2,
  shadow: { cx: 196, cy: 300, rx: 150, ry: 34 },
};

/** Number of floors of the building in the reference screens. */
export const REFERENCE_FLOORS = 6;

export type IsoWindow = {
  face: 'front' | 'side';
  points: readonly Point[];
  /** Whether this window is one of the lit (amber) ones. */
  lit: boolean;
};

export type IsoFloor = {
  /** 0 is the ground floor. */
  index: number;
  /** Base and top of the floor in screen units above the ground. */
  zBase: number;
  zTop: number;
  front: readonly Point[];
  side: readonly Point[];
  roof: readonly Point[];
  windows: readonly IsoWindow[];
  /** Smallest box holding everything this floor draws. */
  bounds: Box;
};

export type IsoBuilding = {
  spec: IsoSpec;
  floors: readonly IsoFloor[];
  /** The footprint outline at ground level; also the scan plane at rest. */
  footprint: readonly Point[];
  footprintBounds: Box;
  /** How far the scan plane travels from the ground to the roof. */
  height: number;
  /** The canvas: `viewBox` of the drawing. */
  viewBox: Box;
  shadow: IsoSpec['shadow'];
  shadowBounds: Box;
};

/** Rounds to one decimal the way the reference does (`toFixed(1)`). */
function round1(value: number): number {
  return Number(value.toFixed(1));
}

/** Projects a model point (metres, metres, screen-unit height) to the canvas. */
export function project(x: number, y: number, z: number, spec: IsoSpec = REFERENCE_SPEC): Point {
  return [
    round1(spec.originX + (x - y) * spec.stepX),
    round1(spec.originY + (x + y) * spec.stepY - z),
  ];
}

/** Point on the front face: `x` metres from the left corner, `z` above ground. */
export function frontPoint(x: number, z: number, spec: IsoSpec = REFERENCE_SPEC): Point {
  return project(x, 0, z, spec);
}

/** Point on the side face: `u` metres back from the front-right corner. */
export function sidePoint(u: number, z: number, spec: IsoSpec = REFERENCE_SPEC): Point {
  const [cornerX, cornerY] = project(spec.width, 0, 0, spec);
  return [round1(cornerX + u * spec.stepX), round1(cornerY - u * spec.stepY - z)];
}

/** The four corners of the footprint lifted to height `z`: back, right, front, left. */
export function planeAt(z: number, spec: IsoSpec = REFERENCE_SPEC): readonly Point[] {
  return [
    project(0, -spec.depth, z, spec),
    sidePoint(spec.depth, z, spec),
    frontPoint(spec.width, z, spec),
    frontPoint(0, z, spec),
  ];
}

/** Whether window `i` of the front face on floor `k` is lit (reference rule). */
export function isFrontWindowLit(floor: number, index: number): boolean {
  return (floor * 3 + index) % 5 === 1;
}

/** Whether window `i` of the side face on floor `k` is lit (reference rule). */
export function isSideWindowLit(floor: number, index: number): boolean {
  return (floor * 2 + index) % 4 === 2;
}

export function boundsOf(points: readonly Point[], padding = 0): Box {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const [x, y] of points) {
    if (x < minX) minX = x;
    if (y < minY) minY = y;
    if (x > maxX) maxX = x;
    if (y > maxY) maxY = y;
  }
  return {
    x: minX - padding,
    y: minY - padding,
    width: maxX - minX + padding * 2,
    height: maxY - minY + padding * 2,
  };
}

function buildFloor(index: number, spec: IsoSpec): IsoFloor {
  const zBase = spec.floorHeight * index;
  const zTop = zBase + spec.floorHeight;
  const front: Point[] = [
    frontPoint(0, zBase, spec),
    frontPoint(spec.width, zBase, spec),
    frontPoint(spec.width, zTop, spec),
    frontPoint(0, zTop, spec),
  ];
  const side: Point[] = [
    sidePoint(0, zBase, spec),
    sidePoint(spec.depth, zBase, spec),
    sidePoint(spec.depth, zTop, spec),
    sidePoint(0, zTop, spec),
  ];
  const roof = planeAt(zTop, spec);
  const low = zBase + spec.windowBottom;
  const high = zBase + spec.windowTop;
  const windows: IsoWindow[] = [];
  spec.frontWindows.forEach((x, i) => {
    windows.push({
      face: 'front',
      lit: isFrontWindowLit(index, i),
      points: [
        frontPoint(x, low, spec),
        frontPoint(x + spec.frontWindowWidth, low, spec),
        frontPoint(x + spec.frontWindowWidth, high, spec),
        frontPoint(x, high, spec),
      ],
    });
  });
  spec.sideWindows.forEach((u, i) => {
    windows.push({
      face: 'side',
      lit: isSideWindowLit(index, i),
      points: [
        sidePoint(u, low, spec),
        sidePoint(u + spec.sideWindowWidth, low, spec),
        sidePoint(u + spec.sideWindowWidth, high, spec),
        sidePoint(u, high, spec),
      ],
    });
  });
  return {
    index,
    zBase,
    zTop,
    front,
    side,
    roof,
    windows,
    // One unit of padding keeps the 0.6 outline inside the layer.
    bounds: boundsOf([...front, ...side, ...roof], 1),
  };
}

/**
 * Everything needed to draw a building of `floorCount` floors.
 * `floorCount` is clamped to 1..40 and truncated to a whole number.
 */
export function buildBuilding(
  floorCount: number = REFERENCE_FLOORS,
  spec: IsoSpec = REFERENCE_SPEC
): IsoBuilding {
  const count = Math.min(40, Math.max(1, Math.trunc(Number.isFinite(floorCount) ? floorCount : 1)));
  const floors: IsoFloor[] = [];
  for (let index = 0; index < count; index += 1) floors.push(buildFloor(index, spec));
  const height = spec.floorHeight * count;
  const footprint = planeAt(0, spec);
  const roofTop = project(0, -spec.depth, height, spec)[1];
  const top = roofTop - spec.canvasTopPadding;
  const { shadow } = spec;
  return {
    spec,
    floors,
    footprint,
    footprintBounds: boundsOf(footprint, 1),
    height,
    viewBox: { x: 0, y: top, width: spec.canvasWidth, height: spec.canvasBottom - top },
    shadow,
    shadowBounds: {
      x: shadow.cx - shadow.rx,
      y: shadow.cy - shadow.ry,
      width: shadow.rx * 2,
      height: shadow.ry * 2,
    },
  };
}

/** Formats a number for an SVG attribute: one decimal, no trailing ".0". */
function attr(value: number): string {
  return String(round1(value));
}

/** SVG `points` attribute for a polygon: "77,246 215.6,326 ...". */
export function toPointsAttr(points: readonly Point[]): string {
  return points.map(([x, y]) => `${attr(x)},${attr(y)}`).join(' ');
}

/** SVG `viewBox` attribute for a box. */
export function toViewBoxAttr(box: Box): string {
  return `${attr(box.x)} ${attr(box.y)} ${attr(box.width)} ${attr(box.height)}`;
}

/**
 * Where a box sits inside a frame, as percentages of the frame. The drawing
 * places each layer with these, so it scales to any screen width without
 * measuring anything.
 */
export function placeInside(box: Box, frame: Box): { left: number; top: number; width: number; height: number } {
  return {
    left: ((box.x - frame.x) / frame.width) * 100,
    top: ((box.y - frame.y) / frame.height) * 100,
    width: (box.width / frame.width) * 100,
    height: (box.height / frame.height) * 100,
  };
}

/**
 * How many floors stand when `fraction` (0..1) of the work is done: the
 * reference rule, `round(fraction * floors)`.
 */
export function floorsBuilt(fraction: number, floorCount: number = REFERENCE_FLOORS): number {
  if (!Number.isFinite(fraction)) return 0;
  const clamped = Math.min(1, Math.max(0, fraction));
  return Math.round(clamped * floorCount);
}
