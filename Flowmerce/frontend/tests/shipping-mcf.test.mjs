// Run with: node --test tests/   (from the frontend folder; no packages needed)
// Shipping > Send to Amazon (MCF), Dec 2026: the menu entry, the filters and words, and the demo answers.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';
import { arrivalText, cheapestSpeed, fmtCents, ordersFor, trackedFor, trackingLink } from '../src/lib/mcf.js';
import { NAV, hrefOf, moduleLists, tabLabel } from '../src/lib/routes.mjs';

test('Send to Amazon sits after Shipments and leaves the menu while switched off', () => {
    const ship = NAV.find((e) => e.id === 'shipping');
    const item = ship.items.find((i) => i.tab === 'mcf');
    assert.equal(hrefOf(item), '/shipping?tab=mcf');
    assert.equal(tabLabel('/shipping', 'mcf'), 'Send to Amazon');
    assert.equal(ship.items[ship.items.indexOf(item) - 1].tab, 'shipments');
    const labels = (off) => moduleLists(ship, () => true, off).items.map((i) => i.label);
    assert.ok(labels([]).includes('Send to Amazon'));
    assert.ok(!labels(['shippingMcf']).includes('Send to Amazon'));
});

test('filters pick orders by verdict and search by order, city or SKU', () => {
    const orders = [{ order: '#101', verdict: 'ready', city: 'Austin', lines: [{ sku: 'AB-1' }] },
        { order: '#102', verdict: 'part', city: 'Denver', lines: [{ sku: 'CD-2' }] },
        { order: '#103', verdict: 'no_sku', city: 'Miami', lines: [{ sku: null }] }];
    assert.deepEqual(ordersFor(orders, 'ready').map((o) => o.order), ['#101']);
    assert.deepEqual(ordersFor(orders, 'no_stock').map((o) => o.order), ['#103']);   // no SKU counts as not in stock
    assert.deepEqual(ordersFor(orders, 'all', '#102').map((o) => o.order), ['#102']);
    assert.deepEqual(ordersFor(orders, 'all', 'denv').map((o) => o.order), ['#102']);
    assert.deepEqual(ordersFor(orders, 'all', 'ab-1').map((o) => o.order), ['#101']);
    assert.deepEqual(ordersFor(undefined, 'all'), []);
    const tracked = [{ flag: 'late', needsAction: true }, { flag: 'waiting', needsAction: false }, { flag: 'delivered', needsAction: false }];
    assert.equal(trackedFor(tracked, 'needs').length, 1);
    assert.equal(trackedFor(tracked, 'moving').length, 1);
    assert.equal(trackedFor(tracked, 'all').length, 3);
});

test('money, dates, the cheapest speed and tracking links', () => {
    assert.equal(fmtCents(1010, 'USD'), '$10.10');
    assert.equal(fmtCents(0, 'USD'), '$0.00');
    assert.equal(fmtCents(null), '—');
    assert.equal(arrivalText(null, null), 'No date from Amazon');
    assert.equal(arrivalText('2026-12-20T00:00:00Z', '2026-12-20T05:00:00Z'), 'by 20 Dec');
    assert.equal(arrivalText('2026-12-18T00:00:00Z', '2026-12-20T00:00:00Z'), '18 Dec – 20 Dec');
    assert.equal(cheapestSpeed([{ speed: 'Priority', fulfillable: true, feeCents: 900 }, { speed: 'Standard', fulfillable: false, feeCents: 100 },
        { speed: 'Expedited', fulfillable: true, feeCents: 700 }]), 'Expedited');
    assert.equal(cheapestSpeed([]), '');
    assert.match(trackingLink('USPS', '9400 1'), /usps\.com.*9400%201/);
    assert.match(trackingLink('AMZL_US', 'TBA1'), /track\.amazon\.com/);
    assert.equal(trackingLink('UPS', ''), null);
});

test('the demo answers like the server, and a demo send turns the order to sent once', async () => {
    resetDemo();
    const d = await demoRequest('GET', '/shipping/mcf');
    assert.equal(d.enabled, true);
    assert.ok(d.counts.ready > 0 && d.counts.part > 0 && d.counts.sent > 0);
    assert.equal(d.counts.problems, d.tracked.filter((m) => m.needsAction).length);
    const ready = d.orders.find((o) => o.verdict === 'ready');
    const pv = await demoRequest('POST', '/shipping/mcf/preview', { store: ready.store, order: ready.order });
    assert.deepEqual(pv.options.map((o) => o.speed), ['Standard', 'Expedited', 'Priority']);
    await assert.rejects(demoRequest('POST', '/shipping/mcf/send', { store: ready.store, order: ready.order, speed: 'Standard' }));
    const r = await demoRequest('POST', '/shipping/mcf/send', { store: ready.store, order: ready.order, speed: 'Standard', confirm: true });
    assert.equal(r.state, 'sent');
    const again = await demoRequest('POST', '/shipping/mcf/send', { store: ready.store, order: ready.order, speed: 'Standard', confirm: true });
    assert.equal(again.state, 'already_sent');
    const after = await demoRequest('GET', '/shipping/mcf');
    assert.equal(after.orders.find((o) => o.order === ready.order).verdict, 'sent');
    const part = d.orders.find((o) => o.verdict === 'part');
    await assert.rejects(demoRequest('POST', '/shipping/mcf/send', { store: part.store, order: part.order, speed: 'Standard', confirm: true }));
    const t = await demoRequest('GET', `/shipping/mcf/track?store=${d.tracked[0].store}&id=${d.tracked[0].sfoId}`);
    assert.equal(t.sfoId, d.tracked[0].sfoId);
});

test('the page says how often Amazon stock is really read', () => {
    const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');
    const hours = Number(read('../../src/flowmerce/modules/sync/amazon.py').match(/^FBA_EVERY = (\d+) \* 3600/m)[1]);
    const said = read('../src/components/shippingMcf.jsx').match(/Amazon stock time not known'\} · updated every (\d+ \w+)/)[1];
    assert.equal(said, `${hours} hours`);
});
