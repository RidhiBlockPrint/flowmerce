/**
 * Demo answers for Instagram > Sales (owner, 18 Dec 2026; docs/plans/instagram-sales-and-creator-finder.md, phase A), in
 * the shapes the server sends (backend modules/instagram/sales_service.py). Made-up figures, steady from day to day;
 * dates are relative to today. The rule of which orders are Instagram is the server's, with its tests.
 */
import { dayAgo } from '../util.js';

const PERIODS = [7, 30, 90];
// Orders a day in the demo: [ads, own] per brand, and all orders.
const DAILY = { ridhi: { ads: 8, own: 1.2, all: 64 }, cpc: { ads: 4, own: 0.3, all: 30 } };
const ORDER_CENTS = { ridhi: 11800, cpc: 6400 };

function lines(brand, days, ago = 0) {
    const d = DAILY[brand];
    const wave = 1 + 0.08 * Math.sin((days + ago) / 9);
    const ads = Math.round(d.ads * days * wave);
    const own = Math.round(d.own * days * (2 - wave));
    const cents = ORDER_CENTS[brand];
    const line = (n) => ({ orders: n, net_cents: n * cents });
    const all = Math.round(d.all * days);
    return { orders: ads + own, net_cents: (ads + own) * cents, all_orders: all, share: Math.round(((ads + own) / all) * 100),
        lines: { ads: line(ads), own: line(own), shop: line(0) } };
}

function brandFigures(brand, days) {
    const now = lines(brand, days);
    const before = lines(brand, days, days);
    const codes = brand === 'ridhi' ? { orders: Math.round(days / 6), net_cents: Math.round(days / 6) * 9500 } : { orders: Math.round(days / 15), net_cents: Math.round(days / 15) * 5200 };
    return { first: dayAgo(days - 1), last: dayAgo(0), currency: 'USD', now, before,
        change: before.orders ? Math.round(((now.orders - before.orders) / before.orders) * 100) : null, creator_codes: codes };
}

function added(parts) {
    const sum = (k, f) => parts.reduce((n, p) => n + f(p)[k], 0);
    const fig = (pick) => {
        const ln = Object.fromEntries(['ads', 'own', 'shop'].map((l) => [l, { orders: sum('orders', (p) => pick(p).lines[l]), net_cents: sum('net_cents', (p) => pick(p).lines[l]) }]));
        const orders = ln.ads.orders + ln.own.orders;
        const all = parts.reduce((n, p) => n + pick(p).all_orders, 0);
        return { orders, net_cents: ln.ads.net_cents + ln.own.net_cents, all_orders: all, share: Math.round((orders / all) * 100), lines: ln };
    };
    const now = fig((p) => p.now);
    const before = fig((p) => p.before);
    return { currency: 'USD', now, before, change: Math.round(((now.orders - before.orders) / before.orders) * 100),
        creator_codes: { orders: sum('orders', (p) => p.creator_codes), net_cents: sum('net_cents', (p) => p.creator_codes) } };
}

function weeks(brands) {
    return Array.from({ length: 13 }, (_, i) => {
        const back = 7 * (12 - i);
        const w = { start: dayAgo(back + 6), ads: 0, own: 0 };
        brands.forEach((b) => { const f = lines(b, 7, back); w.ads += f.lines.ads.orders; w.own += f.lines.own.orders; });
        return w;
    });
}

const PAGES = [['/', 31], ['/collections/quilts', 22], ['/products/indigo-block-print-quilt', 17], ['/collections/tablecloths', 12],
  ['/products/sage-floral-tablecloth', 9], ['/collections/new-arrivals', 7], ['/products/rust-stripe-runner', 5], ['/pages/our-story', 3]];

const chosen = (query) => (query.brand && query.brand !== 'all' ? [query.brand] : ['ridhi', 'cpc']);
const periodOf = (query) => (PERIODS.includes(Number(query.period)) ? Number(query.period) : 30);

export function seed() {}

export const routes = [
  ['GET', '/instagram/sales', ({ query }) => {
    const days = periodOf(query);
    const brands = Object.fromEntries(chosen(query).map((b) => [b, brandFigures(b, days)]));
    return { available: true, period: days, periods: PERIODS, brands, total: added(Object.values(brands)), weeks: weeks(Object.keys(brands)),
        creator_codes: 'ok', shop_named: false };
  }],
  ['GET', '/instagram/sales/pages', ({ query }) => {
    const days = periodOf(query);
    const scale = (days / 30) * (chosen(query).length === 2 ? 1 : 0.7);
    return { available: true, period: days, currency: 'USD',
        pages: PAGES.map(([path, n]) => ({ path, orders: Math.max(1, Math.round(n * scale)), net_cents: Math.max(1, Math.round(n * scale)) * 10900 })) };
  }],
];
