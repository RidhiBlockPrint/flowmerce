/**
 * Demo answers for what gifts cost and brought in (owner, 22 Dec 2026, part 4; docs/plans/instagram-gift-go-live.md 2.5 and
 * 2.6), in the shapes the server sends (backend modules/instagram/gift_results.py, gift_links.py). An uploaded file is not
 * read here: every upload gives each gift with a saved link the same made-up sales, and one name nobody knows. The rules
 * themselves (which gifts count, overlapping reports, checking a link) are the server's.
 */
import { DemoError } from '../util.js';

const MADE_UP = { clicks: 42, purchases: 2, units: 2, sales_cents: 25998 };
const PAGE_SIZE = 15;
const BRANDS = ['ridhi', 'cpc'];

const kept = (db) => (db.instagramGiftResults ??= { links: {}, reports: [], percent: {}, same: {} });
const orders = (db) => db.instagramGifts?.orders ?? [];
const roundOf = (db, o) => db.instagramCreators?.collabs.find((r) => r.id === o.collab_id);
const counted = (o) => o.state !== 'cancelled';
const wanted = (brand) => (x) => !brand || brand === 'all' || x.brand === brand;
const sum = (rows, key) => rows.reduce((n, x) => n + (x[key] ?? 0), 0);
const day = (back) => new Date(Date.now() - back * 86400e3).toISOString().slice(0, 10);

/** What the reports say of one gift so far, or null. */
function soldBy(db, o) {
    const found = kept(db).reports.flatMap((r) => r.rows.filter((x) => x.gift === o.order_ref).map((x) => ({ ...x, last_day: r.last_day })));
    if (!found.length) return null;
    return { ...Object.fromEntries(Object.keys(MADE_UP).map((k) => [k, sum(found, k)])), last_day: found.map((x) => x.last_day).sort().pop() };
}

/** The typed costs that count: of rounds with a gift sent, unless the team said it is the same gift as the order. */
function typedOf(db, brand) {
    const withOrder = new Set(orders(db).filter(counted).map((o) => o.collab_id));
    return (db.instagramCreators?.collabs ?? []).filter((r) => wanted(brand)(r) && r.gift_cost_cents !== null && r.stages.gift_sent)
        .filter((r) => !(withOrder.has(r.id) && kept(db).same[r.id] === true));
}

/** The totals on top of Gift orders. */
export function totalsOf(db, brand, days) {
    const sent = orders(db).filter((o) => counted(o) && wanted(brand)(o));
    const typed = typedOf(db, brand);
    return { state: 'ok', days, first: day(days - 1), last: day(0), gifts: sent.length, units: sent.reduce((n, o) => n + sum(o.items, 'quantity'), 0),
        value_cents: sum(sent, 'value_cents'), fee_cents: sum(sent, 'fee_cents'), worth_cents: sum(sent, 'worth_cents'), left_out: 0,
        typed_rounds: typed.length, typed_cents: sum(typed, 'gift_cost_cents') };
}

/** What a round's discount code sold (the same made-up figures as on its panel), or null without a code. */
export function codeSales(r) {
    if (!r?.discount_code || !r.stages.gift_sent?.on) return null;
    return r.discount_code === 'MAYA15' ? { orders: 3, net_cents: 15400 } : { orders: 0, net_cents: 0 };
}

const profitOf = (sales, worth, percent) => (percent === undefined ? null : Math.round((sales * percent) / 100) - worth);

function lineOf(db, sent, typed, brand, codes = []) {
    const code = sum(codes, 'net_cents');
    const sold = sent.map((o) => soldBy(db, o)).filter(Boolean);
    const worth = sum(sent, 'worth_cents') + sum(typed, 'gift_cost_cents');
    const amazon = sum(sold, 'sales_cents');
    const tracked = sold.length > 0 || sent.some((o) => kept(db).links[o.id]) || codes.length > 0;
    return { gifts: sent.length + typed.length, worth_cents: worth, amazon_clicks: sum(sold, 'clicks'), amazon_orders: sum(sold, 'purchases'), amazon_cents: amazon,
        code_orders: sum(codes, 'orders'), code_cents: code, tracked, result_cents: tracked ? amazon + code - worth : null, profit_cents: tracked ? profitOf(amazon + code, worth, kept(db).percent[brand]) : null };
}

/** The round's panel: its gifts with their links. */
export function roundGiftsOf(db, r, code = codeSales(r)) {
    const mine = orders(db).filter((o) => o.collab_id === r.id);
    const sent = mine.filter(counted);
    const same = kept(db).same[r.id] ?? null;
    const typed = r.gift_cost_cents !== null && !(sent.length && same === true) ? [r] : [];
    return { state: 'ok', typed_cents: r.gift_cost_cents, same_gift: same, ask_same_gift: sent.length > 0 && r.gift_cost_cents !== null && same === null,
        result: lineOf(db, sent, typed, r.brand, code ? [code] : []),
        gifts: mine.map((o) => ({ id: o.id, order_ref: o.order_ref, shown_state: o.shown_state, sent_on: o.created_at.slice(0, 10), counts: counted(o), currency: o.currency,
            fee_cents: o.fee_cents, value_cents: o.value_cents, worth_cents: o.worth_cents, link: kept(db).links[o.id] ?? null, link_missing: false, amazon: soldBy(db, o) })) };
}

/** What the gift form's last check has to ask about, as the server adds it to the round's choices. */
export function typedCostAsked(db, roundId) {
    const r = db.instagramCreators?.collabs.find((x) => x.id === roundId);
    return r && r.gift_cost_cents !== null && kept(db).same[r.id] === undefined ? { ask_same_gift: true, typed_cents: r.gift_cost_cents } : {};
}
export const answerTypedCost = (db, roundId, same) => { if (typeof same === 'boolean') kept(db).same[roundId] = same; };

function addUp(lines, percent) {
    const worth = sum(lines, 'worth_cents');
    const amazon = sum(lines, 'amazon_cents');
    const code = sum(lines, 'code_cents');
    const bare = lines.filter((x) => !x.tracked);
    return { creators: lines.length, gifts: sum(lines, 'gifts'), left_out: 0, worth_cents: worth, amazon_cents: amazon, code_cents: code, untracked: bare.length,
        untracked_cents: sum(bare, 'worth_cents'), result_cents: amazon + code - worth, profit_cents: profitOf(amazon + code, worth, percent) };
}

function results(db, brand, days) {
    const groups = new Map();
    const add = (r, key, x) => { const id = `${r?.creator_id}|${r?.brand}`; if (!groups.has(id)) groups.set(id, { r, sent: [], typed: [] }); groups.get(id)[key].push(x); };
    for (const o of orders(db).filter((x) => counted(x) && wanted(brand)(x))) add(roundOf(db, o), 'sent', o);
    for (const r of typedOf(db, brand)) add(r, 'typed', r);
    const creators = [...groups.values()].map(({ r, sent, typed }) => ({ creator_id: r.creator_id, brand: r.brand, label: r.creator_id ? null : 'Removed creator',
        handle: db.instagramCreators.creators.find((c) => c.id === r.creator_id)?.handle ?? null, ...lineOf(db, sent, typed, r.brand, [codeSales(r)].filter(Boolean)) }));
    const { percent } = kept(db);
    const brands = Object.fromEntries(BRANDS.filter((b) => wanted(brand)({ brand: b })).map((b) => [b, addUp(creators.filter((x) => x.brand === b), percent[b])]));
    const total = { ...addUp(creators), profit_cents: null };
    return { days, first: day(days - 1), last: day(0), code_read: true, left_percent: percent, brands, total, creators_total: creators.length,
        creators: creators.sort((a, b) => (b.result_cents ?? -1e12) - (a.result_cents ?? -1e12)) };
}

function reportsPage(db, brand) {
    const mine = kept(db).reports.filter(wanted(brand));
    const names = new Map();
    for (const r of mine) for (const x of r.rows.filter((y) => y.byHand || !y.gift)) {
        const line = names.get(`${r.brand}|${x.name}`) ?? { brand: r.brand, name: x.name, gift: x.gift, purchases: 0, sales_cents: 0 };
        names.set(`${r.brand}|${x.name}`, { ...line, purchases: line.purchases + x.purchases, sales_cents: line.sales_cents + x.sales_cents });
    }
    return { total: mine.length, page: 0, page_size: PAGE_SIZE, names: [...names.values()], names_total: names.size,
        reports: mine.map(({ rows, ...r }) => ({ ...r, names: rows.length, matched: rows.filter((x) => x.gift).length, sales_cents: sum(rows, 'sales_cents') })) };
}

const giftNamed = (db, brand, number) => orders(db).find((o) => o.order_ref === number && o.brand === brand);

export function seed() {}

export const routes = [
  ['GET', '/instagram/gift-orders/results', ({ query, db }) => results(db, query.brand, Number(query.days) || 90)],
  ['GET', '/instagram/gift-orders/reports', ({ query, db }) => reportsPage(db, query.brand)],
  ['POST', '/instagram/gift-orders/reports', ({ query, db }) => {
    const linked = orders(db).filter((o) => counted(o) && o.brand === query.brand && kept(db).links[o.id]);
    const rows = [...linked.map((o) => ({ name: o.order_ref, gift: o.order_ref, ...MADE_UP })), { name: 'Spring reel', gift: null, clicks: 9, purchases: 1, units: 1, sales_cents: 4900 }];
    const same = (r) => r.brand === query.brand && r.first_day === query.first && r.last_day === query.last;
    kept(db).reports = [...kept(db).reports.filter((r) => !same(r)),
        { brand: query.brand, first_day: query.first, last_day: query.last, rows, uploaded_by: 'demo@flowmerce', uploaded_at: new Date().toISOString() }];
    return { brand: query.brand, first_day: query.first, last_day: query.last, names: rows.length, matched: linked.length, empty: 0, other_currency: [] };
  }],
  ['POST', '/instagram/gift-orders/reports/remove', ({ body, db }) => {
    kept(db).reports = kept(db).reports.filter((r) => !(r.brand === body.brand && r.first_day === body.first && r.last_day === body.last));
    return { brand: body.brand, first_day: body.first, last_day: body.last };
  }],
  ['POST', '/instagram/gift-orders/reports/name', ({ body, db }) => {
    const number = String(body.gift ?? '').trim().toUpperCase();
    if (number && !giftNamed(db, body.brand, number)) throw new DemoError(400, `No real gift of this brand has the number ${number}.`, 'bad_request');
    for (const r of kept(db).reports.filter((x) => x.brand === body.brand)) for (const x of r.rows) if (x.name === body.name) Object.assign(x, { gift: number || null, byHand: !!number });
    return { brand: body.brand, name: body.name, gift: number || null };
  }],
  ['POST', '/instagram/gift-orders/margins', ({ body, db }) => {
    kept(db).percent = Object.fromEntries(BRANDS.filter((b) => String(body[b] ?? '') !== '').map((b) => [b, Number(body[b])]));
    return { left_percent: kept(db).percent };
  }],
  ['POST', '/instagram/gift-orders/typed-cost', ({ body, db }) => { answerTypedCost(db, body.collab_id, body.same); return { collab_id: body.collab_id }; }],
  ['POST', '/instagram/gift-orders/:id/link', ({ params, body, db }) => {
    const url = String(body.url ?? '').trim();
    if (url && !/^https:\/\/(www\.)?amazon\.com\/.*[?&]maas=[^&]+/.test(url)) throw new DemoError(400, 'Paste the full amazon.com link from Amazon Attribution, with its maas= tag.', 'bad_request');
    kept(db).links[params.id] = url || undefined;
    return { url: url || null };
  }],
];
