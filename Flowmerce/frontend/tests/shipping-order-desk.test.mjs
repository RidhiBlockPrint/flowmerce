// Run with: node --test tests/shipping-order-desk.test.mjs   (from the frontend folder; no packages needed)
// The Shipping order desk (owner, 12 Dec 2026): In production's stage filters, the Delivered chip and the order search
// appear only while SHIPPING_ORDER_JOURNEY is on (the server lists "shippingJourney" in pagesOff while it is off).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CHIPS, PRODUCTION_ASK, PRODUCTION_OUTCOMES, SCANS_SHOWN, amazonStockText, carrierWord, indiaStockText, journeyOn, newestFirst, ordersShown } from '../src/lib/shipping.js';

const orders = [
    { order: '#1', group: '0_4', filters: ['cutting'] },
    { order: '#2', group: '0_4', filters: ['not_started'] },
    { order: '#3', group: '13_plus', filters: ['cutting', 'printer'] },
    { order: '#4', group: '13_plus' },
];
const shown = (group, filter) => ordersShown(orders, group, filter).map((o) => o.order);

test('no group and no filter shows every waiting order', () => {
    assert.deepEqual(shown('', ''), ['#1', '#2', '#3', '#4']);
});

test('a stage filter shows only the orders in that stage', () => {
    assert.deepEqual(shown('', 'cutting'), ['#1', '#3']);
    assert.deepEqual(shown('', 'not_started'), ['#2']);
});

test('the age group and the stage filter work together', () => {
    assert.deepEqual(shown('13_plus', 'cutting'), ['#3']);
    assert.deepEqual(shown('0_4', 'printer'), []);
});

test('an order the server gave no filters is only in the unfiltered list', () => {
    assert.deepEqual(shown('13_plus', ''), ['#3', '#4']);
    assert.deepEqual(shown('13_plus', 'qc'), []);
});

test('the desk is on unless the server lists it as switched off', () => {
    assert.equal(journeyOn({ pagesOff: [] }), true);
    assert.equal(journeyOn({ pagesOff: ['shippingProduction'] }), true);
    assert.equal(journeyOn({ pagesOff: ['shippingJourney'] }), false);
    assert.equal(journeyOn(undefined), true);   // the demo has no pagesOff: everything on
});

test('the Delivered chip is the only chip that waits for the desk', () => {
    assert.deepEqual(CHIPS.filter((c) => c.journey).map((c) => c.key), ['delivered']);
});

test('the four production actions, and Moved and On hold ask where or why', () => {
    assert.deepEqual(PRODUCTION_OUTCOMES.map(([k]) => k), ['cancelled', 'refunded', 'moved', 'on_hold']);
    assert.deepEqual(Object.keys(PRODUCTION_ASK).sort(), ['moved', 'on_hold']);
});

// Stock on the order journey (owner, 12 Dec 2026): every figure says how old it is; not listed is not "0 in stock".
test('India stock says its status and the date of the copy', () => {
    assert.equal(indiaStockText({ qty: 12, pack: 1, pieces: 12, status: 'Listed', rows: 1, asOf: '2026-11-14T10:00:00Z' }),
        '12 in stock · listing: Listed · as of 14 Nov 2026');
    assert.equal(indiaStockText({ qty: 0, pack: 1, pieces: 0, status: '', rows: 1, asOf: '2026-11-14T10:00:00Z' }), '0 in stock · as of 14 Nov 2026');
});

test('an item sold in sets says the set size and the loose pieces', () => {
    assert.equal(indiaStockText({ qty: 3, pack: 4, pieces: 14, status: 'Listed', rows: 1, asOf: '2026-11-14T10:00:00Z' }),
        '3 in stock (sets of 4, 14 pieces) · listing: Listed · as of 14 Nov 2026');
});

test('Amazon stock says ready, on the way and reserved, with its date', () => {
    assert.equal(amazonStockText({ fulfillable: 5, inbound: 3, reserved: 1, rows: 1, asOf: '2026-12-11T08:00:00Z' }),
        '5 ready to send · 3 on the way · 1 reserved · as of 11 Dec 2026');
});

test('a figure added up from more than one stock row says so', () => {
    assert.equal(amazonStockText({ fulfillable: 5, inbound: 0, reserved: 0, rows: 2, asOf: '2026-12-11T08:00:00Z' }),
        '5 ready to send · 0 on the way · 0 reserved · added up from 2 stock rows · as of 11 Dec 2026');
});

test('a SKU a list does not hold is not found, never zero', () => {
    assert.equal(indiaStockText(null), 'Not in the India stock list');
    assert.equal(amazonStockText(null), 'Not found in Amazon stock');
});

test('a figure without a date says so', () => {
    assert.equal(indiaStockText({ qty: 4, pack: 1, pieces: 4, status: 'Listed', rows: 1, asOf: null }), '4 in stock · listing: Listed · date unknown');
});

// A parcel's tracking history shows its 5 newest scans until "Show all" (owner, 12 Dec 2026).
const scans = (n) => Array.from({ length: n }, (_, i) => ({ at: `2026-12-${String(i + 1).padStart(2, '0')}`, description: `Scan ${i + 1}` }));

test('a long tracking history starts with the 5 newest scans', () => {
    assert.equal(SCANS_SHOWN, 5);
    assert.deepEqual(newestFirst(scans(12)).slice(0, SCANS_SHOWN).map((e) => e.description), ['Scan 12', 'Scan 11', 'Scan 10', 'Scan 9', 'Scan 8']);
});

test('every scan is kept for Show all, and the list given is not changed', () => {
    const given = scans(3);
    assert.deepEqual(newestFirst(given).map((e) => e.description), ['Scan 3', 'Scan 2', 'Scan 1']);
    assert.equal(given[0].description, 'Scan 1');
    assert.equal(newestFirst(scans(12)).length, 12);
    assert.deepEqual(newestFirst(undefined), []);
});

test('a dispatched order is described by its carriers, not production', () => {
    assert.equal(carrierWord([{ carrier: 'FedEx', status: 'in_transit' }, { carrier: '', status: '' }]),
        'FedEx: in transit · Unknown carrier: no scan yet');
    assert.equal(carrierWord([]), '');
});
