// Run with: node --test tests/cro-batch2.test.mjs   (from the frontend folder; no packages needed)
// CRO batch 2: the display helpers for landing pages, site health, payments and the best-hours grid (src/lib/cro.js),
// and the demo answers for the new /api/cro/... routes (same shapes as modules/cro/api.py).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { RATING, TABS, HOUR_DAYS, VITALS, fmtHour, fmtVital, heatLevel, hourRows, hourTime, readable } from '../src/lib/cro.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);

test('vitals read the way people say them', () => {
    assert.equal(fmtVital('lcp', 1416), '1.42 s');
    assert.equal(fmtVital('inp', 128.4), '128 ms');
    assert.equal(fmtVital('cls', 0.123), '0.13');   // rounded up since 10 Dec 2026 (lib/speed.js)
    assert.equal(fmtVital('lcp', null), '—');
    assert.deepEqual(VITALS.map((v) => v.key), ['lcp', 'inp', 'cls']);
    assert.ok(RATING.good && RATING.needs_improvement && RATING.poor);
});

test("Shopify's machine labels become words", () => {
    assert.equal(readable('shopify_pay'), 'Shop Pay');
    assert.equal(readable('credit_card'), 'Credit card');
    assert.equal(readable('social'), 'Social');
    assert.equal(readable(''), 'Other');
    assert.equal(readable(null), 'Other');
});

test('heat levels compare a cell with the average; too few visits stay blank', () => {
    assert.equal(heatLevel(null, 2), null);
    assert.equal(heatLevel(2, 0), null);
    assert.deepEqual([0.5, 1.5, 2, 2.8, 4].map((v) => heatLevel(v, 2)), [0, 1, 2, 3, 4]);
});

/** A week of cells: `rate` and `sessions` by (weekday, hour). */
const week = (rate, sessions = () => 100) => ({ metric: 'cvr', cells: Array.from({ length: 168 }, (_, i) => {
    const weekday = Math.floor(i / 24), hour = i % 24, s = sessions(weekday, hour);
    return { weekday, hour, sessions: s, orders: (s * rate(weekday, hour)) / 100 };
}) });
const ALL = HOUR_DAYS[0].days;

test('the hours add up the chosen weekdays; the bands are against the average', () => {
    const { average, hours } = hourRows(week((w, h) => (h >= 19 && h <= 22 ? 4 : h < 7 ? 1 : 2)), ALL);
    assert.equal(hours.length, 24);
    assert.ok(Math.abs(average - (4 * 4 + 7 * 1 + 13 * 2) / 24) < 1e-9);
    assert.equal(hours[20].sessions, 700);
    assert.deepEqual([hours[3].band, hours[12].band, hours[20].band], ['low', 'mid', 'high']);
    const weekend = hourRows(week((w) => (w >= 5 ? 3 : 1)), HOUR_DAYS[2].days);
    assert.ok(Math.abs(weekend.average - 3) < 1e-9 && weekend.hours[0].sessions === 200);
});

test('an hour with too few sessions has no rate and is never the best or worst', () => {
    // hour 4: 19 sessions a weekday and a wild rate; 20 a weekday is enough
    const few = hourRows(week((w, h) => (h === 4 ? 50 : h === 9 ? 3 : 2), (w, h) => (h === 4 ? 19 : 20)), ALL);
    assert.deepEqual([few.hours[4].value, few.hours[4].band], [null, null]);
    assert.notEqual(few.hours[5].value, null);
    assert.equal(hourTime(few.hours, 1).from, 9);
    const none = hourRows(week(() => 2, () => 0), ALL);
    assert.equal(none.average, 0);
    assert.equal(hourTime(none.hours, 1), null);
});

test('best and worst time: the whole run of hours, also over midnight; one hour when it is only about average', () => {
    const time = (rate, want) => { const t = hourTime(hourRows(week(rate), ALL).hours, want); return t && [t.from, t.to, Math.round(t.value * 100) / 100]; };
    const day = (w, h) => (h >= 19 && h <= 22 ? 4 : h < 7 ? 1 : 2);
    assert.deepEqual(time(day, 1), [19, 23, 4]);
    assert.deepEqual(time(day, -1), [0, 7, 1]);
    assert.deepEqual(time((w, h) => (h >= 22 || h < 2 ? 4 : 2), 1), [22, 2, 4]);   // 22:00 to 02:00
    assert.deepEqual(time((w, h) => (h === 23 ? 4 : 2), 1), [23, 0, 4]);
    assert.deepEqual(time((w, h) => (h === 10 ? 2.1 : 2), 1), [10, 11, 2.1]);   // a flat day: no long "best time"
    assert.equal(time(() => 2, 1), null);   // all the same: no best, no worst
});

test('without Shopify\'s hourly visits the graph shows orders', () => {
    const { average, hours } = hourRows({ metric: 'orders', cells: week(() => 0).cells.map((c) => ({ ...c, sessions: 0, orders: c.hour === 20 ? 5 : 1 })) }, ALL);
    assert.deepEqual([hours[20].value, hours[0].value], [35, 7]);
    assert.ok(Math.abs(average - (35 + 23 * 7) / 24) < 1e-9);
    assert.deepEqual(hourTime(hours, 1), { from: 20, to: 21, value: 35 });
    assert.equal(fmtHour(7), '07:00');
});

test('the new tabs are on the CRO page', () => {
    const keys = TABS.map((t) => t.key);
    assert.ok(keys.includes('landing') && keys.includes('site'));
    assert.ok(keys.indexOf('landing') < keys.indexOf('checkout'));
});

test('demo answers every new route with the API shapes', async () => {
    resetDemo();
    const rel = (p) => get(`${p}?brand=ridhi`);
    const moved = await rel('/cro/traffic-changes');
    assert.ok(Array.isArray(moved.device) && Array.isArray(moved.channel) && moved.movers.length <= 3);
    assert.ok(moved.channel.every((r) => 'revenue_per_session' in r));
    const geo = await rel('/cro/geo');
    assert.ok(geo.countries.length && geo.us_states.length);
    const landing = await rel('/cro/landing-pages');
    assert.ok(landing.pages.some((p) => p.bounce_flag), 'one page is flagged so the warning shows in demo');
    const grids = await rel('/cro/landing-grids');
    assert.equal(grids.page_by_source.cells.length, grids.page_by_source.rows.length);
    const site = await rel('/cro/site-health');
    assert.ok(site.devices.Mobile.lcp.rating && site.search.top_terms.length);
    const trends = await rel('/cro/overview-trends');
    assert.ok(trends.aov.length && trends.channels.length);
    const extras = await rel('/cro/checkout-extras');
    assert.equal(extras.order_values.bars.length, 13);
    assert.ok(extras.payments.methods.length && extras.order_values.items.bars.length === 5);
    const heat = await get('/cro/buy-heatmap?brand=cpc&days=28');
    assert.equal(heat.cells.length, 7 * 24);
    assert.equal(heat.days, 28);
});

test('demo conversion has the device funnel and the overview has the visit tiles', async () => {
    resetDemo();
    const c = await get('/cro/conversion?brand=ridhi');
    assert.equal(c.funnel.all.sessions, c.total.sessions);
    assert.deepEqual(c.funnel.all.steps.map((s) => s.key), ['viewed_product', 'added_to_cart', 'reached_checkout', 'completed_checkout']);
    assert.ok(c.funnel.devices.length === 3 && c.baseline_funnel);
    const o = await get('/cro/overview?brand=ridhi&period=last7');
    assert.ok(o.metrics.sessions && o.metrics.revenue_per_session);
    const today = await get('/cro/overview?brand=ridhi&period=today');
    assert.equal(today.metrics.revenue_per_session, undefined);   // today has revenue but no visits yet
});
