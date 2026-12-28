// Run with: node --test tests/cro-dates.test.mjs   (from the frontend folder; no packages needed)
// The CRO date picker's ranges and comparisons (src/lib/cro.js, 2026-11-24): Shopify's presets, "Last N" in days,
// weeks, months, quarters and years, period to date, Black Friday Cyber Monday, quarters, labels and comparisons;
// and the demo's answers to the new comparisons.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { CLARITY_FIRST, RANGE_COMPARES, TAB_DATES, bfcm, compareRange, effectiveCompare, fitInside, fmtSpan, isRangeKey, presetRange, rangeLabel, tabCompares, tabPreset, tabRange } from '../src/lib/cro.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const TODAY = '2026-11-24';   // a Tuesday
const r = (key) => presetRange(key, TODAY);

test('today, yesterday and "last N days" with or without today', () => {
    assert.deepEqual(r('today'), { from: TODAY, to: TODAY });
    assert.deepEqual(r('yesterday'), { from: '2026-11-23', to: '2026-11-23' });
    assert.deepEqual(r('last-7-days'), { from: '2026-11-17', to: '2026-11-23' });
    assert.deepEqual(r('last-7-days-t'), { from: '2026-11-18', to: TODAY });
    assert.deepEqual(r('last7'), r('last-7-days'));   // older links keep working
});

test('"last N" weeks, months, quarters and years are whole periods before this one', () => {
    assert.deepEqual(r('last-1-weeks'), { from: '2026-11-15', to: '2026-11-21' });   // weeks start on Sunday
    assert.deepEqual(r('last-1-months'), { from: '2026-10-01', to: '2026-10-31' });
    assert.deepEqual(r('last-3-months'), { from: '2026-08-01', to: '2026-10-31' });
    assert.deepEqual(r('last-2-months-t'), { from: '2026-10-01', to: TODAY });
    assert.deepEqual(r('last-1-quarters'), { from: '2026-07-01', to: '2026-09-30' });
    assert.deepEqual(r('last-1-years'), { from: '2025-01-01', to: '2025-12-31' });
    assert.deepEqual(r('last_month'), r('last-1-months'));
});

test('period to date, quarters and Black Friday Cyber Monday', () => {
    assert.deepEqual(r('wtd'), { from: '2026-11-22', to: TODAY });
    assert.deepEqual(r('mtd'), { from: '2026-11-01', to: TODAY });
    assert.deepEqual(r('qtd'), { from: '2026-10-01', to: TODAY });
    assert.deepEqual(r('ytd'), { from: '2026-01-01', to: TODAY });
    assert.deepEqual(r('this_month'), r('mtd'));
    assert.deepEqual(r('q-2026-3'), { from: '2026-07-01', to: '2026-09-30' });
    assert.deepEqual(r('q-2026-4'), { from: '2026-10-01', to: TODAY });   // the current quarter stops today
    assert.deepEqual(bfcm(2026), { from: '2026-11-27', to: '2026-11-30' });
    assert.deepEqual(bfcm(2025), { from: '2025-11-28', to: '2025-12-01' });
    assert.deepEqual(r('bfcm-2025'), { from: '2025-11-28', to: '2025-12-01' });
});

test('labels, keys and spans', () => {
    assert.equal(rangeLabel('yesterday'), 'Yesterday');
    assert.equal(rangeLabel('last-7-days'), 'Last 7 days');
    assert.equal(rangeLabel('last-1-months'), 'Last month');
    assert.equal(rangeLabel('last-1-quarters'), 'Last quarter');
    assert.equal(rangeLabel('last-90-days'), 'Last 90 days');
    assert.equal(rangeLabel('last-30-days-t'), 'Last 30 days (incl. today)');
    assert.equal(rangeLabel('q-2026-3'), 'Q3 2026');
    assert.equal(rangeLabel('bfcm-2025'), 'BFCM 2025');
    assert.equal(rangeLabel('custom', '2026-11-01', '2026-11-15'), 'Nov 1 – 15, 2026');
    assert.equal(fmtSpan('2026-10-28', '2026-11-03'), 'Oct 28 – Nov 3, 2026');
    assert.equal(fmtSpan('2026-11-23', '2026-11-23'), 'Nov 23, 2026');
    for (const k of ['today', 'last-7-days', 'last-2-quarters-t', 'mtd', 'bfcm-2025', 'q-2026-1', 'custom', 'last14']) assert.ok(isRangeKey(k), k);
    for (const k of ['', 'last-0x-days', 'q-2026-5', 'nonsense']) assert.ok(!isRangeKey(k), k);
});

test('comparisons: previous period, previous year (dates or weekdays), custom and the fall-backs', () => {
    assert.deepEqual(compareRange('previous', '2026-11-01', '2026-11-15'), { from: '2026-10-17', to: '2026-10-31' });
    assert.deepEqual(compareRange('previous_year', '2026-11-01', '2026-11-15'), { from: '2025-11-01', to: '2025-11-15' });
    assert.deepEqual(compareRange('previous_year_dow', '2026-11-19', '2026-11-19'), { from: '2025-11-20', to: '2025-11-20' });
    assert.deepEqual(compareRange('custom', '2026-11-10', '2026-11-16', '2026-09-01'), { from: '2026-09-01', to: '2026-09-07' });
    assert.equal(compareRange('none', '2026-11-10', '2026-11-16'), null);
    assert.equal(effectiveCompare('4week_avg', '2026-11-10', '2026-11-16'), 'previous');   // one day only
    assert.equal(effectiveCompare('custom', '2026-11-10', '2026-11-16'), 'previous');      // no first day
    assert.equal(effectiveCompare('custom', '2026-11-10', '2026-11-16', '2026-09-01'), 'custom');
    assert.equal(effectiveCompare('custom', '2026-11-10', '2026-11-16', '2026-11-12'), 'previous');   // must start before
    assert.equal(effectiveCompare('previous_year', '2026-11-10', '2026-11-16'), 'previous_year');
});

test("the picker offers Shopify's five comparisons; older ones only open old links", () => {
    assert.deepEqual(RANGE_COMPARES.filter((c) => !c.hidden).map((c) => c.label),
        ['Previous period', 'Previous year', 'Previous year (match day of week)', 'Custom', 'No comparison']);
    assert.equal(effectiveCompare('last_week', '2026-11-10', '2026-11-16'), 'last_week');
});

test('the demo answers the new comparisons', async () => {
    resetDemo();
    const days = await demoRequest('GET', '/cro/sales-trend?brand=ridhi&days=7');
    const to = days.to;
    const from = days.from;
    const y = await demoRequest('GET', `/cro/overview?brand=ridhi&from=${from}&to=${to}&compare=previous_year`);
    assert.equal(y.baseline_label, 'vs same dates last year');
    const cfrom = new Date(Date.parse(`${from}T00:00:00Z`) - 21 * 864e5).toISOString().slice(0, 10);
    const c = await demoRequest('GET', `/cro/overview?brand=ridhi&from=${from}&to=${to}&compare=custom&cfrom=${cfrom}`);
    assert.equal(c.compare, 'custom');
    assert.ok(c.baseline_label.startsWith('vs '));
    await assert.rejects(demoRequest('GET', `/cro/overview?brand=ridhi&from=${from}&to=${to}&compare=custom&cfrom=${to}`), (e) => e.status === 400);
});

// The open panel stays inside the page area, between the sidebar and the scrollbar (8 Dec 2026: on tablets it ran
// under the sidebar strip and past the right edge). The page area here: from 76 (strip) to 765 (scrollbar), 16 apart.
const TABLET = { left: 76, right: 765 };

test('a panel that already fits stays where it is, at its own width', () => {
    assert.deepEqual(fitInside({ left: 300, width: 400 }, TABLET), { shift: 0, maxWidth: null });
});

test('a panel running past the right edge moves left until it sits 16 px inside', () => {
    assert.deepEqual(fitInside({ left: 500, width: 400 }, TABLET), { shift: -151, maxWidth: null });
});

test('a panel starting under the sidebar moves right to 16 px inside the page area', () => {
    assert.deepEqual(fitInside({ left: 40, width: 400 }, TABLET), { shift: 52, maxWidth: null });
});

test('a panel wider than the page area is narrowed to fit and starts 16 px inside it', () => {
    assert.deepEqual(fitInside({ left: 300, width: 748 }, TABLET), { shift: -208, maxWidth: 657 });
});

test('a panel exactly as wide as the room left is not narrowed', () => {
    assert.deepEqual(fitInside({ left: 92, width: 657 }, TABLET), { shift: 0, maxWidth: null });
});

test('an area too small for the margins gives a panel of no width, never a negative one', () => {
    assert.deepEqual(fitInside({ left: 0, width: 300 }, { left: 0, right: 20 }), { shift: 16, maxWidth: 0 });
});

/* The calendar and "Compare to" on Drop points, Page attention, Visitor journey and Page clicks (owner, 25 Dec 2026). */
const DAY = '2026-12-25';
const at = (tab, address = '', today = DAY) => { const p = new URLSearchParams(address); return tabRange(tab, (k) => p.get(k), today); };
const short = ({ r: key, from, to, cmp }) => [key, from.slice(2), to.slice(2), cmp].join(' ');

test('each tab opens with its own days and comparison', () => {
    assert.equal(short(at('overview')), 'yesterday 26-12-24 26-12-24 previous');
    assert.equal(short(at('drop-points')), 'yesterday 26-12-24 26-12-24 usual');
    assert.equal(short(at('attention')), 'last-7-days 26-12-18 26-12-24 previous');
    assert.equal(short(at('journey')), 'last-28-days 26-11-27 26-12-24 previous');
    assert.equal(short(at('clicks')), 'last-28-days 26-11-26 26-12-23 previous');   // GA4 finishes a day two days later
});

test('an address made for another tab falls back to days this tab has', () => {
    assert.equal(short(at('attention', 'r=yesterday')), 'yesterday 26-12-24 26-12-24 previous');
    assert.equal(short(at('clicks', 'r=yesterday')), 'last-28-days 26-11-26 26-12-23 previous');
    assert.equal(short(at('journey', 'r=today')), 'last-28-days 26-11-27 26-12-24 previous');
    assert.equal(short(at('attention', 'r=last-1-months')), 'last-7-days 26-12-18 26-12-24 previous');   // before Clarity's first day
    assert.equal(short(at('attention', 'r=mtd')), 'mtd 26-12-07 26-12-24 previous');                    // cut to the days it has
    assert.equal(short(at('attention', 'r=mtd', '2027-02-20')), 'mtd 27-02-01 27-02-19 previous');
    assert.equal(short(at('clicks', 'r=last-365-days')), 'last-28-days 26-11-26 26-12-23 previous');    // more than it reads at once
    assert.equal(short(at('overview', 'r=last-365-days')), 'last-365-days 25-12-25 26-12-24 previous');
});

test('picked dates end on the last day the tab has', () => {
    assert.equal(short(at('clicks', 'r=custom&from=2026-12-20&to=2026-12-25')), 'custom 26-12-20 26-12-23 previous');
    assert.equal(short(at('clicks', 'r=custom&from=2026-12-24&to=2026-12-25')), 'last-28-days 26-11-26 26-12-23 previous');
    assert.equal(short(at('attention', 'r=custom&from=2026-11-20&to=2026-12-21')), 'last-7-days 26-12-18 26-12-24 previous');   // 32 days
    assert.equal(at('attention', 'r=custom&from=2026-11-21&to=2026-12-21').r, 'custom');   // 31 days, the most it reads
    assert.equal(short(at('overview', 'r=custom&from=2026-12-20&to=2026-12-25')), 'custom 26-12-20 26-12-25 previous');
    assert.equal(at('overview', 'r=custom').r, 'yesterday');
});

test('"28 days before (normal)" is Drop points\' own, and it always compares with something', () => {
    assert.equal(at('drop-points', 'cmp=none').cmp, 'usual');
    assert.equal(at('drop-points', 'cmp=previous').cmp, 'previous');
    assert.equal(at('drop-points', 'cmp=4week_avg').cmp, 'usual');
    // its own days come first again once a custom comparison no longer lies before the range
    assert.equal(at('drop-points', 'r=last-28-days&cmp=custom&cfrom=2026-12-01').cmp, 'usual');
    assert.equal(at('drop-points', 'r=last-28-days&cmp=custom&cfrom=2026-10-01').cmp, 'custom');
    assert.equal(at('overview', 'cmp=usual').cmp, 'previous');
    assert.equal(at('attention', 'cmp=usual').cmp, 'previous');
    assert.equal(at('attention', 'cmp=none').cmp, 'none');
    assert.equal(at('overview', 'cmp=4week_avg').cmp, '4week_avg');   // older links keep working
    assert.deepEqual(compareRange('usual', '2026-12-01', '2026-12-07'), { from: '2026-11-03', to: '2026-11-30' });
    assert.deepEqual(tabCompares(TAB_DATES['drop-points']).map((c) => c.key), ['usual', 'previous', 'previous_year', 'previous_year_dow', 'custom']);
    assert.ok(!tabCompares(TAB_DATES.attention).some((c) => c.key === 'usual'));
});

test('a preset without any day there is null, so the picker switches it off', () => {
    assert.equal(tabPreset('today', DAY, TAB_DATES.journey), null);
    assert.equal(tabPreset('yesterday', DAY, TAB_DATES.clicks), null);
    assert.deepEqual(tabPreset('last-7-days', DAY, TAB_DATES.clicks), { from: '2026-12-17', to: '2026-12-23' });
    assert.equal(tabPreset('bfcm-2026', DAY, TAB_DATES.attention), null);
});

test("the tabs' limits are the server's own", () => {
    const py = (name) => readFileSync(new URL(`../../src/flowmerce/modules/cro/${name}.py`, import.meta.url), 'utf8');
    assert.match(py('attention'), new RegExp(`^MAX_DAYS = ${TAB_DATES.attention.maxDays}\\b`, 'm'));
    assert.match(py('page_clicks'), new RegExp(`^MAX_DAYS = ${TAB_DATES.clicks.maxDays}\\b`, 'm'));
    assert.match(py('products'), new RegExp(`^GA4_SETTLED_DAYS = ${TAB_DATES.clicks.lag}\\b`, 'm'));
    assert.equal(CLARITY_FIRST, TAB_DATES.attention.first);
});
