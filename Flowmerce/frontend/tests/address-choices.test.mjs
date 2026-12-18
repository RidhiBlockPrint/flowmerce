// Run with: node --test tests/address-choices.test.mjs   (from the frontend folder; no packages needed)
// Filters kept in links (owner, 18 Dec 2026): Shipping In production group and stage, Shipping period and check type,
// the open Shipping order, CRO's landing-page comparison, Home's period, Instagram's calendar view and the SEO pages'
// date range are read from the address, so a shared link opens the same view.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import {
    RANGE_DAYS, choiceFrom, keptRangeStep, offeredChoice, rangeFromLink, rangeStep, sameRange, withChoice, withRange,
} from '../src/lib/address.mjs';

const PERIODS = { allowed: ['30', '90'], fallback: '30' };

test('a choice the link names is used when the page offers it', () => {
    assert.equal(choiceFrom('tab=analytics&period=90', 'period', PERIODS), '90');
    assert.equal(choiceFrom('group=13_plus&brand=cpc', 'group'), '13_plus');
});

test('a choice the page does not offer, an empty one, or none falls back', () => {
    assert.equal(choiceFrom('period=365', 'period', PERIODS), '30');
    assert.equal(choiceFrom('period=', 'period', PERIODS), '30');
    assert.equal(choiceFrom('', 'period', PERIODS), '30');
    assert.equal(choiceFrom('', 'stage'), '');
});

test('choosing writes the choice and keeps the rest of the address', () => {
    assert.equal(withChoice('tab=production&brand=cpc', 'stage', 'cutting'), 'tab=production&brand=cpc&stage=cutting');
    assert.equal(withChoice('stage=cutting', 'stage', 'printing'), 'stage=printing');
});

test('choosing the usual view takes the choice out of the address', () => {
    assert.equal(withChoice('tab=analytics&period=90', 'period', '30', '30'), 'tab=analytics');
    assert.equal(withChoice('stage=cutting&brand=all', 'stage', ''), 'brand=all');
    assert.equal(withChoice('stage=cutting', 'stage', null), '');
});

test('a choice the list on screen offers is kept', () => {
    assert.equal(offeredChoice(['missing_tracking', 'stuck'], 'stuck'), 'stuck');
});

test('a choice the list no longer offers, or none, shows all', () => {
    assert.equal(offeredChoice(['missing_tracking', 'stuck'], 'old_type'), '');
    assert.equal(offeredChoice([], 'stuck'), '');
    assert.equal(offeredChoice(['stuck'], ''), '');
    assert.equal(offeredChoice(['stuck'], null), '');
});

test('every date range preset a link may name has its number of days', () => {
    for (const preset of ['7d', '28d', '3m', '6m', '12m'])
        assert.deepEqual(rangeFromLink(`range=${preset}`), { preset });
    assert.deepEqual(Object.keys(RANGE_DAYS), ['7d', '28d', '3m', '6m', '12m']);
});

test('a link names a preset date range', () => {
    assert.deepEqual(rangeFromLink('range=7d'), { preset: '7d' });
    assert.deepEqual(rangeFromLink('tab=ga4&range=12m&brand=all'), { preset: '12m' });
});

test('a link names a custom date range with both days in order, the same day included', () => {
    assert.deepEqual(rangeFromLink('range=custom&from=2026-11-01&to=2026-11-30'), { preset: 'custom', from: '2026-11-01', to: '2026-11-30' });
    assert.deepEqual(rangeFromLink('range=custom&from=2026-12-31&to=2026-12-31'), { preset: 'custom', from: '2026-12-31', to: '2026-12-31' });
});

test('a link with an unknown preset, a missing or back-to-front day, or no range names none', () => {
    assert.equal(rangeFromLink('range=2y'), null);
    assert.equal(rangeFromLink('range=custom&from=2026-11-01'), null);
    assert.equal(rangeFromLink('range=custom&from=2026-12-01&to=2026-11-30'), null);
    assert.equal(rangeFromLink('range=custom&from=1-11-2026&to=30-11-2026'), null);
    assert.equal(rangeFromLink('from=2026-11-01&to=2026-11-30'), null);
    assert.equal(rangeFromLink(''), null);
});

test('writing a preset drops the days of an earlier custom range', () => {
    assert.equal(withRange('range=custom&from=2026-11-01&to=2026-11-30&brand=cpc', { preset: '28d', from: '2026-11-18', to: '2026-12-15' }), 'range=28d&brand=cpc');
});

test('writing a custom range names both days', () => {
    assert.equal(withRange('tab=ga4', { preset: 'custom', from: '2026-11-01', to: '2026-11-30' }), 'tab=ga4&range=custom&from=2026-11-01&to=2026-11-30');
});

test('two presets match by name, two custom ranges by their days', () => {
    assert.equal(sameRange({ preset: '28d' }, { preset: '28d', from: '2026-11-18', to: '2026-12-15' }), true);
    assert.equal(sameRange({ preset: '7d' }, { preset: '28d' }), false);
    assert.equal(sameRange({ preset: 'custom', from: '2026-11-01', to: '2026-11-30' }, { preset: 'custom', from: '2026-11-01', to: '2026-11-29' }), false);
    assert.equal(sameRange(null, { preset: '28d' }), false);
});

// The screens read these choices from the address, not from screen memory (pinned as text, like access-on-screen).
const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), 'utf8');

test('each chosen screen keeps its choice in the address', () => {
    const cases = [
        ['components/shippingProduction.jsx', ["useQueryChoice('group')", "useQueryChoice('stage')", 'offeredChoice(d.groups']],
        ['views/Shipping.jsx', ["useQueryChoice('period'", "useQueryChoice('check')", "sp.get('order')", 'offeredChoice(ex.types.map((t) => t.key), chosenKind)', "brandOf(sp.get('order_brand'))"]],
        ['views/Cro.jsx', ["useQueryChoice('lp_view'"]],
        ['components/croLanding.jsx', ["useQueryChoice('lp_by'", "useQueryChoice('lp_type')", "useQueryChoice('lp_sort'", 'offeredChoice(types, chosenType)']],
        ['views/Home.jsx', ["useQueryChoice('period'"]],
        ['components/instagramCalendar.jsx', ["useQueryChoice('show'", "useQueryChoice('view'"]],
        ['components/Shell.jsx', ['useRangeInAddress(pathname, query)']],
    ];
    for (const [file, needles] of cases)
        for (const n of needles)
            assert.ok(read(file).includes(n), `${file} should use ${n}`);
});

test('the Shipping order panel closes with Back, not by forgetting it', () => {
    assert.ok(read('views/Shipping.jsx').includes('closeStep(next)'));
    assert.ok(!read('views/Shipping.jsx').includes('setOpen('));
});

const NOV = { preset: 'custom', from: '2026-11-01', to: '2026-11-30' };
const LAST_28 = { preset: '28d', from: '2026-11-18', to: '2026-12-15' };

test('a link naming another date range selects it', () => {
    assert.deepEqual(rangeStep('range=custom&from=2026-11-01&to=2026-11-30', LAST_28), { adopt: NOV });
    assert.deepEqual(rangeStep('tab=ga4&range=7d', LAST_28), { adopt: { preset: '7d' } });
});

test('an SEO address naming no range gets the range on screen; one naming it needs nothing', () => {
    assert.deepEqual(rangeStep('tab=ga4&brand=all', LAST_28), { write: 'tab=ga4&brand=all&range=28d' });
    assert.equal(rangeStep('range=28d', LAST_28), null);
});

// Back keeps the date range on screen (owner, 18 Dec 2026: "Keep the SEO date range on Back too").
test('Back to a step that showed another date range keeps the range on screen and writes it into that step', () => {
    assert.deepEqual(keptRangeStep('range=7d&brand=cpc', NOV), { write: 'range=custom&brand=cpc&from=2026-11-01&to=2026-11-30' });
    assert.deepEqual(keptRangeStep('range=custom&from=2026-11-01&to=2026-11-30', LAST_28), { write: 'range=28d' });
});

test('Back to a step with no range, or the same range, keeps the range on screen', () => {
    assert.deepEqual(keptRangeStep('tab=ga4', LAST_28), { write: 'tab=ga4&range=28d' });
    assert.equal(keptRangeStep('range=28d', LAST_28), null);
});

test('the frame keeps the date range on a step reached with Back or Forward, and takes it only from a link', () => {
    assert.match(read('lib/app.jsx'), /cameThroughHistory\(\) \? keptRangeStep\(here, rangeNow\.current\) : rangeStep\(here, rangeNow\.current\)/);
});
