// Run with: node --test tests/   (from the frontend folder; no packages needed)
// Shipping > In production (owner, 7 Dec 2026): the sidebar entry, the group filter and the demo answer.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';
import { PRODUCTION_STEP_TONE, ordersInGroup } from '../src/lib/shipping.js';
import { NAV, hrefOf, tabLabel } from '../src/lib/routes.mjs';

const GROUPS = ['0_4', '5_8', '9_12', '13_plus'];

test('the sidebar opens In production right after the Shipping overview', () => {
    const items = NAV.find((e) => e.id === 'shipping').items;
    assert.deepEqual(items.slice(0, 2).map((i) => i.tab), ['overview', 'production']);
    assert.equal(hrefOf(items[1]), '/shipping?tab=production');
    assert.equal(tabLabel('/shipping', 'production'), 'In production');
});

test('choosing a group shows only its orders; no group shows them all', () => {
    const orders = [{ order: 'a', group: '0_4' }, { order: 'b', group: '13_plus' }, { order: 'c', group: '0_4' }];
    assert.deepEqual(ordersInGroup(orders, '0_4').map((o) => o.order), ['a', 'c']);
    assert.deepEqual(ordersInGroup(orders, '').map((o) => o.order), ['a', 'b', 'c']);
    assert.deepEqual(ordersInGroup([], '5_8'), []);
});

test('the demo answers like the server: every order in one group, longest waiting first', async () => {
    resetDemo();
    const d = await demoRequest('GET', '/shipping/production');
    assert.equal(d.source.state, 'ok');
    assert.equal(d.enabled, true);
    assert.deepEqual(d.groups.map((g) => g.key), GROUPS);
    assert.equal(d.groups.reduce((t, g) => t + g.count, 0), d.total);
    assert.equal(d.orders.length, d.total);
    for (const g of GROUPS) assert.ok(d.groups.find((x) => x.key === g).count > 0, `the demo shows some ${g}`);
    const days = d.orders.map((o) => o.days);
    assert.deepEqual(days, [...days].sort((a, b) => b - a));
    assert.ok(d.orders.some((o) => o.partial) && d.orders.some((o) => o.stage === 'with_amazon'));
    assert.ok(d.orders.every((o) => o.journey.at(-1).key === 'waiting' && o.journey[0].key === 'placed'));
});

test('the demo shows production steps and flags the way the server sends them', async () => {
    resetDemo();
    const d = await demoRequest('GET', '/shipping/production');
    assert.equal(d.stepsShown, true);
    const steps = d.orders.filter((o) => o.step);
    assert.ok(steps.length && d.orders.some((o) => o.step === null), 'some orders are in the ERP, some are not');
    for (const o of steps) {
        assert.ok(o.step in PRODUCTION_STEP_TONE, `${o.step} has a colour`);
        assert.ok(o.stepLabel);
        assert.equal(o.journey.some((s) => s.key === 'step'), Boolean(o.stepAt), 'a step with a time is in the journey, one without is not');
    }
    assert.ok(d.orders.some((o) => o.printer) && d.orders.some((o) => o.outOfStock));
    assert.ok(d.orders.every((o) => o.journey.at(-1).key === 'waiting' && o.journey[0].key === 'placed'));
});

test('every production step the server can send has a colour', () => {
    const server = ['no_step', 'planned', 'fabric_ready', 'cutting', 'stitching', 'qc', 'press', 'ready'];
    assert.deepEqual(Object.keys(PRODUCTION_STEP_TONE), server);
});

test('the demo shows only the chosen brand', async () => {
    resetDemo();
    const r = await demoRequest('GET', '/shipping/production?brand=ridhi');
    assert.ok(r.total > 0 && r.orders.every((o) => o.brand === 'ridhi'));
    const all = await demoRequest('GET', '/shipping/production');
    assert.ok(all.total > r.total);
});
