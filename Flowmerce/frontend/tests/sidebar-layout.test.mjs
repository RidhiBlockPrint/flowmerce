// Run with: node --test tests/sidebar-layout.test.mjs   (from the frontend folder; no packages needed)
// The sidebar (owner's request, 30 Dec 2026): the logo and the Settings/account part stay put, only the menu between
// them scrolls, and the cross shows only where it has a menu to close (tablets and phones). Read from the source, so
// these pin the rules, not the pixels.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const css = read('../src/app/globals.css').replace(/\/\*[\s\S]*?\*\//g, '');
const shell = read('../src/components/Shell.jsx');
/** Every rule written for exactly this selector, as its declarations, in file order. */
const rulesOf = (selector) => [...css.matchAll(/(?<=^|[{}])\s*([^{}]+?)\s*\{([^{}]*)\}/g)].filter((m) => m[1] === selector).map((m) => m[2]);

test('the sidebar itself never scrolls; its menu does', () => {
    const own = rulesOf('.sidebar');
    assert.ok(own.length, 'the sidebar has rules');
    assert.doesNotMatch(own.join(';'), /overflow(-y)?:\s*(auto|scroll)/);
    const menu = rulesOf('.sidebar > nav').join(';');
    assert.match(menu, /overflow-y:\s*auto/);
    assert.match(menu, /min-height:\s*0/, 'without it the menu grows instead of scrolling');
});

test('the logo and the bottom part keep their height', () => {
    assert.match(rulesOf('.sidebar > :is(.logo, .sidebar-foot)').join(';'), /flex:\s*none/);
});

test('the logo, the cross and the bottom part sit outside the scrolling menu', () => {
    const aside = shell.slice(shell.indexOf('<aside id="sidebar"'), shell.indexOf('</aside>'));
    const at = (s) => { const i = aside.indexOf(s); assert.ok(i >= 0, s); return i; };
    assert.ok(at('className="logo"') < at('<nav aria-label="Modules">'));
    assert.ok(at('sidebar-close') < at('<nav aria-label="Modules">'));
    assert.ok(at('</nav>') < at('className="sidebar-foot"'));
});

test('the sidebar is as tall as the screen a phone really shows', () => {
    assert.match(rulesOf('.sidebar')[0], /height:\s*100vh;\s*height:\s*100dvh/);
    assert.doesNotMatch(rulesOf('.sidebar:not(.open)').join(';'), /height:\s*100vh/, 'the tablet strip keeps that height');
});

test('the cross is hidden on computers and shown over tablets and phones', () => {
    // `.btn` sets its own display later in the file, so a plain `.sidebar-close` would lose to it.
    assert.deepEqual(rulesOf('.sidebar-close'), []);
    const [computer, ...small] = rulesOf('.btn.sidebar-close');
    assert.match(computer, /display:\s*none/);
    assert.equal(small.length, 2, 'once for phones, once for tablets');
    for (const rule of small) assert.match(rule, /display:\s*inline-flex/);
});
