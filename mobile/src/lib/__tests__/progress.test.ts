import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  isPhase,
  phaseIndex,
  PHASES,
  planAfterError,
  planAfterJob,
  POLL_INTERVAL_MS,
  progressModel,
  STEP_LABELS,
} from '../progress';

test('the five server phases map to the five steps of the design, in order', () => {
  assert.deepEqual([...PHASES], ['UNDERSTANDING', 'LAYOUT', 'ROOM_DETAILS', 'REVIEW', 'SAVING']);
  assert.deepEqual(
    PHASES.map((phase) => STEP_LABELS[phase]),
    ['قراءة الوصف', 'توزيع الغرف على الأدوار', 'الجدران والأبواب والنوافذ', 'مراجعة التصميم', 'تجهيز المجسّم']
  );
});

test('the number is finished phases × 20 % and the building follows it', () => {
  const rows = PHASES.map((phase) => {
    const model = progressModel({ state: 'RUNNING', phase });
    return [model.completed, model.percent, model.floors];
  });
  assert.deepEqual(rows, [
    [0, 0, 0],
    [1, 20, 1],
    [2, 40, 2],
    [3, 60, 4],
    [4, 80, 5],
  ]);
});

test('a running job marks earlier steps done, its phase running, the rest waiting', () => {
  const model = progressModel({ state: 'RUNNING', phase: 'ROOM_DETAILS' });
  assert.equal(model.outcome, 'running');
  assert.deepEqual(
    model.steps.map((step) => step.status),
    ['done', 'done', 'now', 'todo', 'todo']
  );
  assert.deepEqual(
    model.steps.map((step) => step.number),
    [1, 2, 3, 4, 5]
  );
  assert.equal(model.fraction, 0.4);
});

test('a finished job is 100 % with every step done and all floors standing', () => {
  const model = progressModel({ state: 'SUCCEEDED', phase: 'SAVING' });
  assert.equal(model.outcome, 'done');
  assert.equal(model.percent, 100);
  assert.equal(model.floors, 6);
  assert.ok(model.steps.every((step) => step.status === 'done'));
  // The state decides, even if the phase field is stale or missing.
  assert.equal(progressModel({ state: 'SUCCEEDED', phase: null }).percent, 100);
});

test('an unknown or missing phase shows nothing the server did not say', () => {
  for (const phase of [null, undefined, '', 'PACKAGING', 'layout']) {
    const model = progressModel({ state: 'RUNNING', phase });
    assert.equal(model.percent, 0);
    assert.equal(model.floors, 0);
    assert.ok(model.steps.every((step) => step.status === 'todo'));
  }
});

test('a stopped job keeps what was finished and runs nothing', () => {
  for (const state of ['FAILED', 'INTERRUPTED', 'CANCELLED', 'SOMETHING_NEW', null, undefined]) {
    const model = progressModel({ state, phase: 'REVIEW' });
    assert.equal(model.outcome, 'failed');
    assert.equal(model.percent, 60);
    assert.deepEqual(
      model.steps.map((step) => step.status),
      ['done', 'done', 'done', 'todo', 'todo']
    );
  }
});

test('the floor count can differ from six', () => {
  assert.equal(progressModel({ state: 'RUNNING', phase: 'REVIEW' }, 10).floors, 6);
  assert.equal(progressModel({ state: 'SUCCEEDED', phase: 'SAVING' }, 3).floors, 3);
});

test('phase helpers', () => {
  assert.equal(isPhase('LAYOUT'), true);
  assert.equal(isPhase('layout'), false);
  assert.equal(isPhase(3), false);
  assert.equal(phaseIndex('UNDERSTANDING'), 0);
  assert.equal(phaseIndex('SAVING'), 4);
  assert.equal(phaseIndex('NOPE'), -1);
});

test('the job is read every four seconds, and only while it runs', () => {
  assert.equal(POLL_INTERVAL_MS, 4000);
  assert.deepEqual(planAfterJob({ state: 'RUNNING' }), { again: true, delayMs: 4000 });
  for (const state of ['SUCCEEDED', 'FAILED', 'INTERRUPTED', 'CANCELLED', null, undefined]) {
    assert.deepEqual(planAfterJob({ state }), { again: false });
  }
});

test('a failed read is tried again unless asking again cannot help', () => {
  assert.deepEqual(planAfterError({ code: 'NETWORK', status: 0 }), { again: true, delayMs: 4000 });
  assert.deepEqual(planAfterError({ code: 'HTTP_502', status: 502 }), { again: true, delayMs: 4000 });
  assert.deepEqual(planAfterError({ code: 'RATE_LIMITED', status: 429, retryAfterSeconds: 30 }), {
    again: true,
    delayMs: 30000,
  });
  assert.deepEqual(planAfterError({ code: 'RATE_LIMITED', status: 429, retryAfterSeconds: 1 }), {
    again: true,
    delayMs: 4000,
  });
  assert.deepEqual(planAfterError({ code: 'AUTH_REQUIRED', status: 401 }), { again: false });
  assert.deepEqual(planAfterError({ code: 'REVISION_NOT_FOUND', status: 404 }), { again: false });
  assert.deepEqual(planAfterError({ code: 'PROJECT_ACCESS_FAILED', status: 403 }), { again: false });
  assert.deepEqual(planAfterError({ code: 'INVALID_ID' }), { again: false });
});
