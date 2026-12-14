// Run with: node --test tests/ads-layout.test.mjs   (from the frontend folder; no packages needed)
// Ads Overview on the shared layout grid (owner approved 9 Dec 2026): the strip and the plan lead, MER and Store sales
// are the large boxes, Ad spend and Meta ROAS the small ones beside the four supporting figures, then the goal beside
// the platforms, then the charts. Read from the source because the page is JSX, so these pin the structure, not the pixels.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const view = read('../src/views/Ads.jsx');
const css = read('../src/app/globals.css');
const tab = view.slice(view.indexOf('function OverviewTab'), view.indexOf('/* ------------------------------------------------------------------ Campaigns'));
const grid = tab.slice(tab.indexOf('<div className="layout-grid ads-grid">'));
// One entry per grid cell, in page order: its size class and the component or label it holds.
const cells = [...grid.matchAll(/<div className="(span-\d+[^"]*)">\s*(?:<section[^>]*aria-label="([^"]+)"|<(TodayPlan|KpiTile|GoalCard|MiniStats)\b(?: label=(?:"([^"]+)"|\{one \? `\$\{PLATFORM_LABEL\[d\.platform\]\} (ad spend|ROAS)` : '([^']+)'\}))?|<section[^>]*aria-labelledby="([^"]+)")/g)]
    .map((m) => [m[1], m[2] ?? m[3] ?? m[7], m[4] ?? m[6]]);

test('the Overview sits in the shared grid', () => {
    assert.match(tab, /return \(<div className="layout-grid ads-grid">/);
    assert.doesNotMatch(tab, /ads-kpi-row/, 'the four-across row is gone from this page');
    assert.doesNotMatch(tab, /ads-pair/, 'the goal and platforms no longer share a pair');
});

test('the cells run strip, plan, ROAS, Store sales, Ad spend, Meta ROAS, supporting figures, Goal, platforms, charts', () => {
    assert.deepEqual(cells.map((c) => c[1] === 'KpiTile' ? `KpiTile:${c[2]}` : c[1]), [
        'Store sales by day, week or month', 'TodayPlan', 'KpiTile:ROAS', 'KpiTile:Store sales', 'KpiTile:Ad spend', 'KpiTile:Meta ROAS',
        'MiniStats', 'GoalCard', 'ads-platforms', 'Store sales, ad spend and ROAS by day',
    ]);
});

test('ROAS and Store sales are the large boxes, Ad spend and ROAS small, the figures, goal and platforms half width, the rest wide', () => {
    const size = (name) => cells.find((c) => c[1] === 'KpiTile' && c[2] === name)[0];
    // The team reads store sales ÷ all ad spend as ROAS (feedback, 12 Dec 2026).
    assert.equal(size('ROAS'), 'span-6 is-large');
    assert.ok(!cells.some((c) => c[1] === 'KpiTile' && c[2] === 'MER'), 'no tile is called MER any more');
    // The Company view (top bar on All) too: its tile, chart and brand cards (owner, 12 Dec 2026).
    const view = read('../src/views/Ads.jsx');
    assert.match(view, /<KpiTile label="Company ROAS"/);
    assert.doesNotMatch(view, /label="Company MER"|MER a day|MER by day/);
    assert.match(read('../src/components/adsOverview.jsx'), /<span>ROAS<\/span><b className=\{merTone/);
    assert.equal(size('Store sales'), 'span-6 is-large');
    assert.equal(size('Ad spend'), 'span-3');
    assert.equal(size('Meta ROAS'), 'span-3');
    assert.equal(cells.find((c) => c[1] === 'MiniStats')[0], 'span-6 ads-half ads-stats-box');
    assert.equal(cells.find((c) => c[1] === 'GoalCard')[0], 'span-6 ads-half');
    assert.equal(cells.find((c) => c[1] === 'ads-platforms')[0], 'span-6 ads-half ads-plat-box');
    assert.equal(cells.find((c) => c[1] === 'TodayPlan')[0], 'span-12');
});

test('every row adds up to twelve columns, so no row has a gap', () => {
    const width = (c) => Number(/span-(\d+)/.exec(c[0])[1]);
    let row = 0;
    for (const c of cells) {
        row += width(c);
        assert.ok(row <= 12, `a row overflows at ${c[1]}`);
        if (row === 12) row = 0;
    }
    assert.equal(row, 0, 'the last row is full');
});

test('no figure was dropped: the four supporting numbers and the platform cards are still there', () => {
    for (const label of ['Store orders', 'Average order', 'Ad cost per order']) assert.match(grid, new RegExp(`label: '${label}'`));
    assert.match(grid, /PLATFORM_LABEL\[d\.platform\]\} purchases|Meta purchases/);
    assert.match(grid, /d\.platforms\.map/);
    assert.match(grid, /<LineChart ariaLabel="Store sales and ad spend by day"/);
    assert.match(grid, /<LineChart ariaLabel="ROAS by day"/);
});

test('the cells make their cards fill the row, large figures are bigger, and half-width boxes take the row up to 1280 px', () => {
    const rules = css.slice(css.indexOf('Ads Overview on the layout grid'));
    assert.match(rules, /\.ads-grid > div > \.card \{ height: 100%; \}/);
    assert.match(rules, /\.ads-grid > \.is-large \.ads-kpi-value \{ font-size: 44px; \}/);
    assert.match(rules, /@media \(max-width: 1280px\) \{ \.ads-grid > \.ads-half \{ grid-column: span 12; \} \}/);
    assert.match(rules, /@media \(min-width: 1281px\) \{\n {2}\.ads-grid > \.ads-stats-box \.ads-minis \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/);
    assert.match(rules, /\.ads-grid > \.ads-plat-box \.col \{ flex: 1; \}/);
});

test('the CRO page keeps its own four-across figure row: the Ads rule it shares is untouched', () => {
    assert.match(css, /\.ads-kpi-row \{ display: grid; grid-template-columns: repeat\(4, minmax\(0, 1fr\)\); gap: 14px; align-items: stretch; \}/);
    assert.match(css, /\.cro-page > \.ads-kpi-row, \.cro-page > \.ads-minis \{ order: -1; \}/);
});

test('the sales strip calls store sales ÷ all ad spend ROAS, as the big tile does (team feedback, 12 Dec 2026)', () => {
    const strip = readFileSync(new URL('../src/components/adsOverview.jsx', import.meta.url), 'utf8');
    assert.match(strip, /<span className="o">ROAS \{x2\(d\.mer_ex_bulk\)\}<\/span>/);
    assert.match(strip, /`ROAS \$\{x2\(mer\(p\)\)\}`/);
    assert.doesNotMatch(strip, />MER |`MER \$\{|, MER \$\{/);
});
