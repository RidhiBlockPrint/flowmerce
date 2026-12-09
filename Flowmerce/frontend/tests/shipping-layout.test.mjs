// Run with: node --test tests/shipping-layout.test.mjs   (from the frontend folder; no packages needed)
// Shipping Overview and Analytics on the shared layout grid (owner approved 9 Dec 2026): the Overview's ring and four
// figures are two equal halves, the Analytics figures are two large boxes (Active shipments, Critical) and four small
// ones. Read from the source because the page is JSX, so these pin the structure, not the pixels.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const view = read('../src/views/Shipping.jsx');
const css = read('../src/app/globals.css');
const home = read('../src/views/Home.jsx');
const analytics = view.slice(view.indexOf('function AnalyticsTab'), view.indexOf('function BandCell'));
const band = analytics.slice(analytics.indexOf('<div className="layout-grid ship-grid">'), analytics.indexOf('</div>\n          {d.insights'));
const cells = [...band.matchAll(/<BandCell( large)? label="([^"]+)"/g)].map((m) => [m[2], Boolean(m[1])]);
const rules = css.slice(css.indexOf('Shipping on the layout grid'));

test('the Analytics figures run Active shipments, Critical, then the four supporting figures', () => {
    assert.deepEqual(cells.map((c) => c[0]), ['Active shipments', 'Critical (9+ days)', 'Days since last scan', 'Hand checks', 'Value at risk', 'Carriers in use']);
});

test('only Active shipments and Critical are large boxes', () => {
    assert.deepEqual(cells.filter((c) => c[1]).map((c) => c[0]), ['Active shipments', 'Critical (9+ days)']);
});

test('a box is a card in the grid: large ones span half, small ones a quarter, six boxes fill two rows', () => {
    const cell = view.slice(view.indexOf('function BandCell'), view.indexOf('/** Parcels dispatched on each weekday'));
    assert.match(cell, /className=\{`card ship-box \$\{large \? 'is-large span-6' : 'span-3'\}/);
    const width = cells.map((c) => (c[1] ? 6 : 3));
    assert.equal(width.slice(0, 2).reduce((a, b) => a + b), 12, 'the large boxes fill the first row');
    assert.equal(width.slice(2).reduce((a, b) => a + b), 12, 'the small boxes fill the second row');
});

test('the old one-card band is gone', () => {
    assert.doesNotMatch(view + css, /ship-band/);
    assert.doesNotMatch(view + css, /ship-cell\b(?!-)/);
});

test('every figure kept its click through and its tone', () => {
    assert.match(band, /label="Active shipments"[^\n]*onClick=\{\(\) => go\(\{ cat: null \}\)\}/);
    assert.match(band, /label="Critical \(9\+ days\)"[^\n]*tone="crit" onClick=\{\(\) => go\(\{ cat: 'red' \}\)\}/);
    assert.match(band, /label="Hand checks"[^\n]*onClick=\{\(\) => update\(\{ tab: 'checks' \}\)\}/);
});

test('the Overview hero is two equal halves, set by a class only Shipping uses', () => {
    assert.match(view, /<div className="ov-hero layout-grid ship-hero">/);
    assert.match(rules, /\.ship-page \.ship-hero > \* \{ grid-column: span 6; \}/);
    assert.match(rules, /@media \(max-width: 1000px\) \{ \.ship-page \.ship-hero > \* \{ grid-column: span 12; \} \}/);
});

test('Home keeps its own hero: it does not take the Shipping grid class', () => {
    assert.match(home, /<div className="ov-hero">/);
    assert.doesNotMatch(home, /ship-hero|layout-grid/);
});

test('the grid keeps the page\'s tighter gap, and the large figures are bigger with a phone step', () => {
    assert.match(rules, /\.ship-page \.ship-grid \{ gap: 12px; \}/);
    assert.match(rules, /\.ship-box\.is-large \.ship-cell-value \{ font-size: 38px; \}/);
    assert.match(rules, /@media \(max-width: 640px\) \{ \.ship-box\.is-large \.ship-cell-value \{ font-size: 30px; \} \}/);
});

test('the Delivery performance figures still use the shared label and value styles', () => {
    assert.match(css, /\.ship-cell-label \{/);
    assert.match(css, /\.ship-cell-value \{/);
    assert.match(view, /<span className="ship-cell-label">Delivered<\/span>/);
});

test('the Overview hero is compact for Shipping only: smaller ring, tighter rows and figure boxes', () => {
    const compact = css.slice(css.indexOf('Shipping Overview hero, shorter'), css.indexOf('Same shortening for the journey boxes'));
    assert.match(compact, /\.ship-page \.ship-hero \.age-ring \{ width: 120px; height: 120px; \}/);
    assert.match(compact, /\.ship-page \.ship-hero \.age-item \{ padding: 3px 8px;/);
    assert.match(compact, /\.ship-page \.ship-hero \.mini \{ padding: 8px 14px 9px;/);
    assert.match(compact, /\.ship-page \.ship-hero \.viz-bars \{ height: 26px; \}/);
    assert.doesNotMatch(compact.replace(/\.ship-page \.ship-hero [^{]*\{[^}]*\}/g, ''), /\{/, 'every compact rule is scoped to the Shipping hero');
});

test('the journey boxes and the section headings on Shipping pages are tighter, set only under .ship-page', () => {
    const tail = css.slice(css.indexOf('Same shortening for the journey boxes'), css.indexOf('And the triage filter chips'));
    assert.match(tail, /\.ship-page \.journey-step \{ padding: 7px 12px 8px; gap: 4px; \}/);
    assert.match(tail, /\.ship-page \.journey-value \{ font-size: 20px;/);
    assert.match(tail, /\.ship-page \.sec-head h2 \{ font-size: 18px; \}/);
    assert.doesNotMatch(tail.replace(/\.ship-page [^{]*\{[^}]*\}/g, ''), /\{/, 'every rule is scoped to .ship-page');
});

test('the triage chips and rows are tighter, set only under .ship-page', () => {
    const tail = css.slice(css.indexOf('And the triage filter chips and rows'), css.indexOf('Medium widths (sidebar open'));
    assert.match(tail, /\.ship-page \.chip \{ height: 24px;/);
    assert.match(tail, /\.ship-page \.triage-row \{ padding: 4px 14px;/);
    assert.match(tail, /\.ship-page \.triage-age \{ height: 24px;/);
    assert.doesNotMatch(tail.replace(/\.ship-page [^{]*\{[^}]*\}/g, ''), /\{/, 'every rule is scoped to .ship-page');
});

test('at medium widths the ring shrinks and its range text hides so names are not cut off', () => {
    const tail = css.slice(css.indexOf('Medium widths (sidebar open'));
    assert.match(tail, /@media \(max-width: 1280px\) and \(min-width: 1001px\)/);
    assert.match(tail, /\.ship-page \.ship-hero \.age-ring \{ width: 96px; height: 96px; \}/);
    assert.match(tail, /\.ship-page \.ship-hero \.age-range \{ display: none; \}/);
});

test('narrow triage rows keep the reason beside the order from 701 px up, under it on a phone', () => {
    const tail = css.slice(css.indexOf('Narrow triage rows'));
    assert.match(tail, /@media \(max-width: 1100px\) and \(min-width: 701px\)/);
    assert.match(tail, /\.ship-page \.triage-why \{ grid-column: 3; grid-row: 1; \}/);
    assert.match(tail, /@media \(max-width: 700px\) \{ \.ship-page \.triage-row \{ padding: 6px 12px;/);
});
