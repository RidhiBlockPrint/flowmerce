/**
 * Demo answers for Instagram > Gift orders (owner, 21 and 22 Dec 2026; docs/plans/instagram-gift-orders.md,
 * instagram-gift-go-live.md), in the shapes the server sends (backend modules/instagram/gift_service.py, gift_send.py).
 * No Amazon anywhere: made-up sizes, stock, prices and fees; a "sent" gift is only marked so. The King has no price at
 * Amazon, so its price is typed. Like the server, a demo
 * save keeps no address and no packing-slip note: the demo saves its changes in this browser, so they never reach it.
 */
import { DemoError } from '../util.js';
import { answerTypedCost, totalsOf, typedCostAsked } from './instagramGiftResults.js';

const LIMITS = { speeds: ['Standard', 'Expedited', 'Priority'], default_speed: 'Standard', max_lines: 5, max_each: 3, note_limit: 750,
    field_limits: { name: 50, line1: 60, line2: 60, city: 50, state: 2, zip: 10, phone: 20 } };
const FEES = [['Standard', 845, 4, 6], ['Expedited', 1410, 2, 3], ['Priority', 2200, 1, 1]];
const PRICE_CENTS = 12999;
const SIZES = [['Queen', 4], ['King', 2], ['Twin', null]];
const ENDED = ['declined', 'no_reply', 'closed'];
const CODE = { ridhi: 'RBP', cpc: 'CPC' };
const PAGE_SIZE = 15;

const gifts = (db) => (db.instagramGifts ??= { orders: [] });
const rounds = (db) => db.instagramCreators?.collabs ?? [];
const creatorOf = (db, r) => db.instagramCreators?.creators.find((c) => c.id === r.creator_id);
const stageOf = (r) => Object.keys(r.stages ?? {}).filter((k) => r.stages[k]?.on).pop() ?? 'shortlisted';
const open = (db, r) => r.creator_id && !creatorOf(db, r)?.do_not_work && !r.archived && !ENDED.includes(stageOf(r));
const forBrand = (brand) => (r) => !brand || brand === 'all' || r.brand === brand;

function roundView(db, r) {
    return { id: r.id, brand: r.brand, round: r.round, handle: creatorOf(db, r)?.handle ?? null,
        stage: stageOf(r).replace(/_/g, ' ').replace(/^./, (s) => s.toUpperCase()), prints: (r.products ?? []).length };
}

function choices(r) {
    return (r.products ?? []).flatMap((p) => SIZES.map(([size, stock], i) => ({
        handle: p.id, product_title: p.title, variant_id: `${p.id}-${i}`, size, sku: `${p.id}-${size}`.toUpperCase(),
        seller_sku: stock === null ? null : `${p.id}-${size}`.toUpperCase(), fulfillable: stock, as_of: new Date(Date.now() - 3 * 3600e3).toISOString(),
        at_amazon: stock !== null,
    })));
}

function roundFor(db, id) {
    const r = rounds(db).find((x) => x.id === id);
    if (!r) throw new DemoError(404, 'That gift round was not found; reload the page.', 'not_found');
    if (!open(db, r)) throw new DemoError(400, `Round ${r.round}: no gift order, because the round has ended.`, 'bad_request');
    return r;
}

function orderView(db, o) {
    const r = rounds(db).find((x) => x.id === o.collab_id);
    return { ...o, round: r?.round ?? null, handle: r ? creatorOf(db, r)?.handle ?? null : null, units: o.items.reduce((n, x) => n + x.quantity, 0) };
}

const inDays = (n) => new Date(Date.now() + n * 86400e3).toISOString().slice(0, 10);

function checkedLines(r, body) {
    const a = body.address ?? {};
    if (!a.name || !a.line1 || !a.city || !/^[A-Za-z]{2}$/.test(a.state ?? '') || !/^\d{5}(-?\d{4})?$/.test(a.zip ?? '')) throw new DemoError(400, 'Check the delivery address: name, line 1, city, state and ZIP code.', 'bad_request');
    const sizes = choices(r);
    const items = (body.items ?? []).map((x) => {
        const c = sizes.find((s) => s.variant_id === x.variant_id && s.seller_sku === x.seller_sku);
        if (!c || (c.fulfillable ?? 0) < x.quantity) throw new DemoError(400, 'A size is not at Amazon in that quantity.', 'bad_request');
        return { product: c.product_title, handle: c.handle, variant_id: c.variant_id, size: c.size, seller_sku: c.seller_sku, quantity: x.quantity };
    });
    if (!items.length) throw new DemoError(400, 'Choose at least one size.', 'bad_request');
    return items;
}

const needNote = (body) => { if (!String(body.note ?? '').trim()) throw new DemoError(400, 'Write the note for the packing slip.', 'bad_request'); };
const amazonPrice = (item) => (item.size === 'King' ? null : PRICE_CENTS);

const LINK_DAYS = 14;
/** The round's private address link. The demo has no creator's page, so a link is made but never answered. */
export const addressLinkOf = (db, roundId) => gifts(db).links?.[roundId] ?? { state: 'none' };

export function seed() {}

/** The demo's gifts as Shipping > Gift items shows them, oldest first (backend modules/instagram/gift_shipping.py). */
export function giftItems(db, brand, typed) {
    const wanted = String(typed ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');
    return gifts(db).orders.filter(forBrand(brand)).map((o) => orderView(db, o))
        .map((o) => ({ number: o.order_ref, brand: o.brand, handle: o.handle, round: o.round, items: o.items.map(({ product, size, quantity }) => ({ product, size, quantity })),
            state: o.shown_state, listed: o.shown_state !== 'cancelled', reason: o.reason, sent_at: o.created_at, parcels: [] }))
        .filter((g) => g.number.toLowerCase().replace(/[^a-z0-9]/g, '').includes(wanted));
}

export const routes = [
  ['GET', '/instagram/gift-orders', ({ query, db }) => {
    const page = Number(query.page) || 0;
    const all = gifts(db).orders.filter(forBrand(query.brand)).slice().reverse();
    return { test_mode: false, ask_amazon: true, orders: all.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map((o) => orderView(db, o)), total: all.length, page, page_size: PAGE_SIZE, ...LIMITS,
        totals: totalsOf(db, query.brand, Number(query.days) || 90) };
  }],
  ['GET', '/instagram/gift-orders/rounds', ({ query, db }) => {
    const typed = String(query.q ?? '').toLowerCase();
    return { rounds: rounds(db).filter((r) => forBrand(query.brand)(r) && open(db, r) && (creatorOf(db, r)?.handle ?? '').includes(typed)).slice(0, PAGE_SIZE).map((r) => roundView(db, r)) };
  }],
  ['GET', '/instagram/gift-orders/choices', ({ query, db }) => {
    const r = roundFor(db, query.round);
    return { round: roundView(db, r), choices: choices(r), ...LIMITS, ...typedCostAsked(db, r.id), address_link: addressLinkOf(db, r.id),
        earlier: gifts(db).orders.filter((o) => o.collab_id === r.id && o.state === 'with_amazon').map((o) => o.order_ref) };
  }],
  ['GET', '/instagram/gift-orders/stock', ({ query, db }) => ({
    stock: Object.fromEntries(choices(roundFor(db, query.round)).filter((c) => c.seller_sku).map((c) => [c.seller_sku, c.fulfillable])), why: null })],
  ['POST', '/instagram/gift-orders/address-link', ({ body, db }) => {
    const r = roundFor(db, body.collab_id);
    const address_link = { state: 'waiting', at: new Date(Date.now() + LINK_DAYS * 86400e3).toISOString() };
    gifts(db).links = { ...gifts(db).links, [r.id]: address_link };
    return { secret: 'demo-link-that-opens-nothing', round: `round ${r.round}`, address_link };
  }],
  ['POST', '/instagram/gift-orders/speeds', ({ body, db }) => {
    const items = checkedLines(roundFor(db, body.collab_id), body);
    return { speeds: FEES.map(([speed, fee_cents, from, by]) => ({ speed, ok: true, fee_cents, currency: 'USD', arrive_from: inDays(from), arrive_by: inDays(by), why: null })),
        prices: Object.fromEntries(items.filter(amazonPrice).map((x) => [x.seller_sku, { price_cents: amazonPrice(x), currency: 'USD' }])) };
  }],
  ['POST', '/instagram/gift-orders/send', ({ body, db }) => {
    const g = gifts(db);
    const same = g.orders.find((o) => o.id === body.id);
    if (same) return { order: orderView(db, same), sent: false, message: `${same.order_ref} is already with Amazon. Nothing more was sent.` };
    const r = roundFor(db, body.collab_id);
    needNote(body);
    answerTypedCost(db, r.id, body.typed_cost_same);
    const items = checkedLines(r, body).map((x) => ({ ...x, currency: 'USD', price_typed: !amazonPrice(x),
        price_cents: amazonPrice(x) ?? Math.round(Number(body.typed_prices?.[x.seller_sku]) * 100) }));
    const [speed, fee, from, by] = FEES.find(([s]) => s === body.speed) ?? FEES[0];
    const prefix = `${CODE[r.brand]}-GIFT-${new Date().toISOString().slice(0, 10).replace(/-/g, '')}-`;
    const n = g.orders.filter((o) => o.order_ref.startsWith(prefix)).length + 1;
    const value = items.reduce((sum, x) => sum + x.price_cents * x.quantity, 0);
    const at = new Date().toISOString();
    // Only these fields are kept: never body.address or body.note.
    const order = { id: body.id, store_id: r.brand, brand: r.brand, collab_id: r.id, order_ref: `${prefix}${String(n).padStart(2, '0')}`, mode: 'live', state: 'with_amazon',
        shown_state: 'with_amazon', locked: false, parcels: [], reason: null, items, speed, checked: true, version: 1, created_by: 'demo@flowmerce', created_at: at,
        fee_cents: fee, currency: 'USD', arrive_from: inDays(from), arrive_by: inDays(by), value_cents: value, worth_cents: value + fee, cancelled_by: null, cancelled_at: null };
    g.orders.push(order);
    return { order: orderView(db, order), sent: true, message: `${order.order_ref} is with Amazon (demo: nothing was really sent).` };
  }],
  ['POST', '/instagram/gift-orders/:id/cancel', ({ params, body, db }) => {
    const o = gifts(db).orders.find((x) => x.id === params.id);
    if (!o) throw new DemoError(404, 'That gift order was not found; reload the page.', 'not_found');
    if (o.state === 'cancelled') return { order: orderView(db, o) };
    if (body.version !== o.version) throw new DemoError(409, `${o.order_ref} was changed meanwhile; reload.`, 'conflict');
    Object.assign(o, { state: 'cancelled', shown_state: 'cancelled', cancelled_by: 'demo@flowmerce', cancelled_at: new Date().toISOString(), version: o.version + 1 });
    return { order: orderView(db, o), message: `${o.order_ref} is cancelled.`, sent: false };
  }],
];
