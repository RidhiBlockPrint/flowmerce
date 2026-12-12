// Run with: node --test tests/ambient.test.mjs   (from the frontend folder; no packages needed)
// The moving background draws 30 times a second at most, whatever the screen's refresh rate (8 Dec 2026), so it never
// competes with scrolling for the screen's time.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { dueForDraw } from '../src/components/ambient.worker.js';

test('the first frame always draws', () => {
    assert.equal(dueForDraw(16, 0), true);
});

test('the next frame of a 60 Hz screen (16.7 ms later) is skipped', () => {
    assert.equal(dueForDraw(1016.7, 1000), false);
});

test('two 60 Hz frames later (33.3 ms) it draws again', () => {
    assert.equal(dueForDraw(1033.4, 1000), true);
});

test('on a 120 Hz screen only every fourth frame draws', () => {
    const frames = Array.from({ length: 12 }, (_, i) => 1000 + (i + 1) * (1000 / 120));
    let last = 1000;
    const drawn = frames.filter((t) => (dueForDraw(t, last) ? (last = t, true) : false));
    assert.equal(drawn.length, 3);
});
