// Run with: node --test tests/page-change.test.mjs   (from the frontend folder; no packages needed)
// Smooth page changes and page-shaped loading outlines (owner approved 8 Dec 2026). These tests pin when a sidebar
// click fades, that the fade never holds the screen longer than MAX_WAIT_MS, which outline each page gets, and the
// style rules that keep the top bar's glass working.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { MAX_WAIT_MS, createPageChanger, hrefKey, pageKey, shouldFade } from '../src/components/pageTransition.js';
import { OUTLINES, PAGE_OUTLINES, outlineFor } from '../src/lib/placeholders.js';
import { NAV, pagesOf } from '../src/lib/routes.mjs';

const CLICK = { button: 0, defaultPrevented: false, metaKey: false, ctrlKey: false, shiftKey: false, altKey: false };
const click = (extra = {}) => ({ ...CLICK, preventDefault() { this.defaultPrevented = true; }, ...extra });

// A stand-in window with a fake clock (timers run only when the test says so) and a browser fade that runs the update
// at once. `fades` records each fade: its update's promise and whether the browser was told it finished.
function fakeWindow({ fades = true, reduced = false } = {}) {
    const timers = new Map();
    let nextId = 1;
    const classes = new Set();
    const win = {
        classes, fades: [],
        matchMedia: (q) => ({ matches: reduced && q === '(prefers-reduced-motion: reduce)' }),
        setTimeout: (fn, ms) => { const id = nextId++; timers.set(id, { fn, ms }); return id; },
        clearTimeout: (id) => timers.delete(id),
        runTimers: () => { for (const [id, t] of [...timers]) { timers.delete(id); t.fn(); } },
        runFirstTimer: () => { const [id, t] = [...timers][0]; timers.delete(id); t.fn(); },
        timerDelays: () => [...timers.values()].map((t) => t.ms),
        document: {
            documentElement: { classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c) } },
        },
    };
    if (fades) {
        win.document.startViewTransition = (update) => {
            const done = update();
            const fade = { done, settled: false };
            done.then(() => { fade.settled = true; });
            win.fades.push(fade);
            return { finished: done.then(() => {}) };
        };
    }
    return win;
}
const settle = async () => { for (let i = 0; i < 5; i += 1) await Promise.resolve(); };

test('a plain click may fade; a click for a new tab or window, or not the main button, never does', () => {
    assert.equal(shouldFade(fakeWindow(), CLICK), true);
    for (const key of ['metaKey', 'ctrlKey', 'shiftKey', 'altKey']) assert.equal(shouldFade(fakeWindow(), { ...CLICK, [key]: true }), false, key);
    assert.equal(shouldFade(fakeWindow(), { ...CLICK, button: 1 }), false);
    assert.equal(shouldFade(fakeWindow(), { ...CLICK, defaultPrevented: true }), false);
});

test('without the browser feature, or when less motion is asked for, the link works as before', () => {
    assert.equal(shouldFade(fakeWindow({ fades: false }), CLICK), false);
    assert.equal(shouldFade(fakeWindow({ reduced: true }), CLICK), false);
    assert.equal(shouldFade(undefined, CLICK), false);
});

test('a link and the page on screen compare the same whatever the slashes and question marks', () => {
    assert.equal(hrefKey('/cro?tab=landing'), pageKey('/cro/', 'tab=landing'));
    assert.equal(hrefKey('/'), pageKey('/', ''));
    assert.notEqual(hrefKey('/cro'), pageKey('/cro', 'tab=landing'));
});

test('a fading click moves to the page and ends when that page arrives, taking the names off', async () => {
    const win = fakeWindow();
    const went = [];
    const pages = createPageChanger(win, (href) => went.push(href));
    pages.arrived('/cro', 'tab=overview');
    const event = click();
    pages.onLinkClick(event, '/ads');
    assert.equal(event.defaultPrevented, true, 'the fade takes the click over from the link');
    assert.deepEqual(went, ['/ads']);
    assert.ok(win.classes.has('page-changing'));
    pages.arrived('/cro', 'tab=overview');          // the old page re-rendering is not the new page
    await settle();
    assert.equal(win.fades[0].settled, false);
    pages.arrived('/ads', '');
    await settle();
    assert.equal(win.fades[0].settled, true);
    assert.equal(win.classes.has('page-changing'), false, 'the names come off once the fade is over');
});

test('the page already open never fades, even in the demo build with its base path and trailing slash', () => {
    const win = fakeWindow();
    const pages = createPageChanger(win, () => assert.fail('the link moves by itself'));
    pages.arrived('/cro/', 'tab=overview');         // the app's own address (usePathname has no base path)
    const event = click();
    pages.onLinkClick(event, '/cro?tab=overview');
    assert.equal(event.defaultPrevented, false);
    assert.equal(win.fades.length, 0);
});

test('a slow page never holds the screen longer than the limit, and the names still come off', async () => {
    const win = fakeWindow();
    const pages = createPageChanger(win, () => {});
    pages.onLinkClick(click(), '/ads');
    assert.deepEqual(win.timerDelays(), [MAX_WAIT_MS]);
    assert.ok(MAX_WAIT_MS <= 600, 'at most 0.6 s');
    win.runTimers();                                // the page never arrived: the limit ends the fade
    await settle();
    assert.equal(win.fades[0].settled, true);
    assert.equal(win.classes.has('page-changing'), false);
    pages.arrived('/ads', '');                      // arriving later changes nothing
});

test('a second click during a fade takes over: one arrival ends it, and the names stay until it is over', async () => {
    const win = fakeWindow();
    const went = [];
    const pages = createPageChanger(win, (href) => went.push(href));
    pages.onLinkClick(click(), '/ads');
    pages.onLinkClick(click(), '/shipping');
    win.runFirstTimer();                            // the first fade's limit runs out while the second still waits
    await settle();
    assert.ok(win.classes.has('page-changing'), 'the first fade ending does not take the names off the second');
    pages.arrived('/ads', '');                      // the first page arriving does not end the second fade
    await settle();
    pages.arrived('/shipping', '');
    await settle();
    assert.equal(win.fades[1].settled, true);
    assert.equal(win.classes.has('page-changing'), false);
    assert.deepEqual(went, ['/ads', '/shipping']);
});

test('a click that should not fade is left to the link', () => {
    const win = fakeWindow();
    const pages = createPageChanger(win, () => assert.fail('the link moves by itself'));
    pages.onLinkClick(click({ metaKey: true, preventDefault: () => assert.fail('not taken over') }), '/ads');
    assert.equal(win.fades.length, 0);
});

test('on the server (no window) the changer never fades and still hears pages arrive', () => {
    const pages = createPageChanger(undefined, () => assert.fail('the link moves by itself'));
    pages.arrived('/', '');
    pages.onLinkClick(click(), '/ads');
});

test('each page gets the outline of its own shape', () => {
    assert.equal(outlineFor('/'), 'home');
    assert.equal(outlineFor('/cro'), 'overview');
    assert.equal(outlineFor('/cro', 'overview'), 'overview');
    assert.equal(outlineFor('/shipping', 'shipments'), 'list');
    assert.equal(outlineFor('/ads', 'campaigns'), 'list');
    assert.equal(outlineFor('/articles/'), 'list', 'a trailing slash is the same page');
});

test('a page or tab without an entry, or an article under a list, gets the general outline', () => {
    assert.equal(outlineFor('/settings/integrations'), 'general');
    assert.equal(outlineFor('/cro', 'alarms'), 'general');
    assert.equal(outlineFor('/articles/123'), 'general');
});

test('every outline named in the table exists, and every sidebar page gets one', () => {
    for (const e of PAGE_OUTLINES) assert.ok(OUTLINES.includes(e.outline), `${e.path} names a real outline`);
    for (const m of NAV) for (const i of [m, ...pagesOf(m.items), ...(m.groups ?? []).flatMap((g) => g.items), ...(m.advanced ?? [])]) {
        if (!i.to) continue;
        assert.ok(OUTLINES.includes(outlineFor(i.to, i.tab ?? '')), `${i.to} ${i.tab ?? ''}`);
    }
});

const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const fade = css.slice(css.indexOf('---------- page changes fade'));

test('the top bar and sidebar are named only while a page changes, so the top bar keeps its glass', () => {
    assert.match(fade, /\.page-changing \.topbar \{ view-transition-name: topbar; \}/);
    assert.match(fade, /\.page-changing \.sidebar:not\(\.open\) \{ view-transition-name: sidebar; \}/);
    const named = css.match(/[^\n}]*\{[^}]*view-transition-name[^}]*\}/g);
    for (const rule of named) assert.match(rule, /\.page-changing/, `named only while changing: ${rule.trim()}`);
});

test('the fade is off for anyone who asks for less motion', () => {
    assert.match(fade, /@media \(prefers-reduced-motion: reduce\) \{\n {2}::view-transition-old\(root\), ::view-transition-new\(root\) \{ animation: none; \}/);
});

test('a fading outline ends invisible and lets clicks through', () => {
    assert.match(css, /\.load-gate-placeholder\.leaving \{[^}]*pointer-events: none;[^}]*animation: outline-out [^}]*forwards; \}/);
    assert.match(css, /@keyframes outline-out \{ to \{ opacity: 0; \} \}/);
});
