// Run with: node --test tests/work-figures.test.mjs   (from the frontend folder; no packages needed)
// The work lists' figures (src/lib/workFigures.js, owner 10 Dec 2026): money in rupees, the funnel's address and the
// orders the brief cards can be sorted in.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { BRIEF_SORTS, FORMULA, funnelPath, rupees, sortBriefs } from '../src/lib/workFigures.js';

test('a dollar figure shows in rupees at the day rate, in the Indian grouping', () => {
    assert.equal(rupees(1200, 88), '₹1,05,600');
    assert.equal(rupees(0, 88), '₹0');
});

test('no rupee figure is made up without a figure or a rate', () => {
    assert.equal(rupees(null, 88), null);
    assert.equal(rupees(undefined, 88), null);
    assert.equal(rupees(1200, null), null);
    assert.equal(rupees(1200, 0), null);
});

test('the hook and hold tooltips name the sheet formulas', () => {
    assert.match(FORMULA.hook, /25% of the video ÷ impressions/);
    assert.match(FORMULA.hold, /ThruPlays .*÷ impressions/);
});

test('a funnel address names one ad set, or its ads in a fixed order so the same group is read once', () => {
    assert.equal(funnelPath({ brand: 'ridhi', days: 7, adSet: '120' }), '/ads/plan/funnel?brand=ridhi&days=7&ad_set=120');
    assert.equal(funnelPath({ brand: 'cpc', days: 30, ads: ['9', '1'] }), funnelPath({ brand: 'cpc', days: 30, ads: ['1', '9'] }));
    assert.equal(funnelPath({ brand: 'cpc', days: 30, ads: ['9', '1'] }), '/ads/plan/funnel?brand=cpc&days=30&ads=1%2C9');
    assert.equal(funnelPath({ brand: 'cpc', days: 7, ads: [] }), '/ads/plan/funnel?brand=cpc&days=7');
});

const block = (code, o = {}) => ({
    code, priority: 1, hooks_tested: 0,
    results: { lifetime: { purchases: 0, roas: null }, creative: null, last_30: { purchases: 0, roas: null } }, ...o,
});

test('the brief cards keep the sheet order by default, with rows from the other format last', () => {
    const blocks = [block('X', { cross: true, priority: 1 }), block('B', { priority: 2 }), block('A', { priority: 1 })];
    assert.deepEqual(sortBriefs(blocks).map((b) => b.code), ['A', 'B', 'X']);
});

test('sorting by purchases counts the creative with all its copies', () => {
    const blocks = [
        block('A', { results: { lifetime: { purchases: 50 }, creative: { purchases: 60 }, last_30: {} } }),
        block('B', { results: { lifetime: { purchases: 6 }, creative: { purchases: 144 }, last_30: {} } }),
    ];
    assert.deepEqual(sortBriefs(blocks, 'purchases').map((b) => b.code), ['B', 'A']);
});

test('sorting by ROAS puts a card with no 30-day ROAS last', () => {
    const blocks = [block('A'), block('B', { results: { lifetime: {}, last_30: { roas: 0 } } }), block('C', { results: { lifetime: {}, last_30: { roas: 2.4 } } })];
    assert.deepEqual(sortBriefs(blocks, 'roas').map((b) => b.code), ['C', 'B', 'A']);
});

test('fewest hooks tested first, ties in the server order; the list given is not changed', () => {
    const blocks = [block('A', { hooks_tested: 3 }), block('B', { hooks_tested: 0 }), block('C', { hooks_tested: 0 })];
    assert.deepEqual(sortBriefs(blocks, 'hooks').map((b) => b.code), ['B', 'C', 'A']);
    assert.deepEqual(blocks.map((b) => b.code), ['A', 'B', 'C']);
});

test('an unknown order falls back to the sheet order; every offered order works', () => {
    const blocks = [block('B', { priority: 2 }), block('A')];
    assert.deepEqual(sortBriefs(blocks, 'nonsense').map((b) => b.code), ['A', 'B']);
    for (const s of BRIEF_SORTS) assert.equal(sortBriefs(blocks, s.key).length, 2);
});

test('an empty list sorts to an empty list', () => {
    assert.deepEqual(sortBriefs([], 'purchases'), []);
});
