// Run with: node --test tests/glass-shine.test.mjs   (from the frontend folder; no packages needed)
// The glass's light follows the mouse on computers only (owner chose this glass on 8 Dec 2026). These tests pin where
// the light sits, when the follower may start at all, and that every glass part it knows is styled in globals.css.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { GLASS_PARTS, followsPointer, shineSpot, startGlassShine } from '../src/components/glassShine.js';

const BAR = { left: 100, top: 20, width: 300, height: 56 };

test('the light sits where the mouse is, in the part\'s own pixels', () => {
    assert.deepEqual(shineSpot(BAR, 250, 40), { x: 150, y: 20 });
});

test('the light stays inside the part at its corners and beyond them', () => {
    assert.deepEqual(shineSpot(BAR, 100, 20), { x: 0, y: 0 });
    assert.deepEqual(shineSpot(BAR, 400, 76), { x: 300, y: 56 });
    assert.deepEqual(shineSpot(BAR, 50, 500), { x: 0, y: 56 });
});

test('a part with no size gets no light', () => {
    assert.equal(shineSpot({ left: 0, top: 0, width: 0, height: 40 }, 5, 5), null);
    assert.equal(shineSpot({ left: 0, top: 0, width: 40, height: 0 }, 5, 5), null);
    assert.equal(shineSpot(null, 5, 5), null);
});

// A stand-in window: which media questions are true, and a record of listeners added.
function fakeWindow(trueQueries) {
    const added = [];
    const target = { addEventListener: (type) => added.push(type), removeEventListener() {} };
    return {
        added,
        matchMedia: (q) => ({ matches: trueQueries.includes(q) }),
        requestAnimationFrame: () => 1,
        Element: class {},
        document: { ...target, documentElement: { ...target } },
    };
}
const MOUSE = '(hover: hover) and (pointer: fine)';
const LESS_MOTION = '(prefers-reduced-motion: reduce)';

test('it follows a real mouse', () => {
    assert.equal(followsPointer(fakeWindow([MOUSE])), true);
    const win = fakeWindow([MOUSE]);
    startGlassShine(win);
    assert.deepEqual(win.added, ['pointermove', 'pointerleave']);
});

test('a touch screen gets no listener: the light stays still', () => {
    const win = fakeWindow([]);
    assert.equal(followsPointer(win), false);
    startGlassShine(win);
    assert.deepEqual(win.added, []);
});

test('asking for less motion keeps the light still, even with a mouse', () => {
    const win = fakeWindow([MOUSE, LESS_MOTION]);
    assert.equal(followsPointer(win), false);
    startGlassShine(win);
    assert.deepEqual(win.added, []);
});

test('a browser without matchMedia simply does nothing', () => {
    assert.equal(followsPointer({ requestAnimationFrame: () => 1 }), false);
    assert.equal(followsPointer(undefined), false);
    assert.equal(typeof startGlassShine(undefined), 'function');
});

test('every glass part the follower knows is styled with the moving light in globals.css', () => {
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    const glass = css.slice(css.indexOf('---------- glass (only where the browser can blur)'));
    assert.ok(glass.includes('var(--shine-x'), 'the glass section paints the light at --shine-x');
    for (const part of GLASS_PARTS) assert.ok(glass.includes(part), `${part} is in the glass section`);
});
