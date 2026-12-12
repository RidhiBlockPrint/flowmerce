// Run with: node --test tests/apple-motion.test.mjs   (from the frontend folder; no packages needed)
// The Apple motion set (owner approved parts A-F on 8 Dec 2026): when the phone's top bar tucks away, when charts wait
// for their card, and the style rules that keep the page safe (one set of motion settings, nothing left hidden).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { MIN_STEP, TUCK_AFTER, nextTuck, startTopbarTuck } from '../src/components/topbarTuck.js';
import { addsElements, canWatch, startChartsInView } from '../src/components/chartsInView.js';

const SHOWN = { tucked: false, anchor: 200 };
const TUCKED = { tucked: true, anchor: 400 };

test('reading down the page tucks the bar away', () => {
    assert.deepEqual(nextTuck(SHOWN, 200 + MIN_STEP), { tucked: true, anchor: 200 + MIN_STEP });
});

test('the first scroll up brings the bar back', () => {
    assert.deepEqual(nextTuck(TUCKED, 400 - MIN_STEP), { tucked: false, anchor: 400 - MIN_STEP });
});

test('near the top of the page the bar always shows, even while scrolling down', () => {
    assert.deepEqual(nextTuck({ tucked: false, anchor: 0 }, TUCK_AFTER), { tucked: false, anchor: TUCK_AFTER });
    assert.equal(nextTuck(TUCKED, 0).tucked, false);
    assert.equal(nextTuck({ tucked: false, anchor: 0 }, TUCK_AFTER + 1).tucked, true);
});

test('a movement smaller than a few pixels changes nothing and keeps the anchor', () => {
    assert.equal(nextTuck(SHOWN, 200 + MIN_STEP - 1), SHOWN);
    assert.equal(nextTuck(TUCKED, 400 - MIN_STEP + 1), TUCKED);
});

test('a slow scroll made of tiny steps still tucks once the steps add up', () => {
    let state = SHOWN;
    for (let y = 201; y <= 200 + MIN_STEP; y += 1) state = nextTuck(state, y);
    assert.equal(state.tucked, true);
});

// A stand-in window: which media questions are true, and a record of what was started.
function fakeWindow({ reduced = false, observers = true } = {}) {
    const added = [];
    const classes = new Set();
    return {
        added, classes,
        scrollY: 0,
        addEventListener: (type) => added.push(type),
        removeEventListener() {},
        requestAnimationFrame: () => 1,
        matchMedia: (q) => ({ matches: reduced && q === '(prefers-reduced-motion: reduce)' }),
        IntersectionObserver: observers ? class { observe() {} unobserve() {} disconnect() {} } : undefined,
        MutationObserver: observers ? class { observe() {} disconnect() {} } : undefined,
        document: {
            body: {},
            querySelector: () => null,
            querySelectorAll: () => [],
            documentElement: { classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c) } },
        },
    };
}

test('the top bar listens to scrolling with one listener, and stops cleanly', () => {
    const win = fakeWindow();
    const stop = startTopbarTuck(win);
    assert.deepEqual(win.added, ['scroll']);
    assert.doesNotThrow(stop);
    assert.equal(typeof startTopbarTuck(undefined), 'function');
});

test('charts wait for their card only where the browser can watch, and stop waiting when stopped', () => {
    const win = fakeWindow();
    assert.equal(canWatch(win), true);
    const stop = startChartsInView(win);
    assert.ok(win.classes.has('charts-wait'));
    stop();
    assert.equal(win.classes.has('charts-wait'), false, 'stopping lets every chart draw');
});

test('asking for less motion, or a browser without observers, never makes charts wait', () => {
    for (const win of [fakeWindow({ reduced: true }), fakeWindow({ observers: false })]) {
        assert.equal(canWatch(win), false);
        startChartsInView(win);
        assert.equal(win.classes.has('charts-wait'), false);
    }
    assert.equal(canWatch(undefined), false);
});

test('only added elements send it looking for new cards; figures counting up do not', () => {
    const element = { nodeType: 1 }, text = { nodeType: 3 };
    assert.equal(addsElements([{ addedNodes: [text] }, { addedNodes: [] }]), false);
    assert.equal(addsElements([{ addedNodes: [text, element] }]), true);
    assert.equal(addsElements([]), false);
});

const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const apple = css.slice(css.indexOf('Apple motion (owner approved parts A-F'));

test('motion uses the named settings: no typed-in curve is left except the chip pop springs', () => {
    for (const name of ['--ease-standard', '--ease-arrive', '--ease-move', '--dur-quick', '--dur-step', '--dur-draw'])
        assert.match(css, new RegExp(`${name}:`), `${name} is defined`);
    const typed = css.match(/cubic-bezier\([^)]*\)/g).filter((c) => !c.endsWith('1.3)'));
    assert.equal(typed.length, 4, 'only the four named curves (standard, arrive, move, settle) remain');
    assert.equal(css.includes('cubic-bezier(0.2, 0.7, 0.2, 1)'), false, 'the old typed-in curve is gone');
});

test('cards only rise on scroll where the browser can, and never for someone who asked for less motion', () => {
    const reveal = apple.slice(apple.indexOf('@supports (animation-timeline: view())'), apple.indexOf('/* C.'));
    assert.match(reveal, /@media \(prefers-reduced-motion: no-preference\)/);
    assert.match(reveal, /animation-range: entry 0% entry 96px/, 'the rise is over 96px onto the screen');
});

test('the rise ends at a fixed place, so a card held by it never picks up the hover lift', () => {
    assert.match(css, /@keyframes reveal \{ from \{ opacity: 0; transform: translateY\(24px\); \} to \{ opacity: 1; transform: none; \} \}/);
});

test('cards that already rose on open keep "both" and win over the general rule; others use "backwards"', () => {
    const general = apple.indexOf('.main :is(.card, .kpi):not(:is(.card, .kpi) *) {\n      animation: reveal linear backwards;');
    const kept = apple.indexOf('.main :is(.grid > .card, .kpis > .kpi, .stat-row > .stat, .ov-minis > *, .ov-hero > .card, .journey-step) {\n      animation: reveal linear both;');
    assert.ok(general > 0, 'the general rule uses backwards');
    assert.ok(kept > general, 'the "both" rule comes after the general one, so it wins');
});

test('rows that scroll inside their own box (Calendar agenda, .stagger) keep their old entrance, never the scroll rise', () => {
    const reveal = apple.slice(apple.indexOf('@supports (animation-timeline: view())'), apple.indexOf('/* C.'));
    assert.equal(reveal.includes('.stagger'), false);
});

test('a dialog\'s dimming layer is never blurred: the dialog inside it keeps its own glass', () => {
    assert.equal(/\.overlay[^{]*\{[^}]*backdrop-filter: blur/.test(apple), false);
    assert.match(apple, /\.drawer-overlay \{ -webkit-backdrop-filter: blur\(6px\); backdrop-filter: blur\(6px\); \}/);
});

test('charts are paused only while the page carries the gate and their card is unseen', () => {
    assert.match(apple, /\.charts-wait :is\(\.card, \.kpi\):not\(\[data-seen\]\)[^{]*\{ animation-play-state: paused; \}/);
});

test('the top bar tucks on phones only, and never while something in it has focus', () => {
    assert.match(apple, /@media \(max-width: 640px\) \{\n {2}\.topbar \{ transition[^}]*\}\n {2}\.topbar\.tucked:not\(:focus-within\)/);
});
