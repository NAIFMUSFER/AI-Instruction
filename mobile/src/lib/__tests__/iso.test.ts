import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  boundsOf,
  buildBuilding,
  floorsBuilt,
  frontPoint,
  placeInside,
  planeAt,
  project,
  REFERENCE_FLOORS,
  sidePoint,
  toPointsAttr,
  toViewBoxAttr,
} from '../iso';

/**
 * The reference screen's own drawing code (Main.dc.html, `floors()`), kept
 * here word for word so the port is checked against it for every floor.
 */
function referenceFloors() {
  const out = [];
  const pa = (x: number, z: number) => (77 + x * 6.93).toFixed(1) + ',' + (246 + x * 4 - z).toFixed(1);
  const pb = (u: number, z: number) => (215.6 + u * 6.93).toFixed(1) + ',' + (326 - u * 4 - z).toFixed(1);
  for (let k = 0; k < 6; k++) {
    const zb = 28 * k;
    const zt = zb + 28;
    const wins: { pts: string; lit: boolean }[] = [];
    [2.5, 7, 11.5, 16].forEach((x, i) =>
      wins.push({
        pts: [pa(x, zb + 8), pa(x + 2.4, zb + 8), pa(x + 2.4, zb + 20), pa(x, zb + 20)].join(' '),
        lit: (k * 3 + i) % 5 === 1,
      })
    );
    [2, 6.2, 10.4].forEach((u, i) =>
      wins.push({
        pts: [pb(u, zb + 8), pb(u + 2.2, zb + 8), pb(u + 2.2, zb + 20), pb(u, zb + 20)].join(' '),
        lit: (k * 2 + i) % 4 === 2,
      })
    );
    out.push({
      A: `77,${246 - zb} 215.6,${326 - zb} 215.6,${326 - zt} 77,${246 - zt}`,
      B: `215.6,${326 - zb} 312.6,${270 - zb} 312.6,${270 - zt} 215.6,${326 - zt}`,
      T: `174,${190 - zt} 312.6,${270 - zt} 215.6,${326 - zt} 77,${246 - zt}`,
      wins,
    });
  }
  return out;
}

/** "94.3,248.0 111.0,257.6" and "94.3,248 111,257.6" are the same points. */
function parsePoints(text: string): number[][] {
  return text.split(' ').map((pair) => pair.split(',').map(Number));
}

test('the ground floor matches the numbers written in the reference', () => {
  const [ground] = buildBuilding(6).floors;
  assert.equal(toPointsAttr(ground.front), '77,246 215.6,326 215.6,298 77,218');
  assert.equal(toPointsAttr(ground.side), '215.6,326 312.6,270 312.6,242 215.6,298');
  assert.equal(toPointsAttr(ground.roof), '174,162 312.6,242 215.6,298 77,218');
  assert.equal(toPointsAttr(ground.windows[0].points), '94.3,248 111,257.6 111,245.6 94.3,236');
  assert.equal(toPointsAttr(ground.windows[4].points), '229.5,310 244.7,301.2 244.7,289.2 229.5,298');
});

test('the top floor matches the numbers written in the reference', () => {
  const top = buildBuilding(6).floors[5];
  assert.equal(toPointsAttr(top.front), '77,106 215.6,186 215.6,158 77,78');
  assert.equal(toPointsAttr(top.side), '215.6,186 312.6,130 312.6,102 215.6,158');
  assert.equal(toPointsAttr(top.roof), '174,22 312.6,102 215.6,158 77,78');
  assert.equal(toPointsAttr(top.windows[6].points), '287.7,136.4 302.9,127.6 302.9,115.6 287.7,124.4');
});

test('every face and window of all six floors equals the reference drawing code', () => {
  const reference = referenceFloors();
  const { floors } = buildBuilding(6);
  assert.equal(floors.length, reference.length);
  floors.forEach((floor, k) => {
    assert.deepEqual(parsePoints(toPointsAttr(floor.front)), parsePoints(reference[k].A), `front of floor ${k}`);
    assert.deepEqual(parsePoints(toPointsAttr(floor.side)), parsePoints(reference[k].B), `side of floor ${k}`);
    assert.deepEqual(parsePoints(toPointsAttr(floor.roof)), parsePoints(reference[k].T), `roof of floor ${k}`);
    assert.equal(floor.windows.length, 7);
    floor.windows.forEach((window, i) => {
      assert.deepEqual(
        parsePoints(toPointsAttr(window.points)),
        parsePoints(reference[k].wins[i].pts),
        `window ${i} of floor ${k}`
      );
      assert.equal(window.lit, reference[k].wins[i].lit, `lit flag of window ${i}, floor ${k}`);
    });
  });
});

test('the lit windows are the reference pattern', () => {
  const pattern = buildBuilding(6).floors.map((floor) => floor.windows.map((w) => (w.lit ? 1 : 0)).join(''));
  assert.deepEqual(pattern, ['0100001', '0001100', '1000001', '0010100', '0000001', '0100100']);
});

test('windows are four on the front face and three on the side face', () => {
  const [ground] = buildBuilding(6).floors;
  assert.deepEqual(
    ground.windows.map((w) => w.face),
    ['front', 'front', 'front', 'front', 'side', 'side', 'side']
  );
});

test('the footprint, scan travel, canvas and shadow are the reference values', () => {
  const building = buildBuilding(6);
  assert.equal(toPointsAttr(building.footprint), '174,190 312.6,270 215.6,326 77,246');
  assert.equal(building.height, 168);
  assert.equal(toViewBoxAttr(building.viewBox), '0 20 390 340');
  assert.deepEqual(building.shadow, { cx: 196, cy: 300, rx: 150, ry: 34 });
  assert.deepEqual(building.shadowBounds, { x: 46, y: 266, width: 300, height: 68 });
  assert.equal(REFERENCE_FLOORS, 6);
});

test('the projection follows x = cx + (x - y)·0.866·s, y = cy + (x + y)·0.5·s - z', () => {
  assert.deepEqual(project(0, 0, 0), [77, 246]);
  assert.deepEqual(project(20, 0, 0), [215.6, 326]);
  assert.deepEqual(project(20, -14, 0), [312.6, 270]);
  assert.deepEqual(project(0, -14, 0), [174, 190]);
  assert.deepEqual(project(0, 0, 28), [77, 218]);
  assert.deepEqual(frontPoint(20, 0), sidePoint(0, 0));
  assert.deepEqual(planeAt(168), [
    [174, 22],
    [312.6, 102],
    [215.6, 158],
    [77, 78],
  ]);
});

test('each floor sits exactly one floor height above the one below', () => {
  const { floors } = buildBuilding(6);
  for (let k = 1; k < floors.length; k += 1) {
    floors[k].front.forEach(([x, y], i) => {
      assert.equal(x, floors[k - 1].front[i][0]);
      assert.equal(y, floors[k - 1].front[i][1] - 28);
    });
    assert.equal(floors[k].zBase, floors[k - 1].zTop);
  }
});

test('floor bounds hold every point of the floor with room for the outline', () => {
  for (const floor of buildBuilding(6).floors) {
    const { x, y, width, height } = floor.bounds;
    const all = [...floor.front, ...floor.side, ...floor.roof, ...floor.windows.flatMap((w) => w.points)];
    for (const [px, py] of all) {
      assert.ok(px >= x + 1 && px <= x + width - 1, `x ${px} inside floor ${floor.index}`);
      assert.ok(py >= y + 1 && py <= y + height - 1, `y ${py} inside floor ${floor.index}`);
    }
  }
  const ground = buildBuilding(6).floors[0].bounds;
  assert.equal(ground.x, 76);
  assert.equal(ground.y, 161);
  assert.ok(Math.abs(ground.width - 237.6) < 1e-9);
  assert.equal(ground.height, 166);
});

test('other floor counts grow the canvas upward and keep the ground in place', () => {
  const three = buildBuilding(3);
  assert.equal(three.floors.length, 3);
  assert.equal(three.height, 84);
  assert.equal(toViewBoxAttr(three.viewBox), '0 104 390 256');
  const eight = buildBuilding(8);
  assert.equal(eight.height, 224);
  assert.equal(toViewBoxAttr(eight.viewBox), '0 -36 390 396');
  assert.deepEqual(eight.floors[0].front, buildBuilding(6).floors[0].front);
});

test('the floor count is clamped to a whole number between 1 and 40', () => {
  assert.equal(buildBuilding(0).floors.length, 1);
  assert.equal(buildBuilding(-4).floors.length, 1);
  assert.equal(buildBuilding(2.9).floors.length, 2);
  assert.equal(buildBuilding(Number.NaN).floors.length, 1);
  assert.equal(buildBuilding(500).floors.length, 40);
  assert.equal(buildBuilding().floors.length, 6);
});

test('placeInside gives percentages of the canvas', () => {
  const building = buildBuilding(6);
  assert.deepEqual(placeInside({ x: 0, y: 20, width: 390, height: 340 }, building.viewBox), {
    left: 0,
    top: 0,
    width: 100,
    height: 100,
  });
  const placed = placeInside({ x: 195, y: 190, width: 39, height: 34 }, building.viewBox);
  assert.equal(placed.left, 50);
  assert.equal(placed.top, 50);
  assert.equal(placed.width, 10);
  assert.equal(placed.height, 10);
});

test('boundsOf pads on every side', () => {
  assert.deepEqual(
    boundsOf(
      [
        [10, 20],
        [30, 5],
      ],
      2
    ),
    { x: 8, y: 3, width: 24, height: 19 }
  );
});

test('floorsBuilt is the reference rule round(fraction × floors)', () => {
  assert.deepEqual(
    [0, 0.2, 0.4, 0.6, 0.8, 1].map((fraction) => floorsBuilt(fraction, 6)),
    [0, 1, 2, 4, 5, 6]
  );
  assert.equal(floorsBuilt(-1, 6), 0);
  assert.equal(floorsBuilt(7, 6), 6);
  assert.equal(floorsBuilt(Number.NaN, 6), 0);
});
