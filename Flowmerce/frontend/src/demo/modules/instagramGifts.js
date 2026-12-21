/**
 * Demo answers for Instagram > Gift orders, TEST ONLY (owner, 21 Dec 2026; docs/plans/instagram-gift-orders.md), in the
 * shapes the server sends (backend modules/instagram/gift_service.py). Made-up sizes and stock. Like the server, a demo
 * save keeps no address and no packing-slip note: the demo saves its changes in this browser, so they never reach it.
 */
import { DemoError } from '../util.js';

const LIMITS = { speeds: ['Standard', 'Expedited', 'Priority'], default_speed: 'Standard', max_lines: 5, max_each: 3, note_limit: 750, line_limit: 100 };
const SIZES = [['Queen', 4], ['King', 0], ['Twin', null]];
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

export function seed() {}

export const routes = [
  ['GET', '/instagram/gift-orders', ({ query, db }) => {
    const page = Number(query.page) || 0;
    const all = gifts(db).orders.filter(forBrand(query.brand)).slice().reverse();
    return { test_mode: true, orders: all.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map((o) => orderView(db, o)), total: all.length, page, page_size: PAGE_SIZE, ...LIMITS };
  }],
  ['GET', '/instagram/gift-orders/rounds', ({ query, db }) => {
    const typed = String(query.q ?? '').toLowerCase();
    return { rounds: rounds(db).filter((r) => forBrand(query.brand)(r) && open(db, r) && (creatorOf(db, r)?.handle ?? '').includes(typed)).slice(0, PAGE_SIZE).map((r) => roundView(db, r)) };
  }],
  ['GET', '/instagram/gift-orders/choices', ({ query, db }) => {
    const r = roundFor(db, query.round);
    return { round: roundView(db, r), choices: choices(r), ...LIMITS };
  }],
  ['POST', '/instagram/gift-orders', ({ body, db }) => {
    const g = gifts(db);
    const same = g.orders.find((o) => o.id === body.id);
    if (same) return { order: orderView(db, same) };
    const r = roundFor(db, body.collab_id);
    const a = body.address ?? {};
    if (!a.name || !a.line1 || !a.city || !/^[A-Za-z]{2}$/.test(a.state ?? '') || !/^\d{5}(-?\d{4})?$/.test(a.zip ?? '')) throw new DemoError(400, 'Check the delivery address: name, line 1, city, state and ZIP code.', 'bad_request');
    if (!String(body.note ?? '').trim()) throw new DemoError(400, 'Write the note for the packing slip.', 'bad_request');
    const sizes = choices(r);
    const items = (body.items ?? []).map((x) => {
        const c = sizes.find((s) => s.variant_id === x.variant_id && s.seller_sku === x.seller_sku);
        if (!c || (c.fulfillable ?? 0) < x.quantity) throw new DemoError(400, 'A size is not at Amazon in that quantity.', 'bad_request');
        return { product: c.product_title, handle: c.handle, variant_id: c.variant_id, size: c.size, seller_sku: c.seller_sku, quantity: x.quantity };
    });
    if (!items.length) throw new DemoError(400, 'Choose at least one size.', 'bad_request');
    const day = new Date().toISOString().slice(0, 10).replace(/-/g, '');
    const prefix = `${CODE[r.brand]}-GIFT-${day}-`;
    const n = g.orders.filter((o) => o.order_ref.startsWith(prefix)).length + 1;
    // Only these fields are kept: never body.address or body.note.
    const order = { id: body.id, store_id: r.brand, brand: r.brand, collab_id: r.id, order_ref: `${prefix}${String(n).padStart(2, '0')}`, mode: 'test', state: 'test',
        items, speed: body.speed || 'Standard', checked: true, version: 1, created_by: 'demo@flowmerce', created_at: new Date().toISOString(), cancelled_by: null, cancelled_at: null };
    g.orders.push(order);
    return { order: orderView(db, order), history_written: true };
  }],
  ['POST', '/instagram/gift-orders/:id/cancel', ({ params, body, db }) => {
    const o = gifts(db).orders.find((x) => x.id === params.id);
    if (!o) throw new DemoError(404, 'That gift order was not found; reload the page.', 'not_found');
    if (o.state === 'cancelled') return { order: orderView(db, o) };
    if (body.version !== o.version) throw new DemoError(409, `${o.order_ref} was changed meanwhile; reload.`, 'conflict');
    Object.assign(o, { state: 'cancelled', cancelled_by: 'demo@flowmerce', cancelled_at: new Date().toISOString(), version: o.version + 1 });
    return { order: orderView(db, o), history_written: true };
  }],
];
