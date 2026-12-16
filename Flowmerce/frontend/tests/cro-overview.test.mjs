// Run with: node --test tests/cro-overview.test.mjs   (from the frontend folder; no packages needed)
// The CRO Overview's drawing helpers (src/lib/cro.js): the conversion gauge's scale and the CSV download, and the
// "Net sales by day" chart staying removed (owner, 16 Dec 2026).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as cro from '../src/lib/cro.js';

const { conversionBand, conversionScale, toCsv } = cro;

test('conversion scale: average, usual band and the rank of a day', () => {
    // The real Ridhi history behind the approved design: 28 days ending Thu 19 Nov 2026.
    const h = [1.94, 1.35, 1.64, 1.12, 1.32, 1.63, 1.82, 1.65, 2.07, 1.96, 1.81, 2.2, 1.67, 1.86, 2.16, 2.18, 1.85, 2.03, 2.02, 2.05, 2.28, 1.89, 1.97, 1.90, 1.88, 2.13, 2.51, 2.33];
    const s = conversionScale(h, 2.33);
    assert.equal(s.days, 28);
    assert.ok(Math.abs(s.avg - 1.9) < 0.01);
    assert.equal(s.beats, 26);                                   // only 2.51 and the day itself are not below it
    assert.ok(s.lo <= 1.12 && s.hi >= 2.51);
    assert.equal(conversionBand(2.33, s), 'high');
    assert.equal(conversionBand(1.9, s), 'mid');
    assert.equal(conversionBand(1.12, s), 'low');
    assert.equal(conversionBand(null, s), null);
});

test('conversion scale ignores missing days and needs some history', () => {
    assert.equal(conversionScale([], 2), null);
    assert.equal(conversionScale([null, undefined], 2), null);
    const s = conversionScale([2, null, 2], null);
    assert.equal(s.days, 2);
    assert.equal(s.beats, null);
});

test('CSV quotes cells with commas and quotes, and leaves blanks for missing values', () => {
    assert.equal(toCsv([['Day', 'Note'], ['2026-11-19', 'a, "b"'], ['2026-11-18', null]]), 'Day,Note\n2026-11-19,"a, ""b"""\n2026-11-18,');
});

test('the Overview has no "Net sales by day" chart, and no longer reads what only the chart used', () => {
    const view = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    const parts = readFileSync(new URL('../src/components/croOverview.jsx', import.meta.url), 'utf8');
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    assert.doesNotMatch(view + parts, /SalesChart/);
    // the calendar's events and the change log shaded and marked only the chart
    const overview = view.slice(view.indexOf('function OverviewTab'), view.indexOf('function OverviewLoading'));
    assert.ok(overview.length > 1000, 'OverviewTab found');
    assert.doesNotMatch(overview, /\/calendar|\/cro\/change-log/);
    // the orders blocks still read the days, without the days before that only the chart drew
    assert.match(overview, /trend: `\/cro\/sales-trend\$\{qs\(\{ brand: wanted\.brand, from: wFromT, to: wanted\.to, compare: 'none' \}\)\}`/);
    assert.match(overview, /<OrdersCard block=\{d\.metrics\.orders\} days=\{days\}\/>/);
    // its helpers and styles went with it
    for (const name of ['salesWindow', 'niceAxis', 'eventLabelRows']) assert.equal(cro[name], undefined, name);
    assert.doesNotMatch(css, /^\.ov-(chart|brush|evlab|peak|tip|swatch|win|table-wrap)\b/m);
});
