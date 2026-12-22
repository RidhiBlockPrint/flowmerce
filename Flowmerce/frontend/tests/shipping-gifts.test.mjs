// Run with: node --test tests/shipping-gifts.test.mjs   (from the frontend folder; no packages needed)
// Shipping > Shipments > Gift items (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md, 2.4): gifts to creators
// have a list of their own and never sit among customers' orders.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { beforeEach, test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';
import { chipsShown, giftItemsOn, giftWhere } from '../src/lib/shipping.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');
const view = read('../src/views/Shipping.jsx');
const list = read('../src/components/shippingGifts.jsx');
const keys = (me) => chipsShown(me).map((c) => c.key);
const get = (p) => demoRequest('GET', p);

beforeEach(() => resetDemo());

test('the Gift items filter shows only while the server has it on', () => {
    assert.ok(keys({ pagesOff: [] }).includes('gifts'));
    assert.ok(!keys({ pagesOff: ['shippingGifts'] }).includes('gifts'));
    assert.equal(giftItemsOn({ pagesOff: ['shippingGifts'] }), false);
    assert.ok(keys({ pagesOff: ['shippingGifts'] }).includes('delivered'), 'the other switched filter is its own matter');
    assert.ok(!keys({ pagesOff: ['shippingJourney'] }).includes('delivered'));
});

test('a found gift says whose it is, where it is and who carries it', () => {
    const parcels = [{ carrier: 'USPS' }, { carrier: 'USPS' }, { carrier: 'UPS' }, { carrier: '' }];
    assert.equal(giftWhere({ handle: 'linen.home', state: 'shipped', parcels }), 'Gift to @linen.home: Shipped · USPS, UPS');
    assert.equal(giftWhere({ handle: null, state: 'delivered', parcels: [] }), 'Gift to a removed creator: Delivered');
});

test('the Gift items filter never asks for customer shipments, and the other filters never ask for gifts', () => {
    assert.doesNotMatch(list, /shipping\/shipments/);
    assert.equal((list.match(/useApi\(/g) ?? []).length, 1, 'one request');
    assert.match(view, /if \(sp\.get\('cat'\) !== 'gifts'\) return <OrderShipments/);
    assert.doesNotMatch(view, /shipping\/gifts/);
});

test('switched off meanwhile, the list says so instead of showing no gifts', () => {
    assert.match(list, /!q\.data\.enabled \? <GiftItemsOff\/>/);
});

test('no money is on the Gift items list', () => {
    assert.doesNotMatch(list, /_cents|moneyText|fmtMoney/);
});

test('a gift sent in the demo is on the gift list and changes no customer list or figure', async () => {
    const customers = async () => JSON.stringify([(await get('/shipping/shipments?size=200')).total, (await get('/shipping/summary')).kpis, (await get('/shipping/checks')).counts]);
    const before = await customers();
    assert.equal((await get('/shipping/gifts')).total, 0);
    const [round] = (await get('/instagram/gift-orders/rounds')).rounds.filter((r) => r.prints);
    const size = (await get(`/instagram/gift-orders/choices?round=${round.id}`)).choices[0];
    const { order } = await demoRequest('POST', '/instagram/gift-orders/send', { id: 'g1', collab_id: round.id, speed: 'Standard', note: 'Enjoy',
        items: [{ variant_id: size.variant_id, seller_sku: size.seller_sku, quantity: 1 }],
        address: { name: 'A', line1: '1 Test St', city: 'Austin', state: 'TX', zip: '78701' } });

    const listed = await get('/shipping/gifts');
    assert.deepEqual(listed.gifts.map((g) => g.number), [order.order_ref]);
    assert.doesNotMatch(JSON.stringify(listed), /Test St|_cents/);
    assert.equal((await get('/shipping/gifts?q=nothing-like-it')).total, 0);
    assert.equal(await customers(), before);

    await demoRequest('POST', '/instagram/gift-orders/g1/cancel', { version: 1 });
    assert.equal((await get('/shipping/gifts')).total, 0, 'a cancelled gift leaves the list');
});
