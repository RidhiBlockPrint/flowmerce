// Run with: node --test tests/cro-journey.test.mjs   (from the frontend folder; no packages needed)
// CRO 2026-12-11 (docs/plans/cro-journey.md): Page attention and the Visitor journey. The words and formats the two views
// use (lib/cro.js), and the demo answers they read, in the same shape as /api/cro/page-attention and /api/cro/journey.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ATTENTION_DEVICES, ATTENTION_PROBLEMS, attentionRows, minutesText, pageAddress, secondsText, shareText } from '../src/lib/cro.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);

test('a share of visits reads as a whole percent, nothing as a dash', () => {
    assert.equal(shareText(0.175), '18%');
    assert.equal(shareText(0.0444, 1), '4.4%');
    assert.equal(shareText(0), '0%');
    assert.equal(shareText(1), '100%');
    for (const none of [null, undefined, Number.NaN]) assert.equal(shareText(none), '—');
});

test('seconds read as seconds under a minute and minutes past it, rounded once', () => {
    assert.equal(secondsText(0), '0 s');
    assert.equal(secondsText(45.4), '45 s');
    assert.equal(secondsText(59.4), '59 s');
    assert.equal(secondsText(59.6), '1 min 0 s');   // never "60 s"
    assert.equal(secondsText(60), '1 min 0 s');
    assert.equal(secondsText(125), '2 min 5 s');
    assert.equal(secondsText(null), '—');
});

test('minutes keep one decimal', () => {
    assert.equal(minutesText(2.8), '2.8 min');
    assert.equal(minutesText(0), '0.0 min');
    assert.equal(minutesText(null), '—');
});

test("a page's address is built on the store's web address", () => {
    assert.equal(pageAddress('ridhi.example', '/collections/quilts'), 'https://ridhi.example/collections/quilts');
    assert.equal(pageAddress('', '/'), '/');
});

test('script errors are listed last: shown, never ranked', () => {
    assert.deepEqual(ATTENTION_PROBLEMS.map((p) => p.key), ['quick_backs', 'rage_clicks', 'dead_clicks', 'script_errors']);
    assert.deepEqual(ATTENTION_DEVICES.map((d) => d.key), ['all', 'mobile', 'desktop', 'tablet']);
});

const pg = (path, all, mobile) => ({ path, devices: { all, mobile } });
const fig = (visits, quick, errors = 0) => ({ visits, problems: { quick_backs: { rate: quick }, rage_clicks: { rate: 0 }, dead_clicks: { rate: null }, script_errors: { rate: errors } } });

test('each device ranks its own pages; too few visits on it go last without a rank', () => {
    const pages = [pg('/a', fig(100, 0.4), fig(10, 0.9)), pg('/b', fig(100, 0.1), fig(60, 0.5)), pg('/c', fig(100, 0.2, 1), fig(30, 0.2)), pg('/d', fig(100, 0.2), fig(29, 0.8))];
    assert.deepEqual(attentionRows(pages, 'all', 30).map((r) => r.path), ['/a', '/c', '/d', '/b']);   // script errors never rank; ties by path
    const phones = attentionRows(pages, 'mobile', 30);
    assert.deepEqual(phones.map((r) => r.path), ['/b', '/c', '/d', '/a']);   // 30 ranks, 29 does not; few: busiest first
    assert.deepEqual(phones.map((r) => r.few), [false, false, true, true]);
});

test('the demo page attention has every device for every page, worst first', async () => {
    resetDemo();
    const d = await get('/cro/page-attention?brand=ridhi');
    assert.equal(d.days, 7);
    assert.ok(d.pages.length > 0);
    for (const p of d.pages) for (const k of ATTENTION_DEVICES) assert.ok(p.devices[k.key], `${p.path} ${k.key}`);
    const worst = (p) => Math.max(...['quick_backs', 'rage_clicks', 'dead_clicks'].map((k) => p.devices.all.problems[k].rate ?? 0));
    const order = d.pages.map(worst);
    assert.deepEqual(order, [...order].sort((a, b) => b - a));
    assert.ok(d.clarity.heatmaps.startsWith('https://clarity.microsoft.com/projects/view/'));
});

test('the demo journey has the whole store, phones first, and an estimate that is never negative', async () => {
    resetDemo();
    const { journey: j } = await get('/cro/journey?brand=cpc');
    assert.equal(j.devices[0].name, 'mobile');
    for (const r of [j.all, ...j.devices, ...j.landing_pages]) {
        assert.ok(r.checkout_min === null || r.checkout_min >= 0, r.name);
        assert.ok(r.order_rate <= r.checkout_rate && r.checkout_rate <= r.cart_rate, r.name);
    }
});

test('drop points carry the Clarity links for the Why card', async () => {
    resetDemo();
    const d = await get('/cro/drop-points?brand=ridhi');
    assert.ok(d.clarity.recordings.endsWith('/impressions'));
    assert.equal(d.home, 'ridhi.example');
});
