// Run with: node --test tests/cro-batch3.test.mjs   (from the frontend folder; no packages needed)
// CRO batch 3 and the approved screens: Site health (next to the Overview since 10 Dec 2026), Recommendations and Experiments, recommendation
// status, experiments, the free-shipping amount, and the demo answers the new screens read (same shapes as the API).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { TABS } from '../src/lib/cro.js';
import { NAV, pagesOf } from '../src/lib/routes.mjs';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);

test('Site health comes right after the Overview (owner, 10 Dec 2026), then the Action plan and Experiments', () => {
    const adv = TABS.filter((t) => t.advanced).map((t) => t.key);
    assert.ok(!adv.includes('site') && !adv.includes('landing') && !adv.includes('overview') && !adv.includes('recommendations') && !adv.includes('experiments'));
    // Team tasks sit right under the Action plan (managers, 10 Dec 2026; hidden while CRO_TEAM_TASKS is off).
    assert.deepEqual(TABS.slice(0, 5).map((t) => t.key), ['overview', 'site', 'recommendations', 'tasks', 'experiments']);
    // The sidebar (owner, 16 Dec 2026): four everyday pages on top, Site health the fourth; Landing pages in a group.
    const cro = NAV.find((e) => e.id === 'cro');
    // Team tasks fold under the Action plan (owner, 16 Dec 2026), so the order of the pages stays the same.
    assert.deepEqual(pagesOf(cro.items).map((i) => i.tab), ['overview', 'recommendations', 'tasks', 'experiments', 'site']);
    assert.ok(!cro.advanced.some((i) => i.tab === 'site'));
    assert.ok(cro.groups.find((g) => g.id === 'drop').items.some((i) => i.tab === 'landing'));
});

test('recommendations are ranked by impact, and a status sticks', async () => {
    resetDemo();
    const r = await get('/cro/recommendations?brand=ridhi');
    const est = r.recommendations.filter((x) => x.impact !== null).map((x) => x.impact);
    assert.deepEqual(est, [...est].sort((a, b) => b - a));
    assert.equal(r.recommendations.at(-1).impact, null);   // checks without an estimate come last
    for (const x of r.recommendations) assert.ok(x.key && x.action && x.status === 'open' && Array.isArray(x.evidence_list), x.key);
    const key = r.recommendations[0].key;
    await demoRequest('POST', '/cro/recommendations/status?brand=ridhi', { key, status: 'done' });
    const again = await get('/cro/recommendations?brand=ridhi');
    assert.equal(again.recommendations.find((x) => x.key === key).status, 'done');
    assert.ok(again.total_open_impact < r.total_open_impact);
    await assert.rejects(demoRequest('POST', '/cro/recommendations/status?brand=ridhi', { key, status: 'finished' }), (e) => e.status === 400);
});

test('experiments: results, tiles, add, edit and delete', async () => {
    resetDemo();
    const list = await get('/cro/experiments?brand=ridhi');
    assert.equal(list.summary.total, 3);
    const states = Object.fromEntries(list.experiments.map((e) => [e.metric, e.result.state]));
    assert.deepEqual(states, { conversion_rate: 'running', aov: 'finished', bounce_rate: 'planned' });
    const running = list.experiments.find((e) => e.metric === 'conversion_rate').result;
    assert.ok(running.before_n > 0 && running.during_n > 0 && running.change_unit === 'pts');
    const made = await demoRequest('POST', '/cro/experiments?brand=ridhi', { name: 'Test', hypothesis: 'Lifts it', metric: 'aov', start_date: '2026-01-01', page_path: '/x' });
    assert.equal(made.page_path, null);   // order value is for the whole store
    const edited = await demoRequest('PATCH', `/cro/experiments/${made.id}?brand=ridhi`, { name: 'Test 2', hypothesis: 'Lifts it', metric: 'conversion_rate', start_date: '2026-01-01' });
    assert.equal(edited.name, 'Test 2');
    await demoRequest('DELETE', `/cro/experiments/${made.id}?brand=ridhi`);
    assert.equal((await get('/cro/experiments?brand=ridhi')).summary.total, 3);
    await assert.rejects(demoRequest('POST', '/cro/experiments?brand=ridhi', { name: '', hypothesis: 'x', metric: 'aov', start_date: '2026-01-01' }), (e) => e.status === 400);
});

test('the free-shipping amount is saved per store and marks the order values', async () => {
    resetDemo();
    await demoRequest('PATCH', '/cro/settings?brand=cpc', { free_shipping_threshold: 75 });
    assert.equal((await get('/cro/settings?brand=cpc')).free_shipping_threshold, 75);
    const c = await get('/cro/checkout-extras?brand=cpc');
    assert.equal(c.order_values.threshold, 75);
    assert.ok(c.order_values.bars.some((b) => b.near_threshold));
    assert.ok(c.previous_order_values && c.payments.previous_methods.length);
    await assert.rejects(demoRequest('PATCH', '/cro/settings?brand=cpc', { free_shipping_threshold: -1 }), (e) => e.status === 400);
});

test('the screens get the comparison days and the grid totals they draw', async () => {
    resetDemo();
    const conv = await get('/cro/conversion?brand=ridhi');
    assert.equal(conv.baseline_trend.length, conv.trend.length);
    const g = await get('/cro/landing-grids?brand=ridhi');
    const grid = g.page_by_source;
    assert.equal(grid.row_totals.length, grid.rows.length);
    assert.equal(grid.column_totals.length, grid.columns.length);
    for (const k of ['conversion_rate', 'added_to_cart_rate', 'bounce_rate']) assert.ok(k in grid.total, k);
});

test('marking an action done follows its result as an experiment, once', async () => {
    resetDemo();
    const r = await get('/cro/recommendations?brand=ridhi');
    const rec = r.recommendations.find((x) => x.key.startsWith('landing_fix:'));
    const track = { metric: 'conversion_rate', page_path: '/collections/quilts', title: rec.title, hypothesis: 'Visitors leave at once.', days: 14 };
    const res = await demoRequest('POST', '/cro/recommendations/status?brand=ridhi', { key: rec.key, status: 'done', track });
    assert.equal(res.tracking.state, 'tracking');
    const ex = await get('/cro/experiments?brand=ridhi');
    const fix = ex.experiments.find((e) => e.rec_key === rec.key);
    assert.ok(fix && fix.name.startsWith('Fix: ') && fix.page_path === '/collections/quilts' && fix.result.state === 'planned');
    assert.ok('won_value' in ex.summary && 'count' in ex.summary.won_value);
    const again = await demoRequest('POST', '/cro/recommendations/status?brand=ridhi', { key: rec.key, status: 'done', track });
    assert.equal(again.tracking.state, 'already_tracked');
    const plain = await demoRequest('POST', '/cro/recommendations/status?brand=ridhi', { key: rec.key, status: 'open' });
    assert.equal(plain.tracking, null);
});
