// Run with: node --test tests/creative-layout.test.mjs   (from the frontend folder; no packages needed)
// Creative Strategist > Insights on the shared layout grid (owner approved 9 Dec 2026): the two answers (Revenue,
// ROAS) are the large boxes and come first, the explaining figures are small boxes, Recommendations comes before the
// long detail tables, and the grid steps down on tablet and phone. Read from the source because the page is JSX.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const view = read('../src/views/Creative.jsx');
const css = read('../src/app/globals.css');
const grid = css.slice(css.indexOf('---------- layout grid'));

const tiles = view.slice(view.indexOf('const tiles = ['), view.indexOf('return (<div className="layout-grid'));
const labels = [...tiles.matchAll(/label: '([^']+)'/g)].map((m) => m[1]);

test('the figure tiles run Revenue, ROAS, then the four explaining figures', () => {
    assert.deepEqual(labels, ['Revenue', 'ROAS', 'Spend', 'CTR', 'Cost per purchase', 'Best format · hook rate', 'Best format · hook rate']);
});

test('only Revenue and ROAS are large boxes', () => {
    assert.equal((tiles.match(/size: 'large'/g) ?? []).length, 2);
    assert.match(tiles, /label: 'Revenue'[^\n]*size: 'large'/);
    assert.match(tiles, /label: 'ROAS'[^\n]*size: 'large'/);
});

test('the tiles sit in the shared grid, large ones span half and small ones a quarter', () => {
    assert.match(view, /className="layout-grid mb-16"/);
    assert.match(view, /'is-large span-6' : 'span-3'/);
    assert.doesNotMatch(view + css, /cc-kpis/, 'the old six-across row is gone');
});

test('on the Insights page Recommendations comes before the winners and losers detail', () => {
    const page = view.slice(view.indexOf('function InsightsTab'));
    const at = (needle) => page.indexOf(needle);
    assert.ok(at('<KpiRow') < at('<GroupsCard'));
    assert.ok(at('<GroupsCard') < at('<RecommendationsSection'));
    assert.ok(at('<RecommendationsSection') < at('<WhatWinsSection'));
});

test('the grid has twelve columns, one gap, and three box sizes', () => {
    assert.match(grid, /\.layout-grid \{[^}]*repeat\(12, minmax\(0, 1fr\)\)[^}]*gap: 16px/);
    assert.match(grid, /\.span-3 \{ grid-column: span 3; \}/);
    assert.match(grid, /\.span-6 \{ grid-column: span 6; \}/);
    assert.match(grid, /\.span-12 \{ grid-column: span 12; \}/);
});

test('boxes in a row are as tall as the tallest, so no row has uneven boxes', () => {
    assert.match(grid, /\.layout-grid \{[^}]*align-items: stretch/);
});

test('on a tablet or small laptop (up to 1280 px) small boxes pair up; on a phone large boxes go full width and small ones stay two across', () => {
    assert.match(grid, /@media \(max-width: 1280px\) \{ \.layout-grid > \.span-3 \{ grid-column: span 6; \} \}/);
    assert.match(grid, /@media \(max-width: 640px\) \{ \.layout-grid > \.span-6 \{ grid-column: span 12; \}/);
    assert.doesNotMatch(grid.slice(grid.indexOf('max-width: 640px')), /\.span-3 \{ grid-column: span 12/, 'small boxes stay two across');
});

const tags = read('../src/components/creativeTags.jsx');

test('old advice says it is out of date, and the Claude budget is the week\'s', () => {
    assert.match(view, /d\.outdated \? <Pill tone="warn">Out of date/);
    assert.doesNotMatch(view + tags, /left today|Remaining today|resets tomorrow|today’s limit|Start again tomorrow/);
});

test('the spend and ROAS an ad is judged by are read here and changed on Ads > Rules only', () => {
    const fields = tags.slice(tags.indexOf('const RULE_FIELDS'), tags.indexOf('];', tags.indexOf('const RULE_FIELDS')));
    assert.deepEqual([...fields.matchAll(/\['(\w+)'/g)].map((m) => m[1]), ['min_impressions', 'breakeven_roas']);
    assert.match(tags, /RULE_FIELDS\.map\(\(\[k\]\) => \[k, Number\(rule\[k\]\)\]\)/, 'Save sends only what this form edits');
    assert.match(tags, /tab: 'rules', brand/);
});

test('a format is not named best and worst at once', () => {
    assert.match(view, /best\.key === worst\.key \? name\(best\)/);
});

test('the caption grouping is not called a hook', () => {
    assert.match(view, /key: 'hooks', label: 'Caption opening'/);
});

test('Fix first shows only while the tag details are on, and its form asks for every tag the server needs', () => {
    assert.match(tags, /details && !demo && tax\.data \? <FixFirstCard/);
    const settle = tags.slice(tags.indexOf('const SETTLE'), tags.indexOf('];', tags.indexOf('const SETTLE')));
    const python = read('../../src/flowmerce/modules/creative/taxonomy.py');
    const own = python.slice(python.indexOf('OWN_AD_FIELDS'), python.indexOf('}', python.indexOf('OWN_AD_FIELDS')));
    const needed = [...own.matchAll(/"(\w+)":/g)].map((m) => m[1]);
    assert.ok(needed.length >= 7);
    assert.deepEqual([...settle.matchAll(/\['(\w+)'/g)].map((m) => m[1]), needed);
});

test('while the tag details are on, the edit box sends every tag it shows, so the copies end up the same', () => {
    assert.match(tags, /details \? all : body/);
    // It starts from the product somebody tagged: the one the link points to would be saved as a person's choice.
    assert.match(tags, /details \? editing\.tags\.product_handle : editing\.tags\.product\)/);
});

test('when the products cannot be read, the page says why tags cannot be saved', () => {
    assert.match(tags, /details && productList\.error \? <div className="callout warn/);
});

test('ads tagged "other" are called not tagged clearly, and get no verdict', () => {
    assert.match(tags, /g\.verdict === 'unclear' && g\.value === 'other' \? 'Not tagged clearly'/);
    assert.match(tags, /g\.verdict === 'unclear' \? <span className="faint">—/);
});
