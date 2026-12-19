// Run with: node --test tests/ads-layout.test.mjs   (from the frontend folder; no packages needed)
// Ads Overview on the shared layout grid (owner approved 9 Dec 2026; reworked 17 Dec 2026): the strip and the plan lead,
// then four headline figures (store sales, ad spend, ROAS, the daily goal), then Meta against Google in one table, then
// the charts. Read from the source because the page is JSX, so these pin the structure, not the pixels.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CAMPAIGN_COLUMNS, columnName } from '../src/lib/ads.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const view = read('../src/views/Ads.jsx');
const css = read('../src/app/globals.css');
const overview = read('../src/components/adsOverview.jsx');
const tab = view.slice(view.indexOf('function OverviewTab'), view.indexOf('/* ------------------------------------------------------------------ Campaigns'));
const grid = tab.slice(tab.indexOf('<div className="layout-grid ads-grid">'));
// One entry per grid cell, in page order: its size class and the component or label it holds.
const cells = [...grid.matchAll(/<div className="(span-\d+[^"]*)">\s*(?:<section[^>]*aria-label="([^"]+)"|<(TodayPlan|KpiTile|GoalTile|PlatformTable)\b(?: label=(?:"([^"]+)"|\{one \? `\$\{PLATFORM_LABEL\[d\.platform\]\} (amount spent)` : '([^']+)'\}))?)/g)]
    .map((m) => [m[1], m[2] ?? m[3], m[4] ?? m[6]]);

test('the Overview sits in the shared grid', () => {
    assert.match(tab, /return \(<div className="layout-grid ads-grid">/);
    assert.doesNotMatch(tab, /ads-kpi-row/, 'the four-across row is gone from this page');
});

test('the cells run strip, plan, Store sales, Amount spent, Blended ROAS, Daily goal, Meta and Google, charts', () => {
    assert.deepEqual(cells.map((c) => c[1] === 'KpiTile' ? `KpiTile:${c[2]}` : c[1]), [
        'Store sales by day, week or month', 'TodayPlan', 'KpiTile:Store sales', 'KpiTile:Amount spent', 'KpiTile:Blended ROAS', 'GoalTile',
        'PlatformTable', 'Ad spend and ROAS by day, Meta and Google',
    ]);
});

test('the four figures are a quarter each, the plan, the table and the charts full width', () => {
    for (const c of cells) assert.equal(c[0], ['KpiTile', 'GoalTile'].includes(c[1]) ? 'span-3' : 'span-12', c[1]);
    // The team reads store sales ÷ all ad spend as ROAS (feedback, 12 Dec 2026).
    assert.ok(!cells.some((c) => c[1] === 'KpiTile' && c[2] === 'MER'), 'no tile is called MER any more');
    // The Company view (top bar on All) too: its tile, chart and brand cards (owner, 12 Dec 2026).
    assert.match(view, /<KpiTile label="Company blended ROAS"/);
    assert.doesNotMatch(view, /label="Company MER"|MER a day|MER by day/);
    assert.match(overview, /<span>Blended ROAS<\/span><b className=\{merTone/);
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

test('Meta against Google: both platforms, a store total row, the delivery columns and the plain lines', () => {
    assert.match(overview, /d\.platforms\.map\(\(p\) =>/);
    assert.match(overview, /className="ads-cmp-total"/);
    for (const col of ['Share of spend', 'Sales it claims', 'Amount spent', 'Cost per purchase', 'CTR', 'CPM', 'CPC', 'ROAS, 14 days']) assert.match(overview, new RegExp(`>${col}<`));
    assert.match(overview, /d\.platform_lines\?\.length/);
    // Every figure cell carries its label, so the phone's one-card-a-platform view can show it.
    const table = overview.slice(overview.indexOf('export function PlatformTable'));
    assert.equal((table.match(/<td data-label=/g) ?? []).length, 23, 'eleven cells a platform row, eleven in the total, the platform of an unconnected one');
    assert.match(css, /\.ads-cmp-table td:not\(:first-child\)::before \{ content: attr\(data-label\);/);
});

test('Today\'s plan is one band: the call on one line, meter and at most three to-dos under it', () => {
    assert.match(overview, /const PLAN_TODOS = 3;/);
    assert.match(overview, /open\.slice\(0, PLAN_TODOS\)/);
    assert.match(overview, /className="ads-plan-head"[\s\S]*className="ads-plan-body"/);
    assert.match(css, /\.ads-plan-body \{ display: grid; grid-template-columns: minmax\(0, 5fr\) minmax\(0, 7fr\);/);
});

test('the charts split spend and ROAS by platform', () => {
    assert.match(grid, /<LineChart ariaLabel="Ad spend by day, Meta and Google"/);
    assert.match(grid, /<LineChart ariaLabel="ROAS by day"/);
    assert.match(grid, /byPlatform\('meta_spend'[\s\S]*byPlatform\('google_spend'/);
});

test('the cells make their cards fill the row, and the figures go two across up to 1100 px', () => {
    const rules = css.slice(css.indexOf('Ads Overview on the layout grid'));
    assert.match(rules, /\.ads-grid > div > \.card \{ height: 100%; \}/);
    assert.match(rules, /@media \(max-width: 1100px\) \{ \.ads-grid > \.span-3 \{ grid-column: span 6; \} \}/);
});

test('the CRO page keeps its own four-across figure row: the Ads rule it shares is untouched', () => {
    assert.match(css, /\.ads-kpi-row \{ display: grid; grid-template-columns: repeat\(4, minmax\(0, 1fr\)\); gap: 14px; align-items: stretch; \}/);
    assert.match(css, /\.cro-page > \.ads-kpi-row, \.cro-page > \.ads-minis \{ order: -1; \}/);
});

test('the sales strip calls store sales ÷ all ad spend ROAS and names it blended in its heading (owner, 17 Dec 2026)', () => {
    const strip = readFileSync(new URL('../src/components/adsOverview.jsx', import.meta.url), 'utf8');
    assert.match(strip, /<span className="o">ROAS \{x2\(d\.mer_ex_bulk\)\}<\/span>/);
    assert.match(strip, /, blended ROAS \$\{x2\(d\.mer_ex_bulk\)\}`\}>/, 'the day tooltip names it');
    assert.match(strip, /`ROAS \$\{x2\(mer\(p\)\)\}`/);
    assert.match(strip, /· store sales and blended ROAS<\/span><\/b>/);
    assert.match(strip, /<PeriodTiles title="store sales and blended ROAS"/);
    assert.doesNotMatch(strip, />MER |`MER \$\{|, MER \$\{/);
});

// Owner, 17 Dec 2026: no figure on the Overview may be read as another one.
test('each figure is named for what it counts', () => {
    const tab = view.slice(view.indexOf('function OverviewTab'));
    assert.match(tab, /<KpiTile label="Store sales" block=\{m\.sales_ex_bulk\}/, 'store sales leave bulk orders out, like blended ROAS beside it');
    assert.match(tab, /<KpiTile label="Blended ROAS" block=\{m\.mer_ex_bulk\}/);
    assert.match(overview, /<div className="ads-kpi-label">Daily goal · last 7 days/);
    assert.match(overview, />Amount spent a day \(7-day avg\)</);
    assert.match(overview, /<span className="ads-meter-name">Blended ROAS<\/span>/);
    assert.match(overview, />Platform ROAS<\/th>/);
    assert.match(overview, /<div><span>Blended ROAS<\/span>/, 'the brand cards use the same name');
    assert.doesNotMatch(overview, /<th>ROAS<\/th>|Daily ad spend now/);
});

// Owner, 19 Dec 2026 (the manager's note): the Ads screens use Ads Manager's own names, so the same figure has the same
// name in both. Names only: no figure, target or rule changed.
test('Campaigns: Ads Manager names; names true for both as soon as a Google campaign is shown', () => {
    const names = (set, anyGoogle) => CAMPAIGN_COLUMNS[set].map((col) => columnName(col, anyGoogle));
    assert.deepEqual(names('money', false).slice(0, 3), ['Sales', 'Purchases', 'Cost per purchase']);
    assert.deepEqual(names('delivery', false), ['Impressions', 'CPM', 'Outbound clicks', 'Outbound CTR', 'Cost per outbound click', 'Hook']);
    assert.deepEqual(names('delivery', true), ['Impressions', 'CPM', 'Clicks', 'CTR', 'CPC', 'Hook']);
    assert.deepEqual(names('funnel', false).filter((n) => /cart$|views|initiated/.test(n)), ['Landing page views', 'Adds to cart', 'Page → cart', 'Checkouts initiated', 'Cost/cart']);
    assert.match(view, /const anyGoogle = campaigns\.some\(\(c\) => c\.platform === 'google'\);/);
    assert.match(view, /th\('spend', 'Amount spent'\)\}\{th\('roas', anyGoogle \? 'ROAS' : 'Purchase ROAS'\)/);
});

test('the Ads screens no longer use the short or old names', () => {
    assert.doesNotMatch(view, /'Purch\.'|'Spend'|"CPA"|'CPA'|fig\('(ROAS|CTR)'|label="(spend|CTR)"/);
    assert.doesNotMatch(read('../src/components/adsAudiences.jsx'), /Meta ROAS|% of ad spend|>Spend</);
});

test('Meta beside Google: each phone card uses its own platform\'s names', () => {
    assert.match(overview, /data-label=\{p\.platform === 'meta' \? 'Outbound CTR' : 'CTR'\}/);
    assert.match(overview, /data-label=\{p\.platform === 'meta' \? 'Cost per outbound click' : 'CPC'\}/);
    assert.match(overview, /data-label=\{p\.platform === 'meta' \? 'Purchase ROAS' : 'ROAS'\}/);
});
