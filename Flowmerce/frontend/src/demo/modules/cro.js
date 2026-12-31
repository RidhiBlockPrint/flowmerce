/**
 * Demo module: CRO. Everything here is synthetic (fictional products, generated daily figures, no customer data).
 * It answers the same /api/cro/... calls as modules/cro/api.py with the same response shapes, so the CRO page can be
 * shown without Supabase or Shopify. Only used when NEXT_PUBLIC_FLOWMERCE_DATA_SOURCE=demo.
 *
 * Collection `db.cro`:
 *   days:     { ridhi|cpc: [{ date, sessions, cart, checkout, done, orders, revenue, subtotal, discounts, shipping,
 *              tax, refunded, paid, refundedOrders, cancelled }] }  oldest first, the last entry is today (partial)
 *   products: { ridhi|cpc: [{ product_id, name, product_type, units7, units30, price }] }
 *   rules:    [{ id, store, kind, title, threshold, product_keyword, is_active, last_checked_at }]
 *   alerts:   [{ id, rule_id, store, period_date, message, triggered_at, resolved_at }]
 *   changes:  [{ id, store, entry_date, change, area, owner, created_by, created_at }]
 *   enabled:  { RBP: true, CPC: true }
 *   tasks:    { RBP|CPC: { card key: team task } } and team: [{ name, roles, active }] (team tasks, 10 Dec 2026)
 * Product insights and discount codes (batch 4) are worked out from `products` and `days`. Like the real stores, Ridhi
 * has GA4 product views for the whole range and CPC only for its last 2 days (its groups are "collecting").
 */
import { DemoError, dayAgo, hoursAgo, nextId, rng } from '../util.js';
import { compareRange, IGNORE_REASONS, rangeDays, shiftDay, stripFrom } from '../../lib/cro.js';

const STORE = { ridhi: 'RBP', cpc: 'CPC' };
const TZ = { ridhi: 'America/New_York', cpc: 'America/Phoenix' };
// About 13 months of sample days (7 Dec 2026): Home's and CRO's Month strips show 12 months, and the first one needs
// the month before it for its change. With 70 days the demo showed only 3 months and 10 weeks.
const DAYS = 400;
const BENCHMARKS = {
  cart_abandonment_rate: { value: 70.0, label: 'Average online cart abandonment rate', source: 'Baymard Institute (commonly cited e-commerce average)' },
  checkout_abandonment_rate: { value: 69.0, label: 'Average checkout abandonment rate', source: 'Baymard Institute (commonly cited e-commerce average)' },
  conversion_rate: { value: 2.5, label: 'Average e-commerce conversion rate', source: 'Commonly cited e-commerce average (2-3% depending on sector)' },
};
const PRODUCTS = {
  ridhi: [['Demo Indigo Quilt', 'Quilts', 160], ['Demo Saffron Tablecloth', 'Tablecloths', 72], ['Demo Sage Napkins (set of 4)', 'Napkins', 38],
    ['Demo Rust Bedspread', 'Bedspreads', 120], ['Demo Floral Pillow Cover', 'Pillow covers', 28], ['Demo Kantha Throw', 'Throws', 95]],
  cpc: [['Demo Jade Round Tablecloth', 'Tablecloths', 68], ['Demo Emerald Chair Cushions', 'Cushions', 75], ['Demo Mocha Runner', 'Runners', 34],
    ['Demo Lotus Napkins (set of 6)', 'Napkins', 42], ['Demo Indigo Quilt', 'Quilts', 150]],
};

/* ------------------------------------------------------------------ seed */
export function seed(db) {
  const days = {};
  const products = {};
  for (const [brand, base] of [['ridhi', { sessions: 2800, cvr: 0.022, aov: 104 }], ['cpc', { sessions: 1500, cvr: 0.016, aov: 92 }]]) {
    const r = rng(brand === 'ridhi' ? 11 : 23);
    days[brand] = [];
    for (let i = DAYS - 1; i >= 0; i--) {
      const weekend = [0, 6].includes(new Date(Date.now() - i * 864e5).getDay());
      const partial = i === 0 ? 0.55 : 1;
      const sessions = Math.round(base.sessions * (weekend ? 1.15 : 1) * (0.85 + r() * 0.3) * partial);
      const done = Math.round(sessions * base.cvr * (0.8 + r() * 0.4));
      const checkout = Math.round(done * (1.8 + r() * 0.6));
      const cart = Math.round(checkout * (2.2 + r() * 0.8));
      const revenue = Math.round(done * base.aov * (0.9 + r() * 0.2) * 100) / 100;
      const discounts = Math.round(revenue * 0.06 * 100) / 100;
      const tax = Math.round(revenue * 0.015 * 100) / 100;
      days[brand].push({
        date: dayAgo(i), sessions, cart, checkout, done, orders: done, revenue,
        subtotal: Math.round((revenue - tax) * 100) / 100, discounts, shipping: 0, tax,
        refunded: r() < 0.15 ? Math.round(base.aov * 100) / 100 : 0,
        paid: done - (r() < 0.2 ? 1 : 0), refundedOrders: r() < 0.15 ? 1 : 0, cancelled: r() < 0.1 ? 1 : 0,
      });
    }
    products[brand] = PRODUCTS[brand].map(([name, type, price], k) => {
      const units30 = Math.round(20 + r() * 60);
      return { product_id: 9000 + k, name, product_type: type, price, units30, units7: Math.round(units30 / 4 * (k === 0 ? 0.3 : 0.8 + r() * 0.4)) };
    });
  }
  db.cro = {
    days, products, enabled: { RBP: true, CPC: true },
    // Sample monthly revenue goals (modules/cro/goals.py), so the CRO goal bar and Home's goal tile have one to show.
    goals: { ridhi: 240000, cpc: 70000 },
    rules: [
      { id: 1, store: 'RBP', kind: 'cvr_drop', title: 'Conversion rate drop 20%', threshold: 20, product_keyword: null, is_active: true, last_checked_at: hoursAgo(0.2) },
      { id: 2, store: 'RBP', kind: 'no_product_orders', title: 'No quilt orders for 12 hours', threshold: 12, product_keyword: 'quilt', is_active: true, last_checked_at: hoursAgo(0.2) },
      { id: 3, store: 'CPC', kind: 'cvr_drop', title: 'Conversion rate drop 20%', threshold: 20, product_keyword: null, is_active: true, last_checked_at: hoursAgo(0.2) },
    ],
    alerts: [
      { id: 1, rule_id: 1, store: 'RBP', period_date: dayAgo(9), message: `Conversion rate fell 24.1%: 2.41% on ${dayAgo(10)} -> 1.83% on ${dayAgo(9)} (alarm at 20%).`, triggered_at: hoursAgo(9 * 24 - 6), resolved_at: hoursAgo(8 * 24 - 6) },
    ],
    changes: [
      { id: 1, store: 'RBP', entry_date: dayAgo(12), change: 'Demo: new product page layout for quilts', area: 'theme', owner: 'Demo designer', created_by: 'demo', created_at: hoursAgo(12 * 24) },
      { id: 2, store: 'CPC', entry_date: dayAgo(5), change: 'Demo: 10% off tablecloths promotion started', area: 'promo', owner: 'Demo marketer', created_by: 'demo', created_at: hoursAgo(5 * 24) },
    ],
    recStatus: { RBP: {}, CPC: {} },
    tasks: { RBP: {}, CPC: {} },
    team: [{ name: 'Demo Asha', roles: ['developer'], active: true }, { name: 'Demo Ravi', roles: ['graphic_designer', 'listing'], active: true },
      { name: 'Demo Meera', roles: ['pricing'], active: true }],
    freeShipping: { RBP: 100, CPC: null },
    experiments: [
      { id: 1, store: 'RBP', name: 'Demo: sticky add-to-cart on mobile', hypothesis: 'Keeping the button on screen while shoppers scroll should lift conversion.',
        metric: 'conversion_rate', page_path: null, start_date: dayAgo(7), end_date: null, owner: 'Design team', rec_key: null, created_by: 'demo', created_at: hoursAgo(7 * 24) },
      { id: 2, store: 'RBP', name: 'Demo: free shipping from $100 banner', hypothesis: 'A clear threshold in the header should push baskets just under $100 over it.',
        metric: 'aov', page_path: null, start_date: dayAgo(30), end_date: dayAgo(17), owner: 'Marketing', rec_key: null, created_by: 'demo', created_at: hoursAgo(30 * 24) },
      { id: 3, store: 'RBP', name: 'Demo: bigger first photos on the sale collection', hypothesis: 'Larger lifestyle photos above the fold should keep visitors browsing.',
        metric: 'bounce_rate', page_path: '/collections/sale', start_date: dayAgo(-3), end_date: null, owner: 'Design team', rec_key: 'landing_bounce:/collections/sale', created_by: 'demo', created_at: hoursAgo(2) },
    ],
  };
}

/* ------------------------------------------------------------------ helpers */
function storeOf(query) {
  const brand = query.brand || 'ridhi';
  if (!STORE[brand]) throw new DemoError(400, `Unknown brand '${brand}'; expected one of cpc, ridhi.`, 'bad_request');
  return { brand, store: STORE[brand] };
}
const rows = (db, brand) => db.cro.days[brand];
const complete = (db, brand) => rows(db, brand).slice(0, -1);
const byDate = (db, brand) => new Map(rows(db, brand).map((d) => [d.date, d]));
const sum = (list, f) => list.reduce((a, d) => a + (d?.[f] || 0), 0);
const round = (v, n = 2) => (v === null || v === undefined ? null : Math.round(v * 10 ** n) / 10 ** n);
const rate = (part, whole, n = 2) => (whole ? round((part / whole) * 100, n) : null);
/** Shopify session reports leave today out: the complete days of a plan and its first comparison, lined up. */
function sessionDays(p) {
  const cur = p.partial && p.current.length > 1 ? p.current.slice(0, -1) : p.current;
  const base = p.baselines.length ? p.baselines[0].slice(0, cur.length) : [];
  return { cur, base };
}
const windowOf = (cur, base) => ({ from: cur[0]?.date ?? null, to: cur[cur.length - 1]?.date ?? null, base_from: base[0]?.date ?? null, base_to: base[base.length - 1]?.date ?? null });
const LIMITS = { lcp: [2500, 4000], inp: [200, 500], cls: [0.1, 0.25], fcp: [1800, 3000], ttfb: [800, 1800] };  // as site_health.LIMITS
const rating = (m, v) => (v <= LIMITS[m][0] ? 'good' : v > LIMITS[m][1] ? 'poor' : 'needs_improvement');
/** Google's stored lab tests and Chrome visitor report, as /cro/site-health adds them (speed_tests.py): the homepage
 * did not finish on phones once, like Ridhi's real homepage on 10 Dec 2026. */
function demoSpeedTests(to) {
  const fix = (id, title, savings) => ({ id, title, score: 0, savings });
  const lab = (score, lcp, tbt, cls, fixes) => ({ day: to, status: 'ok', score, rating: score >= 90 ? 'good' : score >= 50 ? 'needs_improvement' : 'poor',
    metrics: { lcp, fcp: Math.round(lcp * 0.4), tbt, cls, si: Math.round(lcp * 1.4) },
    ratings: { lcp: rating('lcp', lcp), fcp: rating('fcp', Math.round(lcp * 0.4)), cls: rating('cls', cls) }, fixes, message: null });
  const phoneFixes = [fix('mainthread-work-breakdown', 'Minimize main-thread work', { TBT: 1350 }), fix('bootup-time', 'Reduce JavaScript execution time', { TBT: 1200 }), fix('image-delivery-insight', 'Improve image delivery', { LCP: 150 })];
  const page = (path, rank, mobile, desktop) => ({ path, rank, devices: { mobile, desktop } });
  const crux = (lcp, inp, cls, fcp, ttfb) => {
    const m = (key, p75, g, p) => ({ p75, rating: rating(key, p75), good_share: g, poor_share: p });
    return { day: to, status: 'ok', period: { from: '2026-11-08', to: '2026-12-05' },
      lcp: m('lcp', lcp, 86.2, 4.1), inp: m('inp', inp, 74.5, 5.3), cls: m('cls', cls, 95.8, 1.1), fcp: m('fcp', fcp, 88.0, 2.9), ttfb: m('ttfb', ttfb, 79.4, 3.2) };
  };
  return {
    speed: {
      lab: { tested_on: to, pages: [
        page('/', 0, { day: to, status: 'did_not_finish', score: null, rating: null, metrics: {}, ratings: {}, fixes: [], message: 'PageSpeed did not answer within 180 s for ridhi / (mobile).' }, lab(78, 2100, 180, 0.02, [fix('render-blocking-insight', 'Render blocking requests', { LCP: 300, FCP: 300 })])),
        page('/collections/quilts', 1, lab(49, 4126, 1360, 0.161, phoneFixes), lab(91, 1300, 60, 0.01, [])),
        page('/products/demo-indigo-quilt', 2, lab(62, 3300, 520, 0.05, phoneFixes.slice(1)), lab(95, 1100, 20, 0.0, [])),
      ] },
      field: { mobile: crux(1321, 218, 0, 1060, 438), desktop: crux(1240, 131, 0.03, 850, 330) },
    },
    speed_notes: {},
    benchmark: demoBenchmark(),
    tap: demoTapChecks(to),
  };
}

/** "Us against the benchmark" (speed_benchmark.compare), made up: taps on phones need work, everything else is good; the
 * figures of ours are those of `field` above. */
function demoBenchmark() {
  const row = (device, key, us, best = null, names = [], place = null, of = null) => ({ device, key, main: ['lcp', 'inp', 'cls'].includes(key), us,
    rating: rating(key, us), good_share: { lcp: 86.2, inp: 74.5, cls: 95.8, fcp: 88.0, ttfb: 79.4 }[key], best, best_names: names, place, place_of: of });
  return {
    rows: [
      row('mobile', 'lcp', 1321, 890, ['Rival One'], 3, 4), row('mobile', 'inp', 218, 97, ['Rival Two'], 3, 3), row('mobile', 'cls', 0, 0, ['Rival One', 'Rival Three']),
      row('desktop', 'lcp', 1240, 883, ['Rival Two'], 2, 4), row('desktop', 'inp', 131, 45, ['Rival Three'], 4, 4), row('desktop', 'cls', 0.03, 0.02, ['Rival One']),
      row('mobile', 'fcp', 1060), row('mobile', 'ttfb', 438), row('desktop', 'fcp', 850), row('desktop', 'ttfb', 330),
    ],
    good: 5, of: 6, fix: { device: 'mobile', key: 'inp' }, no_data: [],
    period: { from: '2026-11-08', to: '2026-12-05' }, competitors: 3, competitors_to: '2026-12-05',
  };
}

/** How fast phones react to a tap (tap_checks.for_tab), made up: a heavy chat widget that is also a second chat, the
 * Meta pixel twice with automatic events on, a needed recorder to load later, a big page, and one fix marked Done. */
function demoTapChecks(to) {
  const page = '/collections/quilts';
  const reason = (check, title, state, evidence, fix, where, who, names = [], ms = null) => ({ check, title, state, evidence, fix, where, who, names, ms, page: ms === null ? null : page });
  const trend = Array.from({ length: 28 }, (_, i) => ({ day: shiftDay(to, i - 30), inp: 236 - Math.round(i / 3) }));
  return {
    inp: trend[trend.length - 1].inp, inp_day: trend[trend.length - 1].day, goal: 200,
    competitors: { with_figure: 4, faster: 4 },
    items: [
      { subject: 'Chat widget', key: 'tap_check:chat_widget', state: 'red', reasons: [
        reason('heavy_drop', 'Heavy tool we can drop', 'red', `Chat widget: 540 ms of phone processor time on ${page}`, 'Remove it, or let one tool do the job.', 'Shopify > Apps', 'Developer', ['Chat widget'], 540),
        reason('two_chats', 'Two chat tools', 'red', 'Chat tools: Chat widget, Shopify chat', 'Keep one chat.', 'Shopify > Apps, or Shopify Inbox settings', 'Other (customer service)', ['Chat widget', 'Shopify chat'])] },
      { subject: 'Meta pixel', key: 'tap_check:meta_pixel', state: 'red', reasons: [
        reason('auto_events', 'Meta automatic events', 'red', 'Automatic events on for pixel 111111111111111', 'The Ads team first confirms no custom conversion uses automatic button events, then switches "Automatic events" off.', 'Meta Events Manager > the pixel > Settings', 'Other (Ads team)', ['111111111111111']),
        reason('two_pixels', 'Two Meta pixels', 'red', 'Meta pixel ids on the page: 111111111111111, 222222222222222', 'The Ads team confirms which pixel the ad sets use; remove the other.', 'Theme code, or Shopify > Facebook & Instagram', 'Other (Ads team)', ['111111111111111', '222222222222222'])] },
      { subject: 'Microsoft Clarity', key: 'tap_check:microsoft_clarity', state: 'red', reasons: [
        reason('heavy_needed', 'Heavy tool we need', 'red', `Microsoft Clarity: 310 ms of phone processor time on ${page}`, 'Keep it; load it later (after the first tap or scroll) or only on the pages that need it.', 'App settings or the theme developer', 'Developer', ['Microsoft Clarity'], 310)] },
      { subject: 'Page size', key: 'tap_check:page_size', state: 'red', reasons: [
        reason('elements', 'Too many page elements', 'red', `3,600 page elements on ${page}`, 'Show fewer products per page and simpler menus.', 'Theme developer', 'Developer')] },
      { subject: 'Klaviyo', key: 'tap_check:klaviyo', state: 'amber', reasons: [
        reason('heavy_needed', 'Heavy tool we need', 'amber', `Klaviyo: 130 ms of phone processor time on ${page}`, 'Keep it; load it later (after the first tap or scroll) or only on the pages that need it.', 'App settings or the theme developer', 'Developer', ['Klaviyo'], 130)] },
    ],
    passed: ['Two Google Tag Manager containers', 'Script loaded twice', 'Two session recorders', 'Two affiliate apps'],
    not_checked: [],
    tools: [['Theme (our store)', 820, 860, false], ['Chat widget', 540, 680, false], ['Microsoft Clarity', 310, 34, true], ['Google tags', 180, 300, true],
      ['Meta pixel', 160, 230, true], ['Klaviyo', 130, 420, true], ['Judge.me', 110, 200, true], ['Shopify', 70, 1700, false]]
      .map(([name, ms, kb, needed]) => ({ name, ms, kb, page, needed })),
    pages: ['/', page, '/products/demo-indigo-quilt'], lab_day: to, home_day: shiftDay(to, -1),
    trend, done: [{ key: 'tap_check:shopify_chat', day: shiftDay(to, -12), subject: 'Shopify chat' }],
  };
}

/** The Conversion tab's funnel by device with the "viewed a product" step (about half of visits view a product). */
function demoFunnel(t, from, to) {
  if (!t || !t.sessions) return null;
  const mk = (sessions, steps) => ({ sessions, conversion_rate: rate(steps[3][1], sessions),
    steps: steps.map(([key, count], i) => ({ key, count, pct_of_sessions: rate(count, sessions, 1), pct_of_previous: rate(count, i ? steps[i - 1][1] : sessions, 1) })) });
  const split = (share, lift) => {
    const n = Math.round(t.sessions * share);
    return mk(n, [['viewed_product', Math.round(n * 0.51)], ['added_to_cart', Math.round(t.added_to_cart * share * lift)],
      ['reached_checkout', Math.round(t.reached_checkout * share * lift)], ['completed_checkout', Math.round(t.completed_checkout * share * lift)]]);
  };
  return { from, to, product_views_available: true,
    all: mk(t.sessions, [['viewed_product', Math.round(t.sessions * 0.51)], ['added_to_cart', t.added_to_cart], ['reached_checkout', t.reached_checkout], ['completed_checkout', t.completed_checkout]]),
    devices: [['Mobile', 0.72, 0.9], ['Desktop', 0.2, 1.4], ['Tablet', 0.08, 1.0]].map(([label, share, lift]) => ({ label, ...split(share, lift) })) };
}
const orderData = { first_load_complete: true, running: false, last_status: 'ok', last_run_at: hoursAgo(0.1), synced_up_to: hoursAgo(0.1), note: '' };

function block(value, baseline, tooEarly, label) {
  return {
    value, baseline_value: baseline, baseline_label: label,
    change_abs: tooEarly || value === null || baseline === null ? null : round(value - baseline),
    change_pct: tooEarly || value === null || !baseline ? null : round(((value - baseline) / baseline) * 100),
    too_early: tooEarly,
  };
}

/** Each store's Home sales summary (same shape as the Python module's GET /api/cro/home stores). */
function homeStores(db, brands) {
  return brands.map((brand) => {
    const all = rows(db, brand);
    const today = all[all.length - 1];
    const y = all[all.length - 2];
    const net = (d) => round(d.subtotal - d.refunded);
    const weeks = [8, 15, 22, 29].map((i) => all[all.length - 1 - i]);
    const lastWeek = { ...all[all.length - 8], ...scale(all[all.length - 8], 0.55) };
    const mk = (cur, bases, label, baseLabel) => {
      const early = cur.orders < 20;
      return { label, orders: block(cur.orders, avg(bases.map((b) => [b]), (s) => s[0].orders), early, baseLabel),
        net_sales: block(net(cur), avg(bases.map((b) => [b]), (s) => net(s[0])), early, baseLabel) };
    };
    const c = cvrComparison(db, brand);
    return { brand, state: 'ok', timezone: TZ[brand],
      yesterday: mk(y, weeks, 'Yesterday', 'vs 4-week weekday average'),
      today: mk(today, [lastWeek], 'Today so far', 'vs same time last week'),
      conversion: { value: c.yesterday_cvr, previous: c.previous_cvr, date: c.yesterday_date }, conversion_state: null,
      trend: complete(db, brand).slice(-14).map((d) => ({ date: d.date, orders: d.orders, revenue: round(d.revenue), net: net(d) })),
      last_order_at: hoursAgo(0.4), order_data: orderData };
  });
}

/* ------------------------------------------------------------------ Home's summary (GET /cro/home-period)
 * Same rules as the Python module cro/company.py: one store passes through unchanged; for both stores, counts and
 * money are added and rates are worked out again from the sums (conversion = checkouts / visits, average order =
 * sales / orders, revenue per visit = sales / visits), too-early is judged on the totals, a day is shown only when
 * every store has it, and the stores' monthly goals are added. The period is compared with the one before. */
const shiftDate = (iso, n) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * 86400000).toISOString().slice(0, 10);
const ratio2 = (a, b, scale = 1) => (a === null || a === undefined || !b ? null : round((a / b) * scale));
const HOME_PERIODS = ['today', 'yesterday', '7d', '30d', 'mtd'];

function homePeriodRange(period, today) {
  if (period === 'today') return [today, today];
  if (period === 'yesterday') return [shiftDate(today, -1), shiftDate(today, -1)];
  if (period === '7d' || period === '30d') return [shiftDate(today, period === '7d' ? -7 : -30), shiftDate(today, -1)];
  if (period === 'mtd') return [`${today.slice(0, 8)}01`, today];
  throw new DemoError(400, `period must be one of ${HOME_PERIODS.join(', ')}`, 'bad_request');
}

function homeStoreDays(trend, conv) {
  const by = new Map(conv.map((r) => [r.date, r]));
  return trend.map((r) => {
    const c = by.get(r.date);
    return { date: r.date, orders: r.orders, revenue: round(r.revenue), net: round(r.net), aov: ratio2(r.revenue, r.orders),
      sessions: c ? c.sessions : null, completed_checkout: c ? c.completed_checkout : null, conversion_rate: c ? c.conversion_rate : null };
  });
}

function homeCombineDays(stores) {
  const by = new Map();
  for (const days of stores) for (const d of days) by.set(d.date, [...(by.get(d.date) ?? []), d]);
  return [...by.keys()].sort().filter((k) => by.get(k).length === stores.length).map((k) => {
    const list = by.get(k);
    const visits = list.every((r) => r.sessions !== null);
    const sessions = visits ? list.reduce((n, r) => n + r.sessions, 0) : null;
    const done = visits ? list.reduce((n, r) => n + (r.completed_checkout || 0), 0) : null;
    const orders = list.reduce((n, r) => n + r.orders, 0);
    const revenue = round(list.reduce((n, r) => n + r.revenue, 0));
    return { date: k, orders, revenue, net: round(list.reduce((n, r) => n + r.net, 0)), aov: ratio2(revenue, orders), sessions,
      completed_checkout: done, conversion_rate: visits ? ratio2(done, sessions, 100) : null };
  });
}

/** The period's shopper journey and impressions (company.journey_steps and combine_seen): the complete days every store
 *  has, added up, and the rates worked out again; nothing on a period of only today. */
function homeJourney(trends, seen, from, to) {
  const [first, ...rest] = trends.map((rows) => rows.filter((r) => r.date >= from && r.date <= to));
  const dates = first.map((r) => r.date).filter((d) => rest.every((rows) => rows.some((r) => r.date === d)));
  const add = (k) => [first, ...rest].flat().filter((r) => dates.includes(r.date)).reduce((n, r) => n + r[k], 0);
  if (!dates.length || !add('sessions')) return { journey: null, seen: null };
  const sources = seen[0].sources.map((x, i) => ({ key: x.key, read: true, impressions: seen.reduce((n, s) => n + s.sources[i].impressions, 0), clicks: seen.reduce((n, s) => n + s.sources[i].clicks, 0) }));
  const shown = sources.reduce((n, x) => n + x.impressions, 0), clicked = sources.reduce((n, x) => n + x.clicks, 0);
  return {
    journey: { from: dates[0], to: dates.at(-1), sessions: add('sessions'), added_to_cart: add('added_to_cart'), reached_checkout: add('reached_checkout'),
      completed_checkout: add('completed_checkout'), conversion_rate: ratio2(add('completed_checkout'), add('sessions'), 100) },
    seen: { impressions: shown, clicks: clicked, click_rate: rate(clicked, shown), sources, search_pages: 'all', search_to: seen.map((s) => s.search_to).filter(Boolean).sort()[0] ?? null },
  };
}

function homeCombineSeries(stores) {
  if (!stores.length || stores.some((s) => s.length !== stores[0].length)) return [];
  return stores[0].map((row, i) => ({ date: row.date, orders: stores.reduce((n, s) => n + s[i].orders, 0),
    revenue: round(stores.reduce((n, s) => n + s[i].revenue, 0)), net: round(stores.reduce((n, s) => n + s[i].net, 0)) }));
}

function homeAdded(blocks) {
  const total = (k) => (blocks.some((b) => b[k] === null || b[k] === undefined) ? null : round(blocks.reduce((n, b) => n + b[k], 0)));
  return [total('value'), total('baseline_value')];
}

function homeVisits(days, from, to) {
  const picked = days.filter((d) => d.date >= from && d.date <= to && d.sessions !== null);
  return [picked.reduce((n, d) => n + d.sessions, 0), picked.reduce((n, d) => n + (d.completed_checkout || 0), 0)];
}

function homeCombineMetrics(parts, days, current, previous, partial) {
  const label = parts[0].orders.baseline_label;
  const [orders, ordersB] = homeAdded(parts.map((p) => p.orders));
  const [revenue, revenueB] = homeAdded(parts.map((p) => p.revenue));
  const early = (orders || 0) < 20;
  const out = { orders: block(orders, ordersB, early, label), revenue: block(revenue, revenueB, early, label),
    aov: block(ratio2(revenue, orders), ratio2(revenueB, ordersB), early, label) };
  const [sessions, done] = homeVisits(days, ...current);
  const [baseSessions, baseDone] = homeVisits(days, ...previous);
  if (!sessions) {
    out.conversion_rate = { ...block(null, null, true, label), sessions: null, base_label: 'Shopify reports sessions for complete days only' };
    return out;
  }
  const earlyS = sessions < 500;
  const baseS = baseSessions || null;
  out.conversion_rate = { ...block(ratio2(done, sessions, 100), ratio2(baseDone, baseS, 100), earlyS, label),
    sessions, baseline_sessions: baseS, base_label: `${orders || 0} orders from ${sessions.toLocaleString('en-US')} sessions` };
  out.sessions = block(sessions, baseS, earlyS, label);
  if (!partial) out.revenue_per_session = block(ratio2(revenue, sessions), ratio2(revenueB, baseS), earlyS, label);
  return out;
}

function homeCombineBreakdown(parts, tooEarly) {
  const label = parts[0].baseline_label;
  return { baseline_label: label, too_early: tooEarly, rows: parts[0].rows.map((row) => {
    const [value, base] = homeAdded(parts.map((p) => p.rows.find((r) => r.key === row.key)));
    return { key: row.key, label: row.label, ...block(value, base, tooEarly, label) };
  }) };
}

function homeMonthGoal(goals, sales, today) {
  if (!goals.length || goals.some((g) => !(g > 0)) || sales.some((v) => v === null || v === undefined)) return null;
  const goal = round(goals.reduce((n, g) => n + g, 0));
  const got = round(sales.reduce((n, v) => n + v, 0));
  const [y, m, d] = today.split('-').map(Number);
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const expected = (goal * d) / days;
  return { month: new Date(Date.UTC(y, m - 1, 1)).toLocaleString('en-US', { month: 'long', timeZone: 'UTC' }), goal, sales: got,
    pct: round((got / goal) * 100, 1), pace_pct: expected ? round((got / expected) * 100, 1) : null, day: d, days };
}

const WEEKDAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const shift = (iso, n) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * 864e5).toISOString().slice(0, 10);
const span = (from, to) => Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 864e5) + 1;
const dayLabel = (iso) => `${WEEKDAY[new Date(`${iso}T12:00:00Z`).getUTCDay()]} ${Number(iso.slice(8))} ${new Date(`${iso}T12:00:00Z`).toLocaleString('en-US', { month: 'short', timeZone: 'UTC' })}`;

/** The chosen days and their comparison day-sets, like modules/cro/periods.py range_plan(). Older `period`
 *  and `days` parameters are turned into a range first. */
function plan(db, brand, query, fallbackDays = null, includeToday = true) {
  const all = rows(db, brand);
  const today = all[all.length - 1].date;
  let from = query.from;
  let to = query.to;
  if (!from && !to) {
    const days = Number(query.days) || fallbackDays;
    if (days) {
      to = includeToday ? today : shift(today, -1);
      from = shift(to, -(days - 1));
    } else if (query.period === 'today') { from = today; to = today; }
    else if (query.period === 'last7') { to = shift(today, -1); from = shift(to, -6); }
    else { from = shift(today, -1); to = from; }
  }
  from = from || to;
  to = to || from;
  if (from > to) throw new DemoError(400, 'The start date is after the end date.', 'bad_request');
  if (from > today) throw new DemoError(400, 'The range starts in the future.', 'bad_request');
  if (to > today) to = today;
  const n = span(from, to);
  if (n > 366) throw new DemoError(400, 'Pick at most 366 days.', 'bad_request');
  let compare = ['previous', 'previous_year', 'previous_year_dow', 'last_week', '4week_avg', 'custom', 'none'].includes(query.compare) ? query.compare
    : (n === 1 && to < today ? '4week_avg' : 'previous');
  if (compare === '4week_avg' && n !== 1) compare = 'previous';
  if (compare === 'custom' && !/^\d{4}-\d{2}-\d{2}$/.test(query.cfrom ?? '')) compare = 'previous';
  if (compare === 'custom' && query.cfrom >= from) throw new DemoError(400, 'The comparison must start before the chosen days.', 'bad_request');
  const byDay = byDate(db, brand);
  const daysOf = (start, count) => Array.from({ length: count }, (_, i) => shift(start, i));
  const pick = (list) => list.map((d) => byDay.get(d)).filter(Boolean);
  const current = daysOf(from, n);
  // The demo keeps 70 days, so a year back has no days: the comparison then shows as empty, as a store without history would.
  const back = compare === 'none' ? [] : compare === 'last_week' ? [7] : compare === '4week_avg' ? [7, 14, 21, 28]
    : compare === 'previous_year' ? [365] : compare === 'previous_year_dow' ? [364] : compare === 'custom' ? [span(query.cfrom, from) - 1] : [n];
  const partial = to === today;
  const baselines = back.map((b) => pick(daysOf(shift(from, -b), n)).map((d, i, a) => (partial && i === a.length - 1 ? { ...d, ...scale(d, 0.55) } : d)));
  const baseLabel = compare === 'none' ? 'no comparison' : compare === 'previous_year' ? 'vs same dates last year'
    : compare === 'previous_year_dow' ? 'vs last year (same weekdays)' : compare === 'custom' ? `vs ${dayLabel(query.cfrom).slice(4)} - ${dayLabel(shift(query.cfrom, n - 1)).slice(4)}`
    : compare === 'last_week' ? (n === 1 ? `vs same ${dayLabel(from).slice(0, 3)} last week` : 'vs same days a week earlier')
    : compare === '4week_avg' ? `vs 4-week ${dayLabel(from).slice(0, 3)} average` : (n === 1 ? 'vs previous day' : `vs previous ${n} days`);
  const label = (n === 1 ? dayLabel(from) : `${dayLabel(from).slice(4)} - ${dayLabel(to).slice(4)} (${n} days)`) + (partial ? ', so far' : '');
  return { from, to, n, compare, label, baseLabel, partial, current: pick(current), baselines };
}
const info = (p) => ({ period: 'range', period_label: p.label, compare: p.compare, baseline_label: p.baseLabel, is_partial: p.partial, from: p.from, to: p.to });
const scale = (d, f) => Object.fromEntries(['sessions', 'cart', 'checkout', 'done', 'orders', 'revenue', 'subtotal', 'discounts', 'tax', 'refunded'].map((k) => [k, Math.round(d[k] * f * 100) / 100]));
const avg = (sets, fn) => round(sets.reduce((a, s) => a + fn(s), 0) / sets.length);
const stats = (set) => {
  const orders = sum(set, 'orders');
  const revenue = round(sum(set, 'revenue'));
  return { orders, revenue, aov: orders ? round(revenue / orders) : 0 };
};
const sales = (set) => {
  const subtotal = sum(set, 'subtotal');
  const discounts = sum(set, 'discounts');
  const refunded = sum(set, 'refunded');
  return { orders: sum(set, 'orders'), total: round(sum(set, 'revenue')), gross: round(subtotal + discounts), discounts: round(discounts),
    returns: round(refunded), net: round(subtotal - refunded), shipping: 0, tax: round(sum(set, 'tax')) };
};
function funnelRow(d) {
  if (!d) return { date: '', sessions: 0, added_to_cart: 0, reached_checkout: 0, completed_checkout: 0, cart_rate: null, checkout_rate: null, conversion_rate: null,
    cart_abandonment_rate: null, checkout_abandonment_rate: null, checkout_completion_rate: null };
  return {
    date: d.date, sessions: d.sessions, added_to_cart: d.cart, reached_checkout: d.checkout, completed_checkout: d.done,
    cart_rate: rate(d.cart, d.sessions, 1), checkout_rate: rate(d.checkout, d.sessions, 1), conversion_rate: rate(d.done, d.sessions),
    cart_abandonment_rate: rate(d.cart - d.done, d.cart, 1), checkout_abandonment_rate: rate(d.checkout - d.done, d.checkout, 1),
    checkout_completion_rate: rate(d.done, d.checkout, 1),
  };
}
function cvrComparison(db, brand) {
  const c = complete(db, brand);
  const y = funnelRow(c[c.length - 1]);
  const p = funnelRow(c[c.length - 2]);
  return { yesterday_date: y.date, yesterday_cvr: y.conversion_rate, previous_date: p.date, previous_cvr: p.conversion_rate,
    drop_percent: p.conversion_rate ? round(((p.conversion_rate - y.conversion_rate) / p.conversion_rate) * 100) : null };
}
function health(set) {
  const total = sum(set, 'orders');
  const share = (n) => ({ count: n, pct: total ? round((n / total) * 100, 1) : 0 });
  const refunded = sum(set, 'refundedOrders');
  const cancelled = sum(set, 'cancelled');
  const paid = Math.min(sum(set, 'paid'), total - refunded - cancelled);
  return { days: set.length, total_orders: total, paid: share(paid), refunded: share(refunded), cancelled: share(cancelled), pending: share(Math.max(0, total - paid - refunded - cancelled)) };
}
function productRows(db, brand, days) {
  const list = db.cro.products[brand].map((p) => {
    const units = days <= 7 ? p.units7 : Math.round(p.units30 * (days / 30));
    return { product_id: p.product_id, name: p.name, product_type: p.product_type, quantity: units, revenue: round(units * p.price), orders: Math.max(1, Math.round(units * 0.85)) };
  }).sort((a, b) => b.revenue - a.revenue);
  const revs = list.map((p) => p.revenue);
  const top = revs[Math.max(0, Math.floor(revs.length / 3) - 1)];
  const low = revs[Math.max(0, Math.floor((2 * revs.length) / 3))];
  return list.map((p) => ({ ...p, performance_status: p.revenue >= top ? 'top' : p.revenue <= low ? 'low' : 'average' }));
}
const rulesOf = (db, store) => db.cro.rules.filter((r) => r.store === store);
function checkKeyword(kind, body) {
  if (kind === 'no_product_orders' && !String(body.product_keyword || '').trim()) throw new DemoError(400, 'Give a product keyword of 1 to 100 characters.', 'bad_request');
}
function checkThreshold(kind, v) {
  const t = Number(v);
  if (!(t > 0) || (kind === 'cvr_drop' && t > 100)) throw new DemoError(400, 'The threshold must be above 0 (and at most 100 for a conversion-rate drop).', 'bad_request');
  return round(t);
}

/* ------------------------------------------------------------------ products, batch 4 (modules/cro/products.py) */
const GROUP_LABELS = { star: 'Stars', hidden_gem: 'Hidden gems', leaky: 'Leaky', dead_weight: 'Dead weight' };
const BANDS = [[0, 25], [25, 50], [50, 75], [75, 100], [100, 150], [150, 200], [200, 300], [300, null]];
const bandLabel = (lo, hi) => (hi === null ? `$${lo}+` : lo ? `$${lo}-${hi - 1}` : `Under $${hi}`);
const median = (xs) => { const s = [...xs].sort((a, b) => a - b); const m = Math.floor(s.length / 2); return s.length ? (s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2) : 0; };
// Demo product views per sold unit and how well each turns views into carts (fixed, so the groups are stable).
const VIEW_SHAPE = { 0: [60, 0.55], 1: [26, 1.1], 2: [14, 1.6], 3: [40, 0.7], 4: [9, 1.4], 5: [30, 0.9] };
function classifyDemo(rows) {
  const seen = rows.filter((p) => p.views);
  const peer = (m) => { const v = m.reduce((a, p) => a + p.views, 0); return { cr: v ? m.reduce((a, p) => a + p.view_orders, 0) / v : 0, med: median(m.map((p) => p.views)) }; };
  const members = {};
  for (const p of seen) (members[p.category] ??= []).push(p);
  const store = peer(seen);
  for (const p of seen) {
    const own = members[p.category].length >= 3;   // smaller categories are compared with all products
    const { cr, med } = own ? peer(members[p.category]) : store;
    const raw = p.view_orders / p.views;
    const adjusted = (p.view_orders + 200 * cr) / (p.views + 200);
    const many = p.views >= med;
    const good = cr > 0 && adjusted >= cr;
    const group = good ? (many ? 'star' : 'hidden_gem') : (many ? 'leaky' : 'dead_weight');
    Object.assign(p, { compared_with: own ? p.category : 'All products', category_rate: round(cr * 100), adjusted_rate: round(adjusted * 100), vs_category_pts: round((adjusted - cr) * 100), group,
      left_on_table: group === 'leaky' && cr > raw ? round(p.views * (cr - raw) * p.price) : 0 });
  }
}
function productInsights(db, brand, p) {
  const ready = brand === 'ridhi';   // like the real stores: CPC's GA4 only started recently
  const viewDays = ready ? p.n : Math.min(2, p.n);
  const list = productRows(db, brand, p.n);
  const rows = list.map((r, k) => {
    const src = db.cro.products[brand].find((x) => x.product_id === r.product_id);
    const [perUnit, strength] = VIEW_SHAPE[k % 6];
    const views = Math.round(r.quantity * perUnit * (viewDays / p.n));
    const viewOrders = Math.round(r.orders * (viewDays / p.n));
    const gross = round(r.revenue * 1.06);
    const refunded = round(gross * [0.081, 0.012, 0.02, 0.046, 0.0, 0.03][k % 6]);
    const carts = Math.round(views * 0.08 * strength);
    return { product_id: r.product_id, name: r.name, category: src.product_type, orders: r.orders, items: r.quantity, net_sales: round(gross - refunded - r.revenue * 0.06),
      gross_sales: gross, discounts: round(r.revenue * 0.06), refunded, refund_rate: rate(refunded, gross, 1), price: src.price, handle: r.name.toLowerCase().replace(/[^a-z0-9]+/g, '-'),
      views, add_to_carts: carts, add_to_cart_rate: rate(carts, views, 1), view_orders: viewOrders, conversion_rate: rate(viewOrders, views), group: null };
  });
  rows.push({ product_id: 9100, name: 'Demo Viewed-only Runner', category: 'Runners', orders: 0, items: 0, net_sales: 0, gross_sales: 0, discounts: 0, refunded: 0, refund_rate: null,
    price: 36, handle: 'demo-viewed-only-runner', views: ready ? 640 : 40, add_to_carts: ready ? 9 : 1, add_to_cart_rate: ready ? 1.4 : 2.5, view_orders: 0, conversion_rate: 0, group: null });
  if (ready) classifyDemo(rows);
  const days = Array.from({ length: viewDays }, (_, i) => shift(p.to, -(viewDays - 1 - i)));
  const views = ready
    ? { state: 'ready', days: viewDays, window_days: p.n, from: days[0], to: days.at(-1), unmatched_views: 0,
      message: `Views and add-to-carts from GA4 for ${viewDays} day${viewDays === 1 ? '' : 's'}; conversion uses the orders of the same days.` + (viewDays < 14 ? ' The groups settle as more days come in (best after 14).' : '') }
    : { state: 'collecting', days: viewDays, window_days: p.n, from: days[0], to: days.at(-1), unmatched_views: 0,
      message: `GA4 has product views for ${viewDays} of the ${p.n} day${p.n === 1 ? '' : 's'} so far; the groups and the fix-first list show once it has 7.` };
  const gross = rows.reduce((a, r) => a + (r.gross_sales || 0), 0);
  const refunded = rows.reduce((a, r) => a + (r.refunded || 0), 0);
  const listed = rows.filter((r) => r.gross_sales >= 300 && r.refunded)
    .map(({ product_id, name, category, gross_sales, refunded: rf, refund_rate }) => ({ product_id, name, category, gross_sales, refunded: rf, refund_rate }));
  const groups = ready ? {
    groups: Object.keys(GROUP_LABELS).map((g) => {
      const m = rows.filter((r) => r.group === g);
      return { group: g, label: GROUP_LABELS[g], products: m.length, views: m.reduce((a, r) => a + r.views, 0), net_sales: round(m.reduce((a, r) => a + r.net_sales, 0)),
        top: [...m].sort((a, b) => b.views - a.views).slice(0, 3).map((r) => r.name) };
    }),
    fix_first: rows.filter((r) => r.group === 'leaky' && r.left_on_table).sort((a, b) => b.left_on_table - a.left_on_table).slice(0, 10)
      .map(({ product_id, name, category, handle, views: v, add_to_cart_rate, view_orders, conversion_rate, compared_with, category_rate, price, left_on_table }) =>
        ({ product_id, name, category, handle, views: v, add_to_cart_rate, view_orders, conversion_rate, compared_with, category_rate, price, left_on_table })),
  } : null;
  if (groups) groups.left_on_table = round(groups.fix_first.reduce((a, r) => a + r.left_on_table, 0));
  const totalOrders = sum(p.current, 'orders');
  const acc = {};
  for (const r of rows) {
    const [lo, hi] = BANDS.find(([a, b]) => r.price >= a && (b === null || r.price < b));
    const b = acc[lo] ?? (acc[lo] = { lo, hi, products: 0, items: 0, net_sales: 0, views: 0, orders: 0, vo: 0 });
    b.products += 1; b.items += r.items; b.net_sales += r.net_sales; b.views += r.views; b.orders += r.orders; b.vo += r.view_orders;
  }
  const net = Object.values(acc).reduce((a, b) => a + b.net_sales, 0);
  const price_bands = BANDS.filter(([lo]) => acc[lo]).map(([lo]) => {
    const b = acc[lo];
    return { band: bandLabel(b.lo, b.hi), from: b.lo, products: b.products, orders: Math.min(b.orders, totalOrders), items: b.items, net_sales: round(b.net_sales),
      share_of_sales: rate(b.net_sales, net, 1), views: ready ? b.views : null, conversion_rate: ready ? rate(b.vo, b.views) : null };
  });
  const names = rows.map((r) => r.name);
  const pair = (a, b, together, aOrders, bOrders) => ({ a: names[a], b: names[b], orders_together: together, a_orders: aOrders, b_orders: bOrders,
    pct_of_a: rate(together, aOrders, 1), pct_of_b: rate(together, bOrders, 1), lift: round((together / totalOrders) / ((aOrders / totalOrders) * (bOrders / totalOrders)), 1) });
  const o = rows.map((r) => Math.max(1, r.orders));
  const bought_together = { orders: totalOrders, multi_product_orders: Math.round(totalOrders * 0.38), multi_share: 38.0, min_orders_together: 2,
    rows: [pair(0, 4, Math.round(o[4] * 0.45), o[0], o[4]), pair(1, 2, Math.round(o[2] * 0.4), o[1], o[2]), pair(0, 2, Math.round(o[2] * 0.12), o[0], o[2]),
      pair(1, 3, Math.max(2, Math.round(o[3] * 0.08)), o[1], o[3])].filter((r) => r.orders_together >= 2).sort((a, b) => b.orders_together - a.orders_together) };
  rows.sort((a, b) => b.net_sales - a.net_sales || a.name.localeCompare(b.name));
  return { products: rows, sales_source: 'shopify', sales_error: null, catalog_error: null, views, views_source: 'ga4',
    refunds: { store_refund_rate: rate(refunded, gross, 1), total_refunded: round(refunded), refunded_without_product: round(refunded * 0.12), min_gross_sales: 300,
      products_with_refunds: rows.filter((r) => r.refunded).length, by_rate: [...listed].sort((a, b) => b.refund_rate - a.refund_rate).slice(0, 10),
      by_amount: [...listed].sort((a, b) => b.refunded - a.refunded).slice(0, 10) },
    groups, price_bands, bought_together };
}
function discountSummary(set, codeShare) {
  const orders = sum(set, 'orders');
  const gross = sum(set, 'subtotal') + sum(set, 'discounts');
  const CODES = [['WELCOME10', 0.42, 0.1, 1.04], ['SPRING15', 0.21, 0.15, 0.93], ['VIP', 0.12, 0.1, 1.36], ['BUNDLE20', 0.09, 0.2, 1.22], ['FREESHIP', 0.08, 0.0, 0.88],
    ['FRIENDS', 0.05, 0.1, 0.97], ['SORRY5', 0.03, 0.05, 0.9]];
  const aov = orders ? gross / orders : 0;
  const block = (n, g, d, a) => ({ orders: n, share_of_orders: rate(n, orders, 1), net_sales: round(g - d), aov: n ? round(a) : null, discount_given: round(d), discount_pct: rate(d, g, 1) });
  const withN = Math.round(orders * codeShare);
  const codes = CODES.map(([code, share, pct, lift]) => { const n = Math.max(1, Math.round(withN * share)); const g = n * aov * lift; return { code, ...block(n, g, g * pct, (g - g * pct) / n) }; });
  const wg = codes.reduce((a, c) => a + c.net_sales + c.discount_given, 0);
  const wd = codes.reduce((a, c) => a + c.discount_given, 0);
  const og = gross - wg;
  const od = Math.max(0, sum(set, 'discounts') - wd);
  return { total_orders: orders, with_code: block(withN, wg, wd, (wg - wd) / Math.max(1, withN)),
    without_code: block(orders - withN, og, od, (og - od) / Math.max(1, orders - withN)), codes, code_count: codes.length + 9 };
}

/** Sample Impressions step (modules/cro/service.py journey_seen): Google search about 20 showings a visit with 2% clicked,
 *  Meta ads about 9 a visit with 1.4% landing; Google's figures reach 3 days before the newest day. */
function journeySeenDemo(db, brand, query) {
  const all = complete(db, brand);
  const last = all[all.length - 1].date;
  const to = query.to && query.to < last ? query.to : last;
  const from = query.from && query.from <= to ? query.from : to;
  const searchTo = all[Math.max(0, all.length - 4)].date;
  const days = all.filter((d) => d.date >= from && d.date <= to);
  const visits = (list) => sum(list, 'sessions');
  const search = { key: 'search', read: true, impressions: Math.round(visits(days.filter((d) => d.date <= searchTo)) * 20) };
  search.clicks = Math.round(search.impressions * 0.02);
  const ads = { key: 'ads', read: true, impressions: Math.round(visits(days) * 9) };
  ads.clicks = Math.round(ads.impressions * 0.014);
  const shown = search.impressions + ads.impressions, clicked = search.clicks + ads.clicks;
  return { on: true, brand, window: { from, to, base_from: null, base_to: null }, impressions: shown, clicks: clicked, click_rate: rate(clicked, shown),
    sources: [search, ads], search_pages: 'all', search_to: to > searchTo ? searchTo : null };
}

/** CRO > Action plan > Decisions: the two kinds of card, in the server's own shape. */
function decisionsDemo(db, brand) {
  const store = brand === 'cpc' ? 'Cotton Print Club' : 'Ridhi Block Print';
  const stop = {
    key: 'old_codes', title: 'Stop the old code CYBER20', who: 'Store team', needs_yes: true, sure: true, unsure: '',
    why: 'Cyber Monday is over, but this code still works and has no end date. In the last 7 days 96 of 287 orders used it. Our offer now is XMAS15.',
    steps: ['In Shopify, open Discounts, open CYBER20 and press Deactivate.', 'Look in the Omnisend emails and the ads: if one still names an old code, change it to XMAS15.'],
    watch: 'Orders may fall a little, because some shoppers came for the bigger discount. Look at orders and sales per visit again after 7 days.',
    facts: ['CYBER20: 96 of 287 orders, 20% off on average', 'XMAS15 (the one to keep): 73 of 287 orders, 15% off on average'],
  };
  const look = {
    key: 'other_codes', title: 'Find out who uses SHOP75, then stop it if nobody needs it', who: 'Store team', needs_yes: true, sure: false,
    unsure: 'An email or a partner may be using it on purpose. Shopify does not say.',
    why: 'It is an older code with no end date that shoppers still use beside XMAS15.',
    steps: ['Search the Omnisend emails and partner posts for SHOP75.', 'Found in none: stop it in Shopify > Discounts. Found in one: keep it and set an end date.'],
    watch: '', facts: ['SHOP75: 17 of 287 orders, 20% off on average'],
  };
  // The two payment alerts (modules/cro/payment_alert.py): CPC shows the one of this moment, Ridhi yesterday's.
  const alert = { who: 'Store team', needs_yes: false, sure: true, urgent: true, unsure: '', order: -1 };
  const alerts = [brand === 'cpc' ? { ...alert, key: 'no_orders', title: 'Check the checkout now: no order for 5 hours', facts: [],
    why: 'About 10 orders usually come in this time, but none has come since 10:05 AM (store time; last look 3:20 PM). The checkout or the payments may have stopped. A quiet day can look the same, so check first.',
    steps: ['Open the store in a private window on a phone, add a product and go to the payment step. The card fields must open. Stop before paying.', 'In Shopify, open Settings > Payments. Look for a warning, or a way to pay that is switched off.'],
    watch: 'This card goes away by itself within about half an hour of the next order.' }
  : { ...alert, key: 'payments_failed', title: 'Find out why payments failed yesterday',
    why: '12 payment tries failed, and 61 shoppers tried to pay: 20 for every 100. Usually it is about 4 in 100. 12 of them did not pay in the end.',
    steps: ['In Shopify, open Settings > Payments. Look for a warning, or a setting that was changed that day.', 'Open Orders > Abandoned checkouts and look at a few from that day: the timeline can say why a payment failed.'],
    watch: 'Shopify gives these numbers about a day late. This card goes away by itself when the next day is fine.',
    facts: ['Shoppers who tried to pay: 61', 'Shoppers who paid: 49', 'Payment tries that failed: 12'] }];
  const gap = (key, order, c) => ({ key: `store_gap:${key}`, who: 'Store team', needs_yes: true, sure: true, unsure: '', watch: '', facts: [], seen: dayAgo(1), order, ...c });
  const gaps = [
    gap('restarting_timer', 0, { title: 'Stop the sale timer that starts again', why: 'The timer starts at 24 hours for every new visitor. The sale does not end when the timer does, so it is not true.',
      steps: ['In the theme editor, find the sale timer and turn it off.'], check: 'Open the store in a private window twice. The time left must go on, not start at 24 hours.' }),
    gap('add_to_cart_low', 2, { title: 'Move the Add to Cart button up', why: 'On a computer a shopper must scroll before Add to Cart shows.', who: 'Developer',
      steps: ['On the product page, use this order: price, size, Add to Cart, then the bundles.'], check: 'Open a product on a computer. You should see Add to Cart without scrolling.' }),
    gap('delivery_date', 4, { title: 'Say when the order arrives', why: 'No product page says when the order arrives.', wait: 'Start in January',
      steps: ['Show "Order today, arrives by ..." beside Add to Cart.'], check: 'Open a product. You should see when it arrives.' }),
    gap('size_help', 4, { title: 'Put the size help beside the sizes', why: 'The size guide is behind a small link.', needs_yes: false, wait: 'Start in January',
      steps: ['Open the size guide from a clear button right under the sizes.'], check: 'Open a product on a phone. The size help should be beside the sizes.' }),
  ];
  const words = (c) => [`${store}: ${c.title}`, '', `Why: ${c.why}`, '', 'What to do:', ...c.steps.map((s, i) => `${i + 1}. ${s}`), ...(c.unsure ? ['', `Not sure yet: ${c.unsure}`] : []), ...(c.needs_yes ? ['', 'Please reply yes or no before anyone changes it.'] : [])].join('\n');
  const cards = [{ ...stop, order: 1 }, { ...look, order: 3 }, ...alerts, ...gaps].sort((a, b) => a.order - b.order).map((c, i) => ({ seen: null, check: '', wait: '', urgent: false, ...c, order: i, message: words(c) }));
  const is = (status) => (c) => !c.urgent && db.cro.recStatus[STORE[brand]]?.[c.key] === status;   // the team pressed "Fixed" or "Ignore"
  const list = (status) => cards.filter(is(status)).map((c) => ({ ...c, fixed_on: dayAgo(0) }));
  return { on: true, today: dayAgo(0), decisions: cards.filter((c) => !is('done')(c) && !is('ignored')(c)), fixed: list('done'), ignored: list('ignored'), not_checked: [], complete: true };
}

/** Sample goal pace (modules/cro/goal_pace.py, CRO_GOAL_PACE) from the demo's daily revenue: the same rules, kept short.
 * Each day's share of its month follows the same weekday 52 weeks back, else the last 12 weeks' weekday pattern. */
function goalPaceDemo(db, brand) {
  const goal = db.cro.goals?.[brand] ?? 0;
  const all = rows(db, brand);
  const today = all[all.length - 1].date;
  if (!goal) return { on: true, brand, today, goal };
  const sales = new Map(all.slice(0, -1).map((d) => [d.date, Math.round(d.revenue * 100)]));
  const monthDays = (iso) => { const n = new Date(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7), 0)).getUTCDate();
    return Array.from({ length: n }, (_, i) => `${iso.slice(0, 7)}-${String(i + 1).padStart(2, '0')}`); };
  const dow = (iso) => (new Date(`${iso}T00:00:00Z`).getUTCDay() + 6) % 7;
  const monday = shiftDate(today, -dow(today));
  const week = Array.from({ length: 7 }, (_, i) => shiftDate(monday, i));
  const months = [...new Set([...week, today].map((d) => d.slice(0, 7)))].map((m) => `${m}-01`);
  const lastYear = (m) => { const back = monthDays(m).map((d) => shiftDate(d, -364));
    if (!back.every((d) => sales.has(d)) || back.filter((d) => sales.get(d) > 0).length < 0.8 * back.length) return null;
    const t = back.reduce((a, d) => a + sales.get(d), 0); return new Map(monthDays(m).map((d) => [d, sales.get(shiftDate(d, -364)) / t])); };
  const usual = Array.from({ length: 7 }, (_, i) => { let v = 0; for (let w = 1; w <= 12; w += 1) v += sales.get(shiftDate(monday, -7 * w + i)) ?? 0; return v / 12; });
  const byWeekday = (m) => { const t = monthDays(m).reduce((a, d) => a + usual[dow(d)], 0); return new Map(monthDays(m).map((d) => [d, usual[dow(d)] / t])); };
  const ly = months.map(lastYear);
  const method = ly.every(Boolean) ? 'last_year' : 'weekdays';
  const shares = new Map((method === 'last_year' ? ly : months.map(byWeekday)).flatMap((m) => [...m]));
  const period = (days) => { const done = days.filter((d) => d < today);
    const target = days.reduce((a, d) => a + goal * 100 * shares.get(d), 0), soFar = done.reduce((a, d) => a + goal * 100 * shares.get(d), 0);
    const sold = done.reduce((a, d) => a + (sales.get(d) ?? 0), 0), gap = sold - soFar;
    return { from: days[0], to: days[days.length - 1], complete_days: done.length, days: days.length, target: Math.round(target) / 100,
      target_so_far: Math.round(soFar) / 100, sales_so_far: Math.round(sold) / 100, state: !done.length ? 'not_started' : Math.round(gap) >= 0 ? 'on_pace' : 'behind', gap: Math.round(Math.abs(gap)) / 100 }; };
  const month = period(monthDays(today));
  const passed = monthDays(today).filter((d) => d < today).reduce((a, d) => a + shares.get(d), 0);
  return { on: true, brand, today, goal, method, compared_through: shiftDate(today, -1), week: period(week), month,
    projected_month_end: passed < 0.2 ? null : round(month.sales_so_far / passed), min_share_for_projection: 20 };
}

/** Sample basket analysis (modules/cro/baskets.py, CRO_BUNDLES): the demo's bought-together pairs with support,
 * confidence both ways, lift and revenue, plus two product-type pairs. Shown as with CRO_BASKET_RULES on: each pair
 * has a trust label and extra orders, and ideas need a real link. The demo labels pairs by lift (no chance test). */
function basketsDemo(bt) {
  const n = bt.orders;
  const total = n * 92;
  const pair = (a, b, together, aOrders, bOrders, each) => ({ key: `${a}|${b}`, a, b, orders_together: together, a_orders: aOrders, b_orders: bOrders,
    support: rate(together, n, 2), confidence_a_b: rate(together, aOrders, 1), confidence_b_a: rate(together, bOrders, 1),
    lift: round((together * n) / (aOrders * bOrders), 2), revenue: round(together * each), revenue_share: rate(together * each, total, 1),
    trust: demoTrust(together, (together * n) / (aOrders * bOrders)), extra_orders: round(together - (aOrders * bOrders) / n, 1) });
  const pairs = bt.rows.map((r, i) => pair(r.a, r.b, r.orders_together, r.a_orders, r.b_orders, 140 - i * 20));
  const ideas = pairs.filter((x) => x.trust === 'real');
  const families = [pair('Quilts', 'Pillow covers', Math.round(n * 0.06), Math.round(n * 0.3), Math.round(n * 0.12), 210),
    pair('Tablecloths', 'Napkins', Math.round(n * 0.05), Math.round(n * 0.2), Math.round(n * 0.09), 120)].filter((x) => x.orders_together >= 2);
  return { orders: n, multi_product_orders: bt.multi_product_orders, total_revenue: total, min_bundle_orders: 5, min_pair_orders: 2,
    ideas_by_lift: [...ideas].sort((x, y) => y.lift - x.lift).slice(0, 8), ideas_by_revenue: [...ideas].sort((x, y) => y.revenue - x.revenue).slice(0, 8),
    idea_count: ideas.length, pairs, pair_count: pairs.length, families,
    trust: { min_orders: 5, chance_limit: 0.05 }, trust_counts: countBy(pairs, (x) => x.trust, ['real', 'maybe', 'chance', 'few']),
    designs: designsDemo(n, bt.multi_product_orders), sets: setsDemo(n) };
}

/** Sample sets of three (modules/cro/baskets.py sets_of_three, CRO_BASKET_RULES phase 3): a quilt with its two pillow
 *  covers, and a tablecloth with its napkins and runner; listed as if the days held enough 3+ product orders. */
function setsDemo(n) {
  const row = (key, a, b, then, together, ab) => ({ key, a, b, then, orders_together: together, ab_orders: ab, support: rate(together, n, 2),
    confidence: rate(together, ab, 1), lift: round((together * n) / (ab * (together + 9)), 2), chance: 0, corrected_chance: 0, trust: 'real' });
  const rows = [row('d1', 'Mughal Buta Blue Bed Pillow Cover', 'Mughal Buta Blue Piping Pillow Cover', 'Mughal Buta Blue Quilt', 34, 34),
    row('d2', 'Asparagus Green Bed Pillow Cover', 'Asparagus Green Piping Pillow Cover', 'Asparagus Green Quilt', 27, 29),
    row('d3', 'Agate Green Tablecloth', 'Agate Green Napkins', 'Agate Green Table Runner', 9, 14)];
  return { max_products: 12, left_out: 2, orders_with_three: 412, min_orders_with_three: 300, enough: true, set_count: rows.length, rows };
}

/** Sample matching designs (modules/cro/designs.py, CRO_BASKET_RULES phase 2): a few designs bought as sets, most orders
 *  first, each with its usual combination of product types. */
function designsDemo(n, multi) {
  const rows = [['Asparagus Green', 'Pillow covers + Quilts', 0.07, 260], ['Agate Green', 'Napkins + Tablecloths', 0.05, 150],
    ['Slate Blue Stripe', 'Napkins + Tablecloths', 0.035, 140], ['Dark Salmon Pink', 'Pillow covers + Quilts', 0.03, 250],
    ['Oak Brown', 'Table runners + Tablecloths', 0.02, 120]]
    .map(([design, combo, share, each]) => ({ design, orders: Math.round(multi * share), combo, combo_orders: Math.max(1, Math.round(multi * share * 0.7)),
      revenue: round(Math.round(multi * share) * each) })).filter((x) => x.orders >= 1);
  const matching = Math.round(multi * 0.22);
  return { orders: n, multi_product_orders: multi, matching_orders: matching, matching_share: rate(matching, multi, 1), named_share: 97.6,
    design_count: rows.length, rows };
}

/** The demo's stand-in for the chance test: 5+ orders, then by how much above chance. */
function demoTrust(together, lift) {
  if (together < 5) return 'few';
  return lift >= 1.5 ? 'real' : lift > 1.2 ? 'maybe' : 'chance';
}

function countBy(rows, keyOf, keys) {
  return Object.fromEntries(keys.map((k) => [k, rows.filter((r) => keyOf(r) === k).length]));
}

/** Sample promo code health (modules/cro/promo_codes.py, CRO_CODE_HEALTH): revenue and trend per code, and the codes
 * to check. SPRING15 is new; two sample codes stopped and two live codes had no orders. */
function codeHealth(now, before) {
  const total = round(now.with_code.net_sales + now.without_code.net_sales);
  const prev = new Map((before?.codes ?? []).map((c) => [c.code, c]));
  const codes = Object.fromEntries(now.codes.map((c) => {
    const b = c.code === 'SPRING15' ? null : prev.get(c.code);
    return [c.code, { revenue: c.net_sales, revenue_share: rate(c.net_sales, total, 1), previous_orders: before ? (b?.orders ?? 0) : null,
      orders_change_pct: b?.orders ? round(((c.orders - b.orders) / b.orders) * 100, 1) : null,
      revenue_change_pct: b?.net_sales ? round(((c.net_sales - b.net_sales) / b.net_sales) * 100, 1) : null, is_new: !!before && !b }];
  }));
  const stopped = before ? [{ code: 'AUTUMN20', previous_orders: 9, previous_revenue: 1240 }, { code: 'NEWSLETTER', previous_orders: 3, previous_revenue: 310 }] : [];
  const unused = [{ code: 'TABLE25', title: 'Tablecloth launch', live_since: '2026-10-14', lifetime_uses: 37 },
    { code: 'QUILTLOVE', title: 'Quilt lovers', live_since: '2026-11-02', lifetime_uses: 0 }];
  return { codes, total_net_sales: total, has_comparison: !!before, comparison_failed: false, stopped, stopped_count: stopped.length, min_stopped_orders: 2,
    unused_live: unused, unused_live_count: unused.length, one_use_left_out: 1081, live_check: { state: 'ready' } };
}

/* ------------------------------------------------------------------ batch 5: customers (modules/cro/customers.py) */
function customersDemo(db, brand, p, cur, base) {
  const nr = (set, newShare, newAov, retAov, rr) => {
    const orders = sum(set, 'orders');
    const n = Math.round(orders * newShare);
    const r = orders - n;
    return { orders, new: { orders: n, share_of_orders: rate(n, orders, 1), net_sales: round(n * newAov), aov: n ? newAov : null },
      returning: { orders: r, share_of_orders: rate(r, orders, 1), net_sales: round(r * retAov), aov: r ? retAov : null }, returning_customer_rate: rr };
  };
  const ridhi = brand === 'ridhi';
  const now = nr(cur, ridhi ? 0.77 : 0.8, ridhi ? 119.85 : 101.63, ridhi ? 92.57 : 78.76, ridhi ? 21.9 : 20.0);
  const prev = base.length ? nr(base, ridhi ? 0.83 : 0.83, ridhi ? 129.58 : 84.92, ridhi ? 92.74 : 93.33, ridhi ? 15.6 : 16.7) : null;
  return { new_vs_returning: { ...now, previous: prev, skipped: [] }, new_vs_returning_error: null };
}

/* ------------------------------------------------------------------ experiments (modules/cro/experiments.py) */
const EXP_METRICS = {
  conversion_rate: { label: 'Conversion rate', better: 'up' }, added_to_cart_rate: { label: 'Add-to-cart rate', better: 'up' },
  bounce_rate: { label: 'Bounce rate', better: 'down' }, aov: { label: 'Average order value', better: 'up' },
};
function cleanExperiment(body) {
  const name = String(body.name || '').trim(), hypothesis = String(body.hypothesis || '').trim();
  if (!name || name.length > 200) throw new DemoError(400, 'Give the experiment a name of 1 to 200 characters.', 'bad_request');
  if (!hypothesis) throw new DemoError(400, 'Describe what you expect to happen (1 to 2,000 characters).', 'bad_request');
  if (!EXP_METRICS[body.metric]) throw new DemoError(400, 'Pick a metric.', 'bad_request');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(body.start_date || ''))) throw new DemoError(400, 'Give a start date (YYYY-MM-DD).', 'bad_request');
  if (body.end_date && body.end_date < body.start_date) throw new DemoError(400, 'The end date is before the start date.', 'bad_request');
  return { name, hypothesis, metric: body.metric, start_date: body.start_date, end_date: body.end_date || null,
    page_path: body.metric === 'aov' ? null : String(body.page_path || '').trim() || null, owner: String(body.owner || '').trim() || null, rec_key: body.rec_key || null };
}
/** The D2C playbook (modules/cro/playbook.py): ideas from leading D2C home brands, as actions without a money estimate. */
function demoPlaybook(aov, cvr) {
  const a = aov ? `$${Math.round(aov)}` : 'the average order';
  const c = cvr ? `${cvr.toFixed(2)}%` : 'now';
  const gift = aov ? `$${Math.ceil((aov * 1.3) / 10) * 10}` : 'an amount above the usual basket';
  const item = (slug, title, seen, diagnosis, steps, where, metric, measure, baseline, goal, effort = 'Low') => ({
    key: `playbook:${slug}`, kind: 'playbook', action: 'test', effort, area: 'D2C playbook', segment: `Seen at ${seen}`, title,
    explanation: diagnosis, diagnosis, evidence: `Seen at ${seen} (product pages checked 30 Nov 2026)`,
    evidence_list: [`Seen at ${seen} (product pages checked 30 Nov 2026)`, `Where: ${where}`], priority: 'Medium', suggested_action: steps[0], steps,
    affected_metric: measure, measure: { metric: measure, baseline, goal, check_after_days: 21 }, experiment_metric: metric, page_path: '',
    impact: null, impact_formula: '', where, seen_at: seen });
  const conv = ['conversion_rate', 'Store conversion', c, 'higher than now'];
  return [
    item('review_count', 'Show the real review count next to the product title', 'Boll & Branch (10.5K reviews) and Blueland (59,041 reviews)',
      "The quilt page says '4.9/5 Ridhi customer rating' by the title with no count, while the product's own reviews say 4.8 from 16 reviews.",
      ["Show the product's own stars and count by the title, e.g. '4.8 ★ (16 reviews)'.", "If the store-wide figure stays, label it clearly ('2,215 reviews across Ridhi')."],
      'Theme: product page header (Judge.me star badge)', ...conv),
    item('delivery_date', 'Promise a delivery date next to Add to cart', 'Boll & Branch and The Oodie',
      'A review says the order took 6-7 weeks while the homepage says 3-10 days. Use the real delivery times from Flowmerce Shipping.',
      ['Take the usual US delivery time from Flowmerce Shipping.', "Show 'Order today, arrives by <date>' under Add to cart.", "Keep the homepage's '3-10 days' in line."],
      'Theme or app: product page, under Add to cart', ...conv, 'Medium'),
    item('gift_threshold', `Free gift for orders over ${gift}`, 'Boll & Branch (free throw with orders $599+)',
      `Your average order is ${a}. A small free gift for orders a little above it gives shoppers a reason to add one more piece.`,
      [`Set an automatic 'free gift over ${gift}' discount in Shopify.`, 'Say it in the announcement bar and in the cart.', 'Pick a gift that costs little to make.'],
      'Shopify discount + announcement bar + cart', 'aov', 'Average order value', a, `${gift} reached more often`),
    item('installments', "Show 'pay in 4 installments' on product pages", "The Oodie ('4 interest-free payments of $27.25')",
      `Quilts and bundles cost $98-$130 and more; four small payments make the price feel smaller. Your average order is ${a}.`,
      ['Turn on Shop Pay Installments in Shopify Payments.', 'Make sure the installments line shows under the price.'], 'Shopify setting: Shop Pay Installments', ...conv),
    item('review_summary', "Add a short 'what customers say' summary to reviews", "Blueland (AI summary, topics, '94% would recommend')",
      'Reviews already say lightweight, colours true to the photo, washes well; a summary answers the usual doubts in seconds.',
      ["Turn on the review app's AI summary and topics.", "Show 'x% would recommend' next to the stars."], 'Review app (Judge.me) settings', ...conv),
    item('first_order_offer', 'Give the newsletter signup a clear first-order offer', "Boll & Branch ('25% off your first order')",
      "The signup promises 'subscriber-only offers' with no number; a clear offer turns more visitors into first orders.",
      ['Offer a clear first-order discount in the signup and popup (for example 15%).', 'Send the code by email.'], 'Email app (signup form / popup)', ...conv),
    item('giftable', 'Mark giftable pieces and offer a gift note', "Blueland ('Giftable' badge on kits)",
      "Reviews mention buying quilts as gifts; a badge and a gift note help holiday buyers.",
      ["Add a 'Giftable' badge to napkin sets, pillow covers and bundles.", 'Offer a free gift note in the cart.'], 'Theme: product badges + cart note', ...conv),
  ];
}

/** Owners and due dates per recommendation (cro.recommendation_status.owner / due_date, db/central/122). Made on first use,
 * so browsers with an older demo snapshot get them too; the quilts page starts assigned and two days late. */
const TASK_ROLES = { developer: 'Developer', graphic_designer: 'Graphic designer', listing: 'Listing', pricing: 'Pricing', other: 'Other' };

/** A demo task as the API shows it: its brand, whether it is late and the role's name. */
function taskView(t, brand) {
  return { ...t, brand, role_label: TASK_ROLES[t.role] ?? 'Other', overdue: !!t.due_date && t.status !== 'done' && t.due_date < dayAgo(0) };
}

function ownersOf(db, store) {
  db.cro.recOwner ??= { RBP: { 'landing_fix:/collections/quilts': { owner: 'Design team', due_date: dayAgo(2) } }, CPC: {} };
  return (db.cro.recOwner[store] ??= {});
}

/** Ads x landing pages for the demo (same shape as service.ads_landing_report's pages): spend shares of the last 28 days. */
function demoAdsPages(db, brand) {
  const c = complete(db, brand).slice(-28);
  const sessions = sum(c, 'sessions');
  const cvr = rate(sum(c, 'done'), sessions);
  const aov = round(sum(c, 'subtotal') / Math.max(1, sum(c, 'orders')));
  const pages = [
    { path: '/collections/quilts', spend: 1840, lpv: 9200, share: 0.34, cvr: 0.9, bounce: 52, rpv: 0.95, ads: ['Quilt video | hook A', 'Quilt carousel', 'Quilt UGC'], purchases: 31, value: 3150 },
    { path: '/products/aquamarine-blue-quilt', spend: 960, lpv: 4100, share: 0.08, cvr: 3.4, bounce: 33, rpv: 3.6, ads: ['Aquamarine static', 'Aquamarine reel'], purchases: 41, value: 4300 },
    { path: '/', spend: 610, lpv: 3300, share: 0.22, cvr: 1.6, bounce: 47, rpv: 1.7, ads: ['Brand video'], purchases: 12, value: 1180 },
    { path: '/pages/our-story', spend: 30, lpv: 140, share: 0.002, cvr: 1.1, bounce: 61, rpv: 1.1, ads: ['Sale test'], purchases: 0, value: 0 },
  ];
  const best = pages.filter((p) => p.cvr === Math.max(...pages.map((x) => x.cvr)))[0];
  return pages.map((p) => {
    const visits = Math.round(sessions * p.share);
    const fix = p.spend >= 50 && p.cvr < cvr * 0.7, scale = p.spend >= 50 && p.cvr >= cvr * 1.3;
    const gap = fix ? cvr - p.cvr : scale ? p.cvr - cvr : 0;
    const cost = round(p.spend / p.lpv);
    return { path: p.path, spend: p.spend, ad_visits: p.lpv, meta_purchases: p.purchases, meta_value: p.value, meta_roas: round(p.value / p.spend),
      ads: p.ads.map((name, i) => ({ name, spend: round(p.spend / (i + 2)) })), ad_count: p.ads.length, visits, bounce_rate: p.bounce, added_to_cart_rate: null,
      conversion_rate: p.cvr, revenue_per_visit: p.rpv, cost_per_ad_visit: cost, left_per_ad_visit: round(p.rpv - cost),
      verdict: visits < 200 ? 'no_page_data' : fix ? 'fix_page' : scale ? 'scale' : 'ok',
      impact: (fix || scale) && visits >= 200 ? round(p.lpv * gap / 100 * aov) : null,
      impact_formula: fix ? `${p.lpv.toLocaleString('en-US')} ad visits × ${gap.toFixed(2)} pts conversion gap × $${Math.round(aov)} average order` : '',
      better_page: fix && best.path !== p.path ? best.path : null, better_page_cvr: fix && best.path !== p.path ? best.cvr : null };
  });
}

/** Before = the same number of days just before the start; during = start to end (or yesterday). Same rules as the API. */
function withResult(db, brand, e) {
  const meta = EXP_METRICS[e.metric];
  const out = { ...e, metric_label: meta.label, better: meta.better };
  const yesterday = dayAgo(1);
  if (e.start_date > yesterday) return { ...out, result: { state: 'planned', verdict: 'planned', summary: `Starts ${e.start_date}` } };
  const last = e.end_date && e.end_date < yesterday ? e.end_date : yesterday;
  const n = span(e.start_date, last);
  const days = byDate(db, brand);
  const pick = (from, count) => Array.from({ length: count }, (_, i) => days.get(shift(from, i))).filter(Boolean);
  const during = pick(e.start_date, n), before = pick(shift(e.start_date, -n), n);
  const state = e.end_date && e.end_date <= yesterday ? 'finished' : 'running';
  const lab = (a, b) => `${a.slice(5)} - ${b.slice(5)}`;
  const base = { state, days_measured: n, before_label: lab(shift(e.start_date, -n), shift(e.start_date, -1)), during_label: lab(e.start_date, last) };
  if (e.metric === 'aov') {
    const av = (set) => { const o = sum(set, 'orders'); return o ? round((sum(set, 'subtotal') + sum(set, 'discounts')) / o) : null; };
    const b = av(before), d = av(during);
    const ch = b && d ? round(((d - b) / b) * 100, 1) : null;
    return { ...out, result: { ...base, before: b, during: d, before_n: sum(before, 'orders'), during_n: sum(during, 'orders'), n_unit: 'orders', confidence: null, change: ch, change_unit: '%',
      verdict: ch === null ? 'no_data' : state === 'running' ? 'early' : ch > 0 ? 'better' : ch < 0 ? 'worse' : 'flat' } };
  }
  const rateOf = (set) => { const s = sum(set, 'sessions'); return s ? sum(set, e.metric === 'added_to_cart_rate' ? 'cart' : 'done') / s : null; };
  let pb = rateOf(before), pd = rateOf(during);
  if (e.metric === 'bounce_rate' && pb !== null) { pb = 0.55; pd = 0.53; }
  const nb = sum(before, 'sessions'), nd = sum(during, 'sessions');
  const pooled = (pb * nb + pd * nd) / (nb + nd);
  const se = Math.sqrt(pooled * (1 - pooled) * (1 / nb + 1 / nd));
  const z = se ? Math.abs(pd - pb) / se : 0;
  const conf = se ? round((1 - 2 * (1 - normal(z))) * 100, 1) : null;
  const good = meta.better === 'up' ? pd > pb : pd < pb;
  const verdict = Math.min(nb, nd) < 200 ? 'too_few' : conf !== null && conf >= 95 ? (good ? 'win' : 'loss') + (state === 'running' ? '_so_far' : '') : state === 'running' ? 'running' : 'no_clear_result';
  return { ...out, result: { ...base, before: round(pb * 100), during: round(pd * 100), before_n: nb, during_n: nd, n_unit: 'visits', change: round((pd - pb) * 100), change_unit: 'pts', confidence: conf, verdict } };
}
/** Standard normal cumulative distribution (Abramowitz-Stegun 7.1.26 via erf). */
function normal(z) {
  const t = 1 / (1 + 0.3275911 * (z / Math.SQRT2));
  const erf = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-(z * z) / 2);
  return 0.5 * (1 + erf);
}

/* ------------------------------------------------------------------ routes */
/** Page attention and the visitor journey (owner, 11 Dec 2026; cro/attention.py and cro/journey.py), shaped like the real
 * answers: Clarity's stored figures per page and device, and the stored daily journey read. Demo figures only. */
/** The picked days and the days compared with (null for none) on Page attention, Visitor journey and Page clicks: the last
 * `days` when none are picked, ending at least `lag` days before the demo's last complete day `last`. */
function demoDates(query, last, days, lag = 0) {
  const newest = shiftDate(last, -lag);
  if (query.from && query.from > newest) throw new DemoError(400, `Pick days up to ${newest}.`, 'bad_request');
  const to = query.to && query.to < newest ? query.to : newest;
  const from = query.from || shiftDate(to, 1 - days);
  const base = compareRange(query.compare || 'previous', from, to, query.cfrom);
  return { from, to, n: rangeDays(from, to), base };
}
const DEMO_CLARITY = { heatmaps: 'https://clarity.microsoft.com/projects/view/demo00000/heatmaps', recordings: 'https://clarity.microsoft.com/projects/view/demo00000/impressions' };
function demoAttention(brand, to, picked = null) {
  const fig = (visits, quick, rage, dead, errors, scroll, time) => {
    const p = (r) => ({ went: Math.round(visits * r), of: visits, rate: visits ? Math.round(r * 10000) / 10000 : null });
    return { visits, problems: { quick_backs: p(quick), rage_clicks: p(rage), dead_clicks: p(dead), script_errors: p(errors) }, scroll, time_s: time, active_s: time === null ? null : Math.round(time * 0.4 * 10) / 10 };
  };
  const devices = (visits, quick, rage, dead) => ({
    all: fig(visits, quick, rage, dead, 0.82, 54.3, 61.2), mobile: fig(Math.round(visits * 0.7), quick + 0.03, rage, dead, 0.85, 49.8, 55.4),
    desktop: fig(Math.round(visits * 0.25), Math.max(0, quick - 0.06), rage, dead + 0.01, 0.74, 66.1, 80.5), tablet: fig(Math.round(visits * 0.05), quick, 0, 0, 0.8, 51.0, null) });
  // Got worse / Got better (cro/attention.py judge): the week before's figures and a made-up verdict per device.
  const same = { rage_clicks: 'same', dead_clicks: 'same', quick_backs: 'same' };
  const verdicts = (all) => ({ all, mobile: all, desktop: { verdict: 'same', problems: same }, tablet: { verdict: 'too_few', problems: { rage_clicks: 'too_few', dead_clicks: 'too_few', quick_backs: 'too_few' } } });
  const worse = { verdict: 'worse', problems: { ...same, quick_backs: 'worse' } };
  const better = { verdict: 'better', problems: { ...same, quick_backs: 'better' } };
  // Beside the pages like it (cro/attention.py set_beside): made-up rates of the other product lists and product pages.
  const beside = (kind, clear) => Object.fromEntries(['all', 'mobile', 'desktop', 'tablet'].map((k) => [k, { rage_clicks: null, dead_clicks: null,
    quick_backs: k === 'tablet' || kind === 'home' ? null : { went: kind === 'list' ? 178 : 40, of: 890, rate: kind === 'list' ? 0.2 : 0.0449, clear: clear && k !== 'desktop' } }]));
  const page = (path, kind, visits, quick, rage, dead, was, change, clear = false) => ({ path, kind, devices: devices(visits, quick, rage, dead), before: devices(...was), change, fewer_now: false, beside: beside(kind, clear) });
  const day = (n) => shiftDate(to, n);
  const span = ({ from, to: end }) => ({ from, to: end, days: rangeDays(from, end), missing: [] });
  const cur = picked ?? { from: day(-6), to, n: 7, base: { from: day(-13), to: day(-7) } };
  const on = Boolean(cur.base);
  const calm = verdicts({ verdict: 'same', problems: same });
  const listed = [page('/', 'home', 512, 0.12, 0, 0.002, [498, 0.21, 0, 0.002], verdicts(better)), page('/collections/quilts', 'list', 388, 0.33, 0, 0.003, [402, 0.32, 0, 0.003], calm, true),
    page('/collections/sale', 'list', 164, 0.42, 0, 0.006, [150, 0.24, 0, 0.006], verdicts(worse), true), page('/products/demo-indigo-quilt', 'product', 97, 0.05, 0, 0, [91, 0.06, 0, 0], calm)];
  const sums = (side) => Object.fromEntries(['all', 'mobile', 'desktop', 'tablet'].map((k) => [k, Object.fromEntries(['quick_backs', 'rage_clicks', 'dead_clicks', 'script_errors'].map((x) =>
    [x, { went: listed.reduce((n, p) => n + p[side][k].problems[x].went, 0), of: listed.reduce((n, p) => n + p[side][k].problems[x].of, 0) }]))]));
  return { brand, days: cur.n, min_visits: 30, from: cur.from, to: cur.to, more: 0, too_few: 212, home: brand === 'cpc' ? 'cpc.example' : 'ridhi.example', clarity: DEMO_CLARITY, notes: {},
    pages: listed.map((p) => (on ? p : { path: p.path, kind: p.kind, devices: p.devices, beside: p.beside })), totals: sums('devices'), totals_before: on ? sums('before') : null,
    counts: !on ? null : { all: { worse: 1, better: 1 }, mobile: { worse: 1, better: 1 }, desktop: { worse: 0, better: 0 }, tablet: { worse: 0, better: 0 } },
    compare: { on, min_days: Math.ceil((cur.n * 5) / 7), this: span(cur), before: on ? span(cur.base) : null, starts: null },
    changed: { '/collections/sale': [{ date: day(-4), change: 'New top banner, the sale price moved below it' }] } };
}
// CRO Homepage ideas (cro/homepage_ideas.py): made-up brands on example addresses, never real ones.
const DEMO_WATCH = {};
// "Did it work?" (cro/homepage_ideas.py mark): the demo's marks per brand, kept while the page is open. One change made
// 5 days before the demo's last day and one idea set aside.
const DEMO_MARKS = {};
function demoMarks(brand, to) {
  DEMO_MARKS[brand] ??= {
    craft_top: { state: 'done', at: `${shiftDate(to, -5)}T10:00:00Z`, by: 'demo@flowmerce.app', label: 'Handmade story at the top', live: shiftDate(to, -5), note: 'Top bar: Hand block printed in Jaipur' },
    shop_look: { state: 'not_for_us', at: `${shiftDate(to, -2)}T10:00:00Z`, by: 'demo@flowmerce.app', label: 'Shop the look' },
  };
  return DEMO_MARKS[brand];
}
// The same 14-day check and weekly before / after as homepage_ideas.changes_made, for the demo's marks.
function demoChanges(marks, to) {
  const today = shiftDate(to, 1);
  return Object.entries(marks).filter(([, m]) => m.state === 'done').map(([key, m]) => {
    const days = Math.round((Date.parse(today) - Date.parse(m.live)) / 86400000);
    const ends = shiftDate(m.live, 13);
    return { key, ...m, check: { day: Math.max(0, Math.min(days, 14)), days: 14, ends, ready: today > ends },
      weekly: { before: { from: shiftDate(m.live, -28), to: shiftDate(m.live, -1), devices: { mobile: { rate: 0.0557, visits: 3251 }, desktop: { rate: 0.0792, visits: 1554 } } },
        after: null, after_from: shiftDate(m.live, 29) } };
  });
}
// Claude's "Ideas for this week" (cro/homepage_claude.py) for the demo homepages: two made-up ideas whose quotes are
// the demo brands' own words. "Make new ideas" only moves the made time (no Claude in the demo).
const DEMO_IDEAS_MADE = {};
const DEMO_HOME_CHECKED = {};
function demoIdeas(brand, week) {
  const items = [
    { key: 'gift_guide', signal: 'gift_guide', title: 'A gift guide by price near the top', where: 'Section 2, under the main photo',
      change: 'Add a "Gifts" row with three tiles: under $50, under $100 and table sets. Link each to a collection.',
      why: 'Phone visitors who start on the homepage order twice as often as the store as a whole, so a clear gift path there is worth the most.',
      figures: [{ name: 'phone.home_order_rate_pct', value: 5.6 }, { name: 'phone.store_order_rate_pct', value: 3 }],
      evidence: [{ site: 'rival-one.example', words: 'Gifting made easy' }, { site: 'big-brand.example', words: 'Gift guide' }],
      measure: { kind: 'home_order_rate', page: '' }, confidence: 'medium', confidence_why: 'Two of three brands show it in December.' },
    { key: `idea-${week}-2`, signal: 'other', title: 'Tablecloths first in the category row', where: 'Section 3, Shop by Categories',
      change: 'Put Tablecloths first and Quilts second, with a photo of a laid table.',
      why: 'Tablecloths are the page opened most after the homepage on phones.',
      figures: [{ name: 'phone.next_share_pct:/collections/rectangle-tablecloths', value: 21.7 }],
      evidence: [{ site: 'rival-two.example', words: 'Shop by Category' }],
      measure: { kind: 'next_page_share', page: '/collections/rectangle-tablecloths' }, confidence: 'low', confidence_why: 'Only one brand shows a category row this high.' },
  ];
  return { switched_on: true, running: false, week, made_at: DEMO_IDEAS_MADE[brand] ?? `${week}T19:00:00Z`, by: 'weekly',
    brands: ['rival-one.example', 'rival-two.example', 'big-brand.example'], items, dropped: 1, cost_usd: 0.12, error: null };
}
function demoHomepage(brand, to) {
  const watch = DEMO_WATCH[brand] ?? { sites: ['rival-one.example', 'rival-two.example', 'big-brand.example'], saved: false, updated_at: null, updated_by: null, max: 12 };
  const week = shiftDate(to, -((new Date(`${to}T00:00:00Z`).getUTCDay() + 6) % 7));
  const sec = (id, kind, headings = [], buttons = [], prices = [], images = 2, mark = null, role = 'section', text = '') => ({ id, kind, role, headings, buttons, prices, images, text, mark });
  const ours = brand === 'cpc' ? 'cpc.example' : 'ridhi.example';
  const read = `${[shiftDate(week, 1), to].sort()[0]}T17:00:00.000Z`; // Tuesday's read; on a Tuesday the day before, so it is never later than now and stays the same between requests
  const site = (name, isOurs, sections, removed = []) => ({ site: name, is_ours: isOurs, status: 'read', message: '', url: `https://${name}/`, week_start: week, read_at: (isOurs && DEMO_HOME_CHECKED[brand]) || read, sections, removed, compared_with: shiftDate(week, -7) });
  const sites = [
    site(ours, true, [sec('bar', 'announcement-bar', [], [], ['$100'], 0, null, 'top_bar', 'Winter sale · Free US shipping over $100'), sec('t__hero', 'hero', [], [], [], 4),
      sec('t__trust', 'trust', [], [], [], 0, null, 'section', '100% cotton · 4.9/5 from 2,265 reviews · 90-day returns'), sec('t__categories', 'categories', ['Shop by Categories'], ['Quilts', 'Tablecloths', 'Napkins']),
      sec('t__best', 'best_sellers', ['Best Sellers'], ['View All'], ['$36.99', '$97.99'], 12), sec('t__picks', 'best_picks', ['Best Picks For You'], ['View All'], ['$97.99'], 8),
      sec('t__reviews', 'reviews', ['Customer Reviews'], [], [], 5), sec('t__story', 'about', ["A Mother's Idea. A Family's Craft."], ['Read our story'], [], 1)]),
    site('rival-one.example', false, [sec('bar', 'announcement-bar', [], [], ['$250'], 0, null, 'top_bar', 'Free ground shipping over $250'), sec('t__hero', 'hero', [], [], [], 2, 'changed'),
      sec('t__row', 'product_carousel', ['New Favorites'], ['Quick shop'], ['$48.00', '$215.00'], 20), sec('t__gift', 'window_features', ['Gifting made easy'], ['Shop now'], ['$50'], 2, 'new'),
      sec('t__look', 'mixed', ['Shop This Look'], [], [], 9), sec('t__journal', 'featured_blog', ['From the Journal'], ['View all entries'], [], 3)], [{ kind: 'shoppable_banners', headings: ['Summer brights'] }]),
    site('rival-two.example', false, [sec('t__slide', 'slideshow', ['A fresh take on white'], ['Explore now'], [], 2), sec('t__fav', 'featured_products', ['Favorites for a reason'], ['Explore all'], ['$85.00', '$295.00'], 12),
      sec('t__cats', 'collection_list', ['Shop by Category'], ['Duvets', 'Quilts', 'Pillows'], [], 10), sec('t__pillows', 'featured_collection', ['Block Printed Pillows'], ['Add to cart'], ['$135.00'], 3)]),
    site('big-brand.example', false, [sec('bar', 'nanobar', [], ['Gift guide'], ['$100'], 0, null, 'top_bar', '25% off sitewide · Order by 12/18 for delivery by 12/24'),
      sec('t__hero', 'static_primary_hero', ['Ends soon: 25% off'], ['Shop now'], [], 2), sec('t__bundles', 'promo_banner', ['50% total savings on select bundles'], ['Shop now'], [], 0, 'new'),
      sec('t__cat', 'visual_category', ['Shop by Category'], ['All Sheets', 'Bundle Savings'], [], 7), sec('t__reviews', 'review-cards', ["175k+ 5-star reviews don't lie"], ['Read our reviews'], [], 0)]),
  ].filter((s) => s.is_ours || watch.sites.includes(s.site));
  const next = (rows) => ({ views: 6000, pages: rows.map(([path, share]) => ({ path, views: Math.round(6000 * share), share })) });
  const figures = { period: { from: shiftDate(to, -27), to }, ga4_state: 'ok',
    ga4: { next: { mobile: next([['/collections/rectangle-tablecloths', 0.2169], ['/collections/quilts', 0.1578], ['/collections/napkins', 0.0278], ['/search', 0.024]]),
                   desktop: next([['/collections/rectangle-tablecloths', 0.21], ['/collections/quilts', 0.19], ['/search', 0.061]]) },
           visits: { mobile: { home_visits: 3251, home_orders: 181, home_rate: 0.0557, store_visits: 51027, store_orders: 1505, store_rate: 0.0295 },
                     desktop: { home_visits: 1554, home_orders: 123, home_rate: 0.0792, store_visits: 7399, store_orders: 361, store_rate: 0.0488 } } },
    clarity: { from: shiftDate(to, -4), to, days: 5, devices: { all: demoAttention(brand, to).pages[2].devices.all, mobile: { ...demoAttention(brand, to).pages[2].devices.mobile, scroll: 17.8 },
      desktop: demoAttention(brand, to).pages[2].devices.desktop, tablet: demoAttention(brand, to).pages[2].devices.tablet } } };
  return { brand, switched_on: true, watch, sites, figures, figures_week: week, gaps: demoGaps(watch.sites, week), attention: demoVisitorsGo(),
    marks: demoMarks(brand, to), changes: demoChanges(demoMarks(brand, to), to), ideas: demoIdeas(brand, week),
    notes: { clarity: "Clarity's homepage figures cover 5 days so far; scroll figures are steady after about 28 days." } };
}
// "They do it, we don't" (cro/homepage_signals.py) for the demo homepages above, in the server's order: what they show
// and we don't first. Only the watched brands count.
// "Where our homepage visitors go" (cro/homepage_attention.py) for the demo homepage: made-up shares.
function demoVisitorsGo() {
  const part = (at, name, topBar = false) => ({ at, name, top_bar: topBar });
  const hero = part(2, 'Main photo'), shop = part(4, 'Shop by category'), sellers = part(5, 'Best sellers');
  const device = (views, pages, quiet) => ({ views, covered: Math.round(pages.reduce((t, p) => t + p.share, 0) * 1e4) / 1e4, pages, quiet });
  return { state: 'ok', parts: 12, clarity: null, home: 'demo-store.example', devices: {
    mobile: device(4200, [
      { path: '/collections/tablecloths', share: 0.24, parts: [hero, shop] },
      { path: '/collections/quilts', share: 0.17, parts: [shop] },
      { path: '/search', share: 0.05, parts: [] },
      { path: '/products/blue-stripe-tablecloth', share: 0.03, parts: [sellers] },
    ], [part(7, 'Shop by colour'), part(9, 'Customer stories'), part(11, 'From our journal')]),
    desktop: device(1500, [
      { path: '/collections/quilts', share: 0.21, parts: [shop] },
      { path: '/collections/tablecloths', share: 0.19, parts: [hero, shop] },
      { path: '/search', share: 0.08, parts: [] },
    ], [part(5, 'Best sellers'), part(7, 'Shop by colour')]),
  } };
}
const DEMO_TODO = {
  order_by: 'Not for us yet: we set no order-by date, so we promise no Christmas delivery.',
  gift_card: "Show the gift card on the homepage and in the top bar.",
  gift_guide: "Add a “Gifts” section with picks by price, for example under $50 and under $100.",
  shop_look: "Link each styled photo to the products in it.",
  hero_heading: "Put one short line on the main photo that says what we sell.",
  craft_top: "Say \"hand block printed\" or \"handmade\" in the top bar or near the top.",
  rating: "Show our review score and number of reviews near the top of the page.",
  loyalty: "Think about a rewards programme. This is a bigger job: it needs a Shopify app.",
  free_gift: "Try a free gift (for example a napkin set) over an order amount.",
  press: "If we have been in a magazine, show its name or logo on the homepage.",
};
function demoGaps(watched, week) {
  const at = (words, n, topBar = false) => ({ words, at: n, top_bar: topBar });
  const rows = [
    ['hero_heading', "Words on the first screen", "Visitors know at once what the brand sells, before they scroll.", null,
      [['rival-two.example', at('A fresh take on white', 1)], ['big-brand.example', at('Ends soon: 25% off', 2)]]],
    ['gift_guide', "Gift guide", "Helps buyers find a gift quickly, by person, price or occasion.", null,
      [['rival-one.example', at('Gifting made easy Shop now', 4)], ['big-brand.example', at('Gift guide', 1, true)]]],
    ['order_by', "Christmas order-by date", "Shoppers buy sooner when they see the last day to order for delivery in time.", null,
      [['big-brand.example', at('25% off sitewide · Order by 12/18 for delivery by 12/24', 1, true)]]],
    ['shop_look', "Shop the look", "Shoppers see a styled table or room and can buy every piece in it.", null, [['rival-one.example', at('Shop This Look', 5)]]],
    ['rating', "Store rating", "A star rating and review count makes new visitors trust the store.",
      at('100% cotton · 4.9/5 from 2,265 reviews · 90-day returns', 3), [['big-brand.example', at("175k+ 5-star reviews don't lie", 6)]]],
    ['craft_top', "Handmade story at the top", "How the products are made is what sets us apart; saying it early builds interest.", null, []],
    ['gift_card', "Gift card", "Late shoppers, and buyers who can't choose, can still give a gift.", null, []],
    ['loyalty', "Rewards programme", "Points or perks bring buyers back for a second order.", null, []],
    ['free_gift', "Free gift with an order", "A small free gift can make orders bigger without a bigger discount.", null, []],
    ['press', "Press mentions", "Magazine and newspaper names make the brand look trusted.", null, []],
  ].map(([key, label, hint, ours, brands]) => {
    const todo = DEMO_TODO[key];
    const seen = brands.filter(([site]) => watched.includes(site)).map(([site, f]) => ({ site, ...f }));
    return { key, label, hint, todo, ours, brands: seen, gap: !ours && seen.length > 0 };
  });
  const read = watched.filter((s) => /^(rival-one|rival-two|big-brand)\.example$/.test(s)).length;
  return { rows, read, ours_read: true, gaps: rows.filter((r) => r.gap).length, weeks: read ? [week] : [] };
}
// CRO Offers calendar (cro/homepage_offers.py): 12 weeks of made-up offers for the demo brands.
function demoOffers(brand, to) {
  const page = demoHomepage(brand, to);
  const week = page.figures_week;
  const weeks = Array.from({ length: 12 }, (_, i) => shiftDate(week, -7 * (11 - i)));
  const offer = (o) => ({ v: 1, pct: null, pct_up_to: false, where: null, product_pct: null, dollars_off: null, free_ship: false, free_ship_over: null, codes: [], deadline: null, events: [], sale: false, ...o });
  const plan = {
    ours: (i) => offer({ pct: i >= 6 ? 70 : 50, pct_up_to: true, where: 'top_bar', product_pct: 47, free_ship: true, free_ship_over: 0, sale: true, codes: i >= 9 ? ['XMAS15'] : [], events: i >= 9 ? ['Christmas'] : i >= 6 && i <= 8 ? ['Black Friday'] : [] }),
    'rival-one.example': (i) => offer({ free_ship: true, free_ship_over: 250, events: i >= 8 ? ['Holiday', 'Gift guide'] : [] }),
    'rival-two.example': (i) => offer({ pct: i >= 7 ? 25 : null, where: i >= 7 ? 'slideshow' : null, free_ship: true, free_ship_over: 150, events: i >= 8 ? ['Gift guide'] : [] }),
    'big-brand.example': (i) => offer({ pct: i >= 6 && i <= 8 ? 25 : i >= 9 ? 40 : null, pct_up_to: i >= 9, where: 'top_bar', free_ship: true, free_ship_over: 100, sale: i >= 6, deadline: i >= 10 ? 'Ends soon' : null, events: i >= 6 && i <= 8 ? ['Black Friday'] : i >= 9 ? ['Gift guide'] : [] }),
  };
  const sites = page.sites.map((s) => {
    const make = s.is_ours ? plan.ours : plan[s.site];
    const cells = Object.fromEntries(weeks.map((w, i) => [w, i === 4 && !s.is_ours ? { status: 'failed', offers: null } : { status: 'read', offers: make ? make(i) : offer({}) }]));
    return { site: s.site, is_ours: s.is_ours, cells };
  });
  const theirs = sites.filter((s) => !s.is_ours).map((s) => s.cells[week].offers);
  const pcts = theirs.map((o) => o.pct).filter(Boolean);
  const ships = theirs.map((o) => o.free_ship_over).filter((v) => v !== null);
  const ours = sites[0].cells[week].offers;
  return { brand, weeks, sites, notes: {},
    compare: { week, ours_pct: ours.pct, ours_free_ship: ours.free_ship, ours_free_ship_over: ours.free_ship_over, theirs_read: theirs.length,
      theirs_pct: pcts.length ? [Math.min(...pcts), Math.max(...pcts)] : null, theirs_with_pct: pcts.length,
      theirs_with_free_ship: theirs.filter((o) => o.free_ship || o.free_ship_over !== null).length,
      theirs_free_ship_over: ships.length ? [Math.min(...ships), Math.max(...ships)] : null } };
}
function demoJourney(brand, { from, to }, compared = false) {
  const k = rangeDays(from, to) / 28 * (compared ? 0.94 : 1), better = compared ? 1.06 : 1;
  const row = (name, people, product, visits, cart, checkout, ordered, toCheckout, inCheckout) => { const n = (v, up = 1) => Math.round(v * k * up); return { name, people: n(people), product_rate: people ? Math.round((product * better / people) * 10000) / 10000 : null,
    visits: n(visits), cart: n(cart, better), checkout: n(checkout, better), ordered: n(ordered, better), cart_rate: cart * better / visits, checkout_rate: checkout * better / visits, order_rate: ordered * better / visits,
    to_cart_min: Math.round(toCheckout * 6.5) / 10, to_checkout_min: toCheckout, to_purchase_min: Math.round((toCheckout + inCheckout) * 10) / 10, checkout_min: inCheckout }; };
  return { period: { from, to }, read_at: null, ga4: true,
    all: row('', 48353, 25124, 67150, 5191, 2981, 1994, 5.4, 2.8),
    devices: [row('mobile', 36450, 19344, 54329, 3890, 2233, 1451, 5.4, 2.5), row('desktop', 7665, 3447, 7419, 863, 511, 376, 7.4, 3.9), row('tablet', 4036, 2162, 5402, 435, 239, 168, 4.4, 2.1)],
    landing_pages: [row('/collections/quilts', 8880, 2942, 12204, 494, 271, 124, 6.1, 4.8), row('/', 4475, 1860, 5785, 797, 461, 348, 5.0, 2.8),
      row('/products/demo-indigo-quilt', 769, 762, 1011, 140, 82, 61, 3.2, 1.9), row('/blogs/news/care-guide', 1126, 26, 1490, 9, 4, 2, 6.8, null)] };
}
/** GA4's product step comes apart, as from the server (cro/journey.py product_step). */
const withoutProduct = (j) => { const cut = (r) => ({ ...r, people: null, product_rate: null }); return { ...j, ga4: false, all: cut(j.all), devices: j.devices.map(cut), landing_pages: j.landing_pages.map(cut) }; };
const productStep = (j) => { const line = (r) => ({ people: r.people, product_rate: r.product_rate }), by = (rows) => Object.fromEntries(rows.map((r) => [r.name, line(r)]));
  return { state: 'ok', all: line(j.all), devices: by(j.devices), landing_pages: by(j.landing_pages) }; };
const demoLast = (db, query) => complete(db, storeOf(query).brand).at(-1).date;

/** CRO > Page clicks (owner, 14 Dec 2026): made-up pages in the /api/cro/page-clicks shape (modules/cro/page_clicks.py for_tab),
 * for the picked days. */
function demoPageClicks(brand, { from, to: last, n }) {
  const k = (brand === 'cpc' ? 0.4 : 1) * n / 28;
  const dev = (pcViews, pcHits, phViews, phHits, share) => {
    const side = (n, h) => {
      const r = n ? h / n : 0, half = share ? 1.96 * Math.sqrt(r * (1 - r) / Math.max(n, 1)) : 1.96 * Math.sqrt(Math.max(h, 1)) / Math.max(n, 1);
      return { views: n, rate: n ? round(r * 100, 1) : null, lo: round(Math.max(0, r - half) * 100, 1), hi: round((r + half) * 100, 1) };
    };
    const desktop = side(Math.round(pcViews * k), Math.round(pcHits * k)), mobile = side(Math.round(phViews * k), Math.round(phHits * k));
    const phone = desktop.views < 300 || mobile.views < 300 ? 'too_few' : mobile.hi < desktop.lo ? 'lower' : mobile.lo > desktop.hi ? 'higher' : 'same';
    return { desktop, mobile, phone };
  };
  // [id, title, kind, views, add-to-carts, price]
  const fix = [[901, 'Demo Rust Square Tablecloth', 'Tablecloths', 2138, 109, 62], [902, 'Demo Mixed Embroidered Napkins', 'Napkins', 915, 28, 38],
    [903, 'Demo Prune Round Tablecloth', 'Tablecloths', 277, 9, 70], [904, 'Demo Indigo Floral Quilt', 'Quilts', 958, 25, 140]];
  const best = [[911, 'Demo Ruby Stripe Tablecloth', 'Tablecloths', 1710, 205, 62], [912, 'Demo Sage Scallop Tablecloth', 'Tablecloths', 1420, 160, 64],
    [913, 'Demo Ruby Stripe Napkins', 'Napkins', 402, 61, 36]];
  const kinds = { Tablecloths: 7.8, Quilts: 4.5, Napkins: 8.1 };
  const page = ([id, title, kind, v, c, price], below) => {
    const views = Math.round(v * k), carts = Math.round(c * k), r = carts / views, half = 1.96 * Math.sqrt(r * (1 - r) / views), yard = kinds[kind] / 100;
    const missed = below ? Math.round(views * (yard - r)) : 0;
    return { product_id: id, title, handle: title.toLowerCase().replace(/[^a-z0-9]+/g, '-'), category: kind, compared_with: kind, views, carts, rate: round(r * 100, 1), lo: round((r - half) * 100, 1), hi: round((r + half) * 100, 1),
      yardstick: kinds[kind], verdict: below ? 'below' : 'above', missed_carts: missed, lost_cents: below ? Math.round(missed * 0.385 * price * 100) : null,
      gain_carts: below ? 0 : Math.round(views * (r - yard)), devices: dev(views * 0.2, carts * 0.24, views * 0.75, carts * 0.72, true) };
  };
  const products = { views: Math.round(105948 * k), carts: Math.round(7143 * k), rate: 6.7, orders_per_cart: 38.5, judged: Math.round(202 * k), judged_views_share: 85.7,
    too_few: Math.round(520 * k), unknown_views: 0, below_count: Math.round(23 * k), above_count: Math.round(25 * k),
    kinds: [{ category: 'Tablecloths', products: 220, judged: 110, own_yardstick: true, views: Math.round(52517 * k), carts: Math.round(4096 * k), rate: 7.8, devices: dev(9900, 851, 40800, 3142, true) },
      { category: 'Quilts', products: 90, judged: 45, own_yardstick: true, views: Math.round(24089 * k), carts: Math.round(1084 * k), rate: 4.5, devices: dev(4600, 290, 18700, 804, true) },
      { category: 'Napkins', products: 40, judged: 12, own_yardstick: true, views: Math.round(7896 * k), carts: Math.round(640 * k), rate: 8.1, devices: dev(1500, 168, 6100, 470, true) },
      { category: 'Pillow covers', products: 30, judged: 8, own_yardstick: true, views: Math.round(5078 * k), carts: Math.round(208 * k), rate: 4.1, devices: dev(1000, 30, 3900, 172, true) }],
    fix: fix.map((x) => page(x, true)), best: best.map((x) => page(x, false)) };
  products.lost_cents = Math.round(products.fix.reduce((a, x) => a + x.lost_cents, 0) * 2.6);
  const col = (pg, v, o, below, yard = 0.437) => {
    const views = Math.round(v * k), opens = Math.round(o * k), half = 1.96 * Math.sqrt(Math.max(opens, 1));
    return { page: pg, kind: pg === '/' ? 'home' : pg === '/search' ? 'search' : 'collection', views, opens, per_100: round(opens / views * 100, 1),
      lo: round((opens - half) / views * 100, 1), hi: round((opens + half) / views * 100, 1), verdict: below === null ? 'usual' : below ? 'below' : 'above', missed_opens: below ? Math.round(views * yard - opens) : 0 };
  };
  const colFix = [col('/collections/all', 2008, 341, true), col('/collections/all-pillow-covers', 2261, 631, true), col('/collections/fall-tablecloth', 4338, 1583, true)];
  const colBest = [col('/collections/kitchen-towels', 179, 140, false), col('/collections/scallop-curtains', 323, 210, false), col('/collections/piping-scallop-stripe-tablecloth', 9054, 4980, false)];
  const listings = { collection_views: Math.round(90287 * k), collection_opens: Math.round(39442 * k), collection_per_100: 43.7, collections_judged: Math.round(39 * k), collections_too_few: Math.round(54 * k),
    collection_devices: dev(14433, 5398, 66403, 30944, false), below_count: Math.round(18 * k), fix: colFix, best: colBest,
    home: col('/', 8125, 4420, null), search: col('/search', 8315, 3742, null), collections: [...colBest.slice(2), ...colFix], own_pages: [] };
  // "Did our changes work?" (phase 2): one change that worked and one too new to tell, in the page_changes.follow shape
  const figures = (kind, b, a, shop, days) => {
    const side = ([views, hits]) => {
      const r = hits / views, half = kind === 'product' ? 1.96 * Math.sqrt(r * (1 - r) / views) : 1.96 * Math.sqrt(hits) / views;
      return { views, hits, rate: round(r * 100, 1), lo: round((r - half) * 100, 1), hi: round((r + half) * 100, 1) };
    };
    const before = side(b), after = side(a);
    const verdict = days < 7 || after.views < 100 ? 'too_early' : after.lo > before.hi * (1 + shop / 100) ? 'better' : after.hi < before.lo * (1 + shop / 100) ? 'worse' : 'not_sure';
    return { verdict, before, after, shop_change: shop, expected: round(before.rate * (1 + shop / 100), 1), days_after: days, before_from: shiftDate(last, -days - 28), after_to: last };
  };
  const changes = [
    { id: 'demo-c1', page: '/collections/all', kind: 'collection', title: null, change: 'Sorted by best selling; sold-out products moved down', date: shiftDate(last, -21),
      figures: figures('collection', [Math.round(1745 * k), Math.round(299 * k)], [Math.round(1530 * k), Math.round(452 * k)], 1.3, 21) },
    { id: 'demo-c2', page: '/products/demo-rust-square-tablecloth', kind: 'product', title: 'Demo Rust Square Tablecloth', change: 'New first photo on the table', date: shiftDate(last, -4),
      figures: figures('product', [Math.round(820 * k), Math.round(41 * k)], [Math.round(160 * k), Math.round(10 * k)], 2.0, 4) },
  ];
  return { brand, days: n, min_views: 100, min_device_views: 300, from, to: last, products, listings, changes, notes: {}, cut_off: [] };
}

/** The rates of the days Page clicks is compared with (page_clicks.before): a little above the days shown. */
function demoClicksBefore(brand, days) {
  if (!days.base) return { brand, from: null, to: null, notes: {} };
  const d = demoPageClicks(brand, { ...days.base, n: days.n }), up = (v) => round(v * 1.05, 1);
  const by = (list, key, value) => Object.fromEntries(list.map((x) => [x[key], up(x[value])]));
  const { products: p, listings: l } = d;
  return { brand, from: d.from, to: d.to, notes: {},
    products: { views: p.views, rate: up(p.rate), lost_cents: Math.round(p.lost_cents * 0.9), kinds: by(p.kinds, 'category', 'rate'), pages: by([...p.fix, ...p.best], 'handle', 'rate') },
    listings: { collection_views: l.collection_views, collection_per_100: up(l.collection_per_100), pages: by([...l.fix, ...l.best, l.home, l.search], 'page', 'per_100') } };
}

/** CRO > Page clicks > Week by week: made-up 13 weeks (Monday to Sunday) in the /api/cro/page-clicks/weeks shape. */
function demoPageWeeks(brand, page, to) {
  const product = page.includes('/products/');
  const last = shiftDate(to, -1);
  const day = new Date(`${last}T00:00:00Z`);
  const sunday = shiftDate(last, -((day.getUTCDay() + 7) % 7));
  const weeks = Array.from({ length: 13 }, (_, i) => {
    const from = shiftDate(sunday, -7 * (13 - i) + 1), views = Math.round((product ? 180 : 420) * (1 + i / 10));
    const rate = product ? 5 + (i % 4) * 0.6 : 17 + (i > 9 ? 10 : 0) + (i % 3);
    return { from, to: shiftDate(from, 6), views, hits: Math.round(views * rate / 100), rate: round(rate, 1), shop_rate: product ? round(6.5 + (i % 3) * 0.3, 1) : round(43 + (i % 2), 1) };
  });
  return { brand, page, kind: product ? 'product' : 'collection', weeks, note: null };
}

/** CRO > Customer interest (owner, 14 Dec 2026): made-up groups in the /api/cro/interest shape
 * (modules/cro/interest.py summary), the four weeks to the last whole week before `to` against the four before. */
function demoInterest(brand, to) {
  const k = brand === 'cpc' ? 0.45 : 1;
  const day = new Date(`${to}T00:00:00Z`);
  const monday = new Date(day); monday.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7) - 7);
  const iso = (d) => d.toISOString().slice(0, 10);
  const add = (d, n) => { const x = new Date(d); x.setUTCDate(x.getUTCDate() + n); return x; };
  const recentFrom = add(monday, -21);
  const totals = { views: Math.round(76000 * k), views_before: Math.round(80600 * k), carts: Math.round(8400 * k), units: Math.round(3800 * k), units_before: Math.round(2750 * k), net_cents: Math.round(24300000 * k) };
  totals.per_1000 = Math.round(10000 * totals.units / totals.views) / 10;
  // [name, views, views before, units, units before, average price in dollars, tag]
  const groups = {
    category: [['Tablecloth', 38400, 28200, 1950, 1040, 62, 'push'], ['Quilt', 23200, 39700, 440, 815, 140, 'fix'], ['Napkin', 3550, 2850, 470, 250, 45, 'push'],
      ['Pillow cover', 2890, 5140, 325, 435, 46, 'easy'], ['Placemat', 1800, 1400, 120, 64, 56, null], ['Table runner', 1710, 1500, 118, 77, 36, null],
      ['Tissue box cover', 1080, 560, 190, 60, 23, 'push'], ['Tree skirt', 890, 400, 40, 9, 47, null], ['Curtain', 465, 560, 9, 4, 120, 'fix'], ['Lampshade', 226, 180, 0, 0, 60, 'fix']],
    shape: [['Square & rectangle', 23050, 19300, 905, 540, 62, null], ['Round', 8070, 5720, 415, 210, 70, 'push']],
    edge: [['Scallop edge', 10490, 7540, 795, 410, 60, 'push'], ['Ruffle', 3440, 2980, 175, 107, 47, null], ['Embroidered', 2520, 2090, 300, 226, 45, 'push'], ['Piping', 1930, 2750, 127, 158, 44, 'easy']],
    colour: [['Blue', 22900, 28500, 990, 790, 64, null], ['Green', 18000, 16900, 995, 670, 62, null], ['Red', 11700, 5550, 605, 188, 62, 'push'],
      ['Brown / neutral', 10800, 11500, 410, 500, 64, null], ['Pink', 10250, 12300, 530, 420, 65, 'fading'], ['Yellow / gold', 6310, 7500, 215, 260, 63, 'fading'], ['White / ivory', 580, 480, 56, 36, 48, 'push']],
    print: [['Stripe', 12060, 9200, 1000, 545, 56, 'push'], ['Floral', 2800, 3620, 78, 58, 75, 'fix'], ['Mughal / buta', 2290, 4500, 60, 101, 97, 'fix'], ['Vine / leaf', 1480, 1370, 38, 50, 85, null], ['Ikat', 1030, 730, 47, 14, 64, null]],
  };
  const labels = { category: 'Category', shape: 'Tablecloth shape', edge: 'Edge', colour: 'Colour', print: 'Print' };
  const row = ([name, v, vb, u, ub, price, tag]) => {
    const views = Math.round(v * k), viewsBefore = Math.round(vb * k), units = Math.round(u * k), unitsBefore = Math.round(ub * k);
    return { name, views, views_before: viewsBefore, share: views / totals.views, share_before: viewsBefore / totals.views_before,
      carts: Math.round(views * 0.11), units, units_before: unitsBefore, unit_share: units / totals.units, unit_share_before: unitsBefore / totals.units_before,
      net_cents: units * price * 100, per_1000: views ? Math.round(10000 * units / views) / 10 : null, tag: views >= 200 ? tag : null }; // as the server: no verdict under 200 views
  };
  const dimensions = Object.entries(groups).map(([key, list]) => ({ key, label: labels[key], rows: list.map(row) }));
  const cards = { push: [], easy: [], fix: [], gaps: [] };
  for (const d of dimensions) for (const r of d.rows) if (cards[r.tag]) cards[r.tag].push({ ...r, dimension: d.label });
  cards.push = cards.push.sort((a, b) => b.net_cents - a.net_cents).slice(0, 6);
  cards.fix = cards.fix.sort((a, b) => (b.views * totals.per_1000 / 1000 - b.units) - (a.views * totals.per_1000 / 1000 - a.units)).slice(0, 6);
  cards.gaps = [{ words: 'duvet cover', site: Math.round(33 * k), google: 1, example: 'duvet cover' }, { words: 'comforter', site: Math.round(15 * k), google: Math.round(87 * k), example: 'block print comforter' },
    { words: 'oval', site: Math.round(22 * k), google: 0, example: 'oval tablecloth' }, { words: 'bedspread', site: 6, google: Math.round(52 * k), example: 'block print bedspread' }];
  return { brand, switched_on: true, weeks_stored: 8, weeks_needed: 8, complete: true,
    recent: { from: iso(recentFrom), to: iso(add(monday, 6)), weeks: 4 }, before: { from: iso(add(recentFrom, -28)), to: iso(add(recentFrom, -1)), weeks: 4 },
    totals, dimensions, cards, print_known: 0.29, currency: 'USD', states: { ga4: 'ok', gsc: 'ok' }, notes: {} };
}

export const routes = [
  ['GET', '/cro/overview', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query);
    const cur = stats(p.current);
    const tooEarly = cur.orders < 20;
    const base = (fn) => (p.baselines.length ? avg(p.baselines, fn) : null);
    const metrics = {
      orders: block(cur.orders, base((s) => stats(s).orders), tooEarly, p.baseLabel),
      revenue: block(cur.revenue, base((s) => stats(s).revenue), tooEarly, p.baseLabel),
      aov: block(cur.aov, base((s) => stats(s).aov), tooEarly, p.baseLabel),
    };
    const complete = p.partial ? p.current.slice(0, -1) : p.current;
    if (!complete.length) {
      metrics.conversion_rate = { ...block(null, null, true, p.baseLabel), sessions: null, base_label: 'Shopify reports sessions for complete days only' };
    } else {
      const sessions = sum(complete, 'sessions');
      const value = rate(sum(complete, 'done'), sessions);
      metrics.conversion_rate = { ...block(value, base((s) => rate(sum(s, 'done'), sum(s, 'sessions'))), sessions < 500, p.baseLabel),
        sessions, base_label: `${cur.orders} orders from ${sessions.toLocaleString('en-US')} sessions${p.partial ? ' (today left out)' : ''}` };
      const baseSessions = p.baselines.length ? avg(p.baselines, (s) => sum(s, 'sessions')) : null;
      metrics.sessions = block(sessions, baseSessions, sessions < 500, p.baseLabel);
      if (!p.partial)
        metrics.revenue_per_session = block(round(cur.revenue / sessions), baseSessions ? round(avg(p.baselines, (s) => stats(s).revenue) / baseSessions) : null, sessions < 500, p.baseLabel);
    }
    return { brand, ...info(p), timezone: TZ[brand], as_of: new Date().toISOString(), metrics, health: { last_order_at: hoursAgo(0.4) },
      cvr_error: null, data_since: dayAgo(63), order_data: orderData };
  }],
  ['GET', '/cro/sales-breakdown', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query);
    const cur = sales(p.current);
    const base = Object.fromEntries(Object.keys(cur).map((k) => [k, p.baselines.length ? avg(p.baselines, (s) => sales(s)[k]) : null]));
    const tooEarly = cur.orders < 20;
    const ROWS = [['gross', 'Gross sales'], ['discounts', 'Discounts'], ['returns', 'Returns'], ['net', 'Net sales'], ['shipping', 'Shipping'], ['tax', 'Taxes'], ['total', 'Total sales']];
    return { brand, ...info(p), too_early: tooEarly,
      rows: ROWS.map(([key, label]) => ({ key, label, ...block(cur[key], base[key], tooEarly, p.baseLabel) })),
      note: "Returns is Shopify's total refunded amount for the order, which can include refunded shipping or tax, not only products.", order_data: orderData };
  }],
  ['GET', '/cro/sales-trend', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 14, false);
    const pickDay = (list) => list.map((d) => ({ date: d.date, orders: d.orders, revenue: round(d.revenue), net: round(d.subtotal - d.refunded) }));
    return { brand, ...info(p), days: p.n, current: pickDay(p.current), previous: p.baselines.length ? pickDay(p.baselines[0]) : [], order_data: orderData };
  }],
  ['GET', '/cro/order-health', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 30);
    return { brand, ...info(p), ...health(p.current), order_data: orderData };
  }],
  ['GET', '/cro/products', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 30);
    return { brand, ...info(p), days: p.n, products: productRows(db, brand, p.n), order_data: orderData };
  }],
  ['GET', '/cro/conversion', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 7, false);
    const complete = p.partial ? p.current.slice(0, -1) : p.current;
    const total = (list) => funnelRow(list.reduce((a, d) => ({ date: '', sessions: a.sessions + d.sessions, cart: a.cart + d.cart, checkout: a.checkout + d.checkout, done: a.done + d.done }),
      { date: '', sessions: 0, cart: 0, checkout: 0, done: 0 }));
    const t = total(complete);
    const b = p.baselines.length ? total(p.baselines[0]) : null;
    const ends = (list) => [list[0]?.date, list[list.length - 1]?.date];
    return { brand, ...info(p), days: complete.length, trend: complete.map(funnelRow), baseline_trend: p.baselines.length ? p.baselines[0].slice(0, complete.length).map(funnelRow) : [], total: t, baseline_total: b,
      funnel: demoFunnel(t, ...ends(complete)), baseline_funnel: b && p.baselines.length ? demoFunnel(b, ...ends(p.baselines[0])) : null,
      conversion_change_pct: b && b.conversion_rate && t.conversion_rate !== null ? round(((t.conversion_rate - b.conversion_rate) / b.conversion_rate) * 100) : null,
      today_left_out: p.partial };
  }],
  ['GET', '/cro/funnel', ({ query, db }) => {
    const { brand } = storeOf(query);
    const c = complete(db, brand);
    return { brand, ...funnelRow(c[c.length - 1]) };
  }],
  ['GET', '/cro/segments', ({ query, db }) => {
    const { brand } = storeOf(query);
    const dimension = query.dimension === 'channel' ? 'channel' : query.dimension === 'device' ? 'device' : null;
    if (!dimension) throw new DemoError(400, 'Unknown dimension; expected device or channel.', 'bad_request');
    const p = plan(db, brand, query, 7, false);
    const now = sum(p.current, 'sessions');
    const before = p.baselines.length ? sum(p.baselines[0], 'sessions') : 0;
    const SHARES = dimension === 'device'
      ? [['mobile', 0.72, 1.6, 0.1], ['desktop', 0.2, 3.4, -0.2], ['tablet', 0.08, 2.2, 0.05]]
      : [['direct', 0.34, 2.6, 0.1], ['search', 0.31, 2.2, -0.1], ['social', 0.22, 1.1, 0.2], ['email', 0.08, 4.1, 0.3], ['unknown', 0.05, 0.9, 0]];
    const out = SHARES.map(([label, share, cvr, delta]) => {
      const sessions = Math.round(now * share);
      const base = Math.round(before * share);
      return { label, sessions, orders: Math.round((sessions * cvr) / 100), added_to_cart_rate: round(cvr * 4.5), conversion_rate: cvr,
        baseline_sessions: base || null, baseline_conversion_rate: base ? round(cvr - delta) : null, sessions_change_pct: base ? round(((sessions - base) / base) * 100, 1) : null,
        conversion_rate_change_pts: base ? round(delta) : null };
    });
    return { brand, ...info(p), dimension, days: p.n, rows: out, revenue_available: false,
      revenue_note: "AOV and revenue per session are not split by device or channel: Shopify does not link order revenue to the session's device or channel in this data." };
  }],
  // ---- batch 2: Shopify session reports (synthetic shares of the demo days' figures) ----
  ['GET', '/cro/traffic-changes', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 7, false);
    const { cur, base } = sessionDays(p);
    const now = sum(cur, 'sessions'), before = base.length ? sum(base, 'sessions') : Math.round(now * 0.93);
    const table = (dim, shares) => shares.map(([key, share, cvr, delta, rps]) => {
      const s1 = Math.round(now * share), s0 = Math.round(before * (share - delta / 40));
      const c1 = cvr / 100, c0 = Math.max(0.001, (cvr - delta) / 100);
      const b1 = Math.round(s1 * c1), b0 = Math.round(s0 * c0);
      return { key, label: key[0].toUpperCase() + key.slice(1), sessions: s1, previous_sessions: s0, sessions_change_pct: s0 ? round(((s1 - s0) / s0) * 100, 1) : null,
        conversion_rate: round(c1 * 100), previous_conversion_rate: round(c0 * 100), conversion_change_pts: round(delta), purchases: b1, previous_purchases: b0,
        traffic_effect: round((s1 - s0) * c0, 1), conversion_effect: round(s1 * (c1 - c0), 1), enough_data: s1 >= 300 && s0 >= 300,
        ...(dim === 'channel' ? { revenue: round(s1 * rps), revenue_per_session: rps, previous_revenue_per_session: round(rps * 0.94), revenue_per_session_change_pct: 6.4 } : {}) };
    });
    const device = table('device', [['mobile', 0.72, 1.9, 0.25], ['desktop', 0.2, 3.6, -0.2], ['tablet', 0.08, 2.2, 0.05]]);
    const channel = table('channel', [['social', 0.4, 1.4, 0.15, 1.6], ['direct', 0.3, 3.1, 0.3, 3.4], ['search', 0.2, 2.4, -0.1, 2.6], ['email', 0.06, 4.2, 0.2, 4.8], ['unknown', 0.04, 0.9, 0, 0.9]]);
    const movers = [...device.map((r) => ['device', r]), ...channel.map((r) => ['channel', r])].filter(([, r]) => r.enough_data)
      .flatMap(([dim, r]) => [
        { dimension: dim, segment: r.label, kind: 'conversion', effect: r.conversion_effect,
          text: `${dim === 'device' ? `${r.label} conversion` : `Conversion from ${r.label}`} ${r.conversion_effect > 0 ? 'rose' : 'fell'} from ${r.previous_conversion_rate}% to ${r.conversion_rate}% (${r.conversion_change_pts > 0 ? '+' : ''}${r.conversion_change_pts.toFixed(2)} pts): about ${Math.abs(Math.round(r.conversion_effect))} ${r.conversion_effect > 0 ? 'more' : 'fewer'} purchases.` },
        { dimension: dim, segment: r.label, kind: 'traffic', effect: r.traffic_effect,
          text: `${dim === 'device' ? `${r.label} visits` : `Visits from ${r.label}`} ${r.sessions > r.previous_sessions ? 'rose' : 'fell'} ${Math.abs(Math.round(r.sessions_change_pct ?? 0))}% (${r.previous_sessions.toLocaleString('en-US')} to ${r.sessions.toLocaleString('en-US')}): about ${Math.abs(Math.round(r.traffic_effect))} ${r.traffic_effect > 0 ? 'more' : 'fewer'} purchases.` },
      ]).filter((m) => Math.abs(m.effect) >= 1).sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect)).slice(0, 3).map((m) => ({ ...m, good: m.effect > 0 }));
    return { brand, ...info(p), window: windowOf(cur, base), total_sessions: now, too_early: now < 500, min_segment_sessions: 300,
      device, channel, movers: now < 500 ? [] : movers, revenue_available: true, errors: {} };
  }],
  ['GET', '/cro/geo', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28, false);
    const { cur, base } = sessionDays(p);
    const now = sum(cur, 'sessions');
    const rows = (list) => list.map(([label, share, cvr, delta]) => ({ label, sessions: Math.round(now * share), share_pct: round(share * 100, 1), cart_rate: round(cvr * 2.8, 1),
      conversion_rate: cvr, orders: Math.round((now * share * cvr) / 100), previous_sessions: Math.round(now * share * 0.95), previous_conversion_rate: round(cvr - delta),
      conversion_change_pts: now * share >= 100 ? round(delta) : null, too_few_sessions: now * share < 100 }));
    return { brand, ...info(p), window: windowOf(cur, base), min_sessions: 100, errors: {},
      countries: rows([['United States', 0.9, 2.1, 0.2], ['Canada', 0.04, 1.6, -0.1], ['United Kingdom', 0.025, 1.2, 0.1], ['Australia', 0.015, 1.4, 0], ['India', 0.02, 0.4, 0]]),
      us_states: rows([['California', 0.1, 1.9, 0.1], ['Texas', 0.08, 2.2, 0.3], ['Florida', 0.07, 2.0, -0.2], ['New York', 0.07, 2.4, 0.1], ['Illinois', 0.04, 2.1, 0]]) };
  }],
  ['GET', '/cro/landing-pages', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28, false);
    const { cur, base } = sessionDays(p);
    const now = sum(cur, 'sessions');
    const aov = brand === 'ridhi' ? 104 : 92;
    const pages = DEMO_PAGES.map(([path, type, share, bounce, cvr, src], i) => {
      const s = Math.round(now * share);
      const change = i === 4 ? 7.2 : i % 2 ? -1.1 : 0.8;
      const revenue = round((s * cvr * aov) / 100);
      return { path, page_type: type, sessions: s, bounce_rate: bounce, added_to_cart_rate: round(cvr * 3.2), conversion_rate: cvr, previous_sessions: Math.round(s * 0.92),
        previous_bounce_rate: round(bounce - change), bounce_change_pts: s >= 100 ? change : null, previous_conversion_rate: round(cvr * 0.95), conversion_change_pts: s >= 100 ? round(cvr * 0.05) : null,
        too_few_sessions: s < 100, revenue, orders: Math.round((s * cvr) / 100), revenue_per_session: s ? round(revenue / s) : null, top_source: src, top_source_share: 61 + i,
        bounce_flag: s >= 100 && change >= 5 };
    });
    const rows = (list) => list.map(([label, share, bounce, cvr, change]) => ({ label, sessions: Math.round(now * share), bounce_rate: bounce, added_to_cart_rate: round(cvr * 3), conversion_rate: cvr,
      previous_sessions: Math.round(now * share * 0.93), previous_bounce_rate: round(bounce - change), bounce_change_pts: change, previous_conversion_rate: round(cvr * 0.96),
      conversion_change_pts: round(cvr * 0.04), too_few_sessions: false, share_of_sessions: round(share * 100, 1) }));
    return { brand, ...info(p), window: windowOf(cur, base), min_sessions: 100, bounce_flag_pts: 5,
      bounce_definition: "Shopify's definition: a bounce is a visit that saw only one page. Bounce rate = bounces / visits. Bots left out.",
      revenue_available: true, revenue_note: 'Revenue = total sales of orders whose visit started on this page.', pages,
      page_types: rows([['Collection', 0.56, 52, 1.2, 0.6], ['Homepage', 0.22, 38, 3.4, -0.8], ['Product', 0.15, 44, 2.8, 0.4], ['Article', 0.05, 78, 0.3, 1.2], ['Page', 0.02, 70, 0.4, 0]]),
      by_source: rows([['social', 0.4, 58, 1.4, 1.1], ['direct', 0.3, 35, 3.1, -0.4], ['search', 0.2, 41, 2.4, 0.2], ['email', 0.06, 47, 4.2, -1.0]]),
      by_device: rows([['mobile', 0.72, 51, 1.9, 0.7], ['desktop', 0.2, 39, 3.6, -0.5], ['tablet', 0.08, 46, 2.2, 0.1]]), errors: {} };
  }],
  // The Overview's Top pages table: the Landing pages answer above, cut down as /api/cro/landing-bounce gives it.
  ['GET', '/cro/landing-bounce', (ctx) => {
    const full = routes.find(([m, path]) => m === 'GET' && path === '/cro/landing-pages')[2](ctx);
    const pick = ({ path, page_type, sessions, bounce_rate, previous_bounce_rate, bounce_change_pts, bounce_flag, added_to_cart_rate, conversion_rate, previous_conversion_rate, conversion_change_pts }) =>
      ({ path, page_type, sessions, bounce_rate, previous_bounce_rate, bounce_change_pts, bounce_flag, added_to_cart_rate, conversion_rate, previous_conversion_rate, conversion_change_pts });
    const pages = full.pages.map(pick);
    const visits = pages.reduce((a, x) => a + x.sessions, 0);
    const visitsBefore = full.pages.reduce((a, x) => a + x.previous_sessions, 0);
    const before = full.pages.reduce((a, x) => a + x.previous_sessions * x.previous_bounce_rate, 0) / visitsBefore;
    const now = pages.reduce((a, x) => a + x.sessions * x.bounce_rate, 0) / visits;
    const rose = pages.filter((x) => x.bounce_flag);
    return { brand: full.brand, from: full.from, to: full.to, window: full.window, errors: {}, bounce_definition: full.bounce_definition, bounce_flag_pts: 5, min_sessions: 100,
      all: { sessions: visits, bounce_rate: round(now), previous_bounce_rate: round(before), bounce_change_pts: round(now - before) },
      top: pages.slice(0, 5), rose: rose.slice(0, 3), rose_count: rose.length,
      // Best converting (landing.best_pages): enough visits and a sale, highest share that bought first.
      best: pages.filter((x) => x.sessions >= 100 && x.conversion_rate > 0).sort((a, b) => b.conversion_rate - a.conversion_rate || b.sessions - a.sessions).slice(0, 5) };
  }],
  ['GET', '/cro/landing-grids', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28, false);
    const { cur, base } = sessionDays(p);
    const now = sum(cur, 'sessions');
    const r = rng(brand === 'ridhi' ? 5 : 9);
    const mk = (s, cvr) => ({ sessions: s, conversion_rate: s >= 30 ? round(cvr, 2) : null, added_to_cart_rate: s >= 30 ? round(cvr * 3.1, 2) : null, bounce_rate: s >= 30 ? round(70 - cvr * 8, 2) : null });
    const grid = (rows, cols, base) => {
      const raw = rows.map((_, i) => cols.map((_, j) => { const s = Math.round((now * (0.3 / (i + 1)) * (0.5 / (j + 1)))); return [s, base * (0.5 + r())]; }));
      const tot = (list) => { const s = list.reduce((a, [n]) => a + n, 0); return mk(s, s ? list.reduce((a, [n, c]) => a + n * c, 0) / s : 0); };
      return { rows, columns: cols, cells: raw.map((row) => row.map(([n, c]) => mk(n, c))), row_totals: raw.map(tot),
        column_totals: cols.map((_, j) => tot(raw.map((row) => row[j]))), total: tot(raw.flat()) };
    };
    return { brand, ...info(p), window: windowOf(cur, base), errors: {},
      page_by_source: grid(['/collections/quilts', '/', '/collections/tablecloths', '/products/demo-indigo-quilt', '/collections/sale'], ['social', 'direct', 'search', 'email'], 2),
      type_by_device: grid(['Collection', 'Homepage', 'Product', 'Article'], ['mobile', 'desktop', 'tablet'], 2.2) };
  }],
  ['GET', '/cro/page-attention', ({ query, db }) => demoAttention(storeOf(query).brand, demoLast(db, query), demoDates(query, demoLast(db, query), 7))],
  ['GET', '/cro/journey', ({ query, db }) => {
    const { brand } = storeOf(query), days = demoDates(query, demoLast(db, query), 28), before = query.part === 'before';
    const w = before ? days.base : days;
    return { brand, journey: w ? withoutProduct(demoJourney(brand, w, before)) : null };
  }],
  ['GET', '/cro/journey/product', ({ query, db }) => {
    const { brand } = storeOf(query), days = demoDates(query, demoLast(db, query), 28);
    return { brand, now: productStep(demoJourney(brand, days)), before: days.base ? productStep(demoJourney(brand, days.base, true)) : null };
  }],
  ['GET', '/cro/homepage-ideas', ({ query, db }) => demoHomepage(storeOf(query).brand, complete(db, storeOf(query).brand).at(-1).date)],
  ['GET', '/cro/interest', ({ query, db }) => demoInterest(storeOf(query).brand, complete(db, storeOf(query).brand).at(-1).date)],
  ['GET', '/cro/page-clicks', ({ query, db }) => demoPageClicks(storeOf(query).brand, demoDates(query, demoLast(db, query), 28, 1))],
  ['GET', '/cro/page-clicks/before', ({ query, db }) => demoClicksBefore(storeOf(query).brand, demoDates(query, demoLast(db, query), 28, 1))],
  ['GET', '/cro/page-clicks/weeks', ({ query, db }) => {
    const page = String(query.page || '');
    if (!/^\/(products|collections|pages)\/[^/]+$|^\/$|^\/search$/.test(page)) throw new DemoError(400, `'${page}' is not a product, collection or own page of the shop.`, 'bad_request');
    return demoPageWeeks(storeOf(query).brand, page, complete(db, storeOf(query).brand).at(-1).date);
  }],
  ['GET', '/cro/homepage-offers', ({ query, db }) => demoOffers(storeOf(query).brand, complete(db, storeOf(query).brand).at(-1).date)],
  ['PUT', '/cro/homepage-sites', ({ query, body }) => {
    const { brand } = storeOf(query);
    const sites = (body?.sites ?? []).map((s) => String(s).trim().toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').split('/')[0]).filter(Boolean);
    DEMO_WATCH[brand] = { sites: [...new Set(sites)].slice(0, 12), saved: true, updated_at: new Date().toISOString(), updated_by: 'demo@flowmerce.app', max: 12 };
    return DEMO_WATCH[brand];
  }],
  ['POST', '/cro/homepage-ideas/mark', ({ query, body, db }) => {
    const { brand } = storeOf(query);
    const to = complete(db, brand).at(-1).date;
    const marks = demoMarks(brand, to);
    const key = String(body?.key ?? '');
    const page = demoHomepage(brand, to);
    const label = page.gaps.rows.find((r) => r.key === key)?.label ?? page.ideas.items.find((x) => x.key === key)?.title ?? key;
    if (body?.state === 'undone')
      delete marks[key];
    else if (!marks[key] || marks[key].state !== 'done')
      marks[key] = { state: body?.state, at: new Date().toISOString(), by: 'demo@flowmerce.app', label, ...(body?.state === 'done' ? { live: body?.live, note: body?.note ?? '' } : {}) };
    return { key, mark: marks[key] ?? null, created: body?.state === 'done' };
  }],
  ['POST', '/cro/homepage-ideas/check', ({ query }) => {
    const { brand } = storeOf(query);
    DEMO_HOME_CHECKED[brand] = new Date().toISOString();
    return { site: brand === 'cpc' ? 'cpc.example' : 'ridhi.example', read_at: DEMO_HOME_CHECKED[brand] };
  }],
  ['POST', '/cro/homepage-ideas/make', ({ query }) => {
    DEMO_IDEAS_MADE[storeOf(query).brand] = new Date().toISOString();
    return { running: true };
  }],
  ['GET', '/cro/homepage-ideas/make', () => ({ running: false })],
  // The watch list's "From the competitor list" (homepage_ideas.suggested_sites): made-up direct competitors.
  ['GET', '/cro/homepage-sites/suggest', () => ({ brands: [{ name: 'Rival One', site: 'rival-one.example' }, { name: 'Rival Three', site: 'rival-three.example' }], no_website: 3, off: null })],
  ['GET', '/cro/site-health', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28, false);
    const { cur, base } = sessionDays(p);
    // Shopify's real visits: LCP, INP and CLS with shares, FCP and TTFB without (Shopify gives no counts for them).
    const vit = (lcp, inp, cls, loads, prev, fcp = Math.round(lcp * 0.68), ttfb = Math.round(lcp * 0.4)) => ({ page_loads: loads, lcp_median: Math.round(lcp * 0.76),
      fcp: { p75: fcp, rating: rating('fcp', fcp), good_share: null, poor_share: null, previous_p75: prev ? fcp + 40 : null, change: prev ? -40 : null },
      ttfb: { p75: ttfb, rating: rating('ttfb', ttfb), good_share: null, poor_share: null, previous_p75: prev ? ttfb : null, change: prev ? 0 : null },
      lcp: { p75: lcp, rating: rating('lcp', lcp), good_share: 92.4, poor_share: 2.1, previous_p75: prev ? lcp + 60 : null, change: prev ? -60 : null },
      inp: { p75: inp, rating: rating('inp', inp), good_share: 88.1, poor_share: 3.0, previous_p75: prev ? inp - 12 : null, change: prev ? 12 : null },
      cls: { p75: cls, rating: rating('cls', cls), good_share: 96.5, poor_share: 1.2, previous_p75: prev ? cls : null, change: prev ? 0 : null } });
    const loads = sum(cur, 'sessions') * 2;
    const trend = cur.map((d, i) => ({ date: d.date, page_loads: Math.round(d.sessions * 1.4), lcp_s: round(1.35 + ((i * 7) % 5) / 20, 2), inp_ms: 130 + (i % 4) * 6, cls: 0.03 }));
    return { brand, ...info(p), window: windowOf(cur, base),
      limits: Object.fromEntries(Object.entries(LIMITS).map(([k, [good, poor]]) => [k, { good, poor, unit: k === 'cls' ? '' : 'ms' }])),
      speed_available: true, devices: { Mobile: vit(1480, 218, 0.04, Math.round(loads * 0.78), true, 1006, 695), Desktop: vit(1720, 122, 0.03, Math.round(loads * 0.22), true) },
      ...demoSpeedTests(p.to),
      page_types: [['Collection', 1520, 140, 0.04], ['Homepage', 1390, 120, 0.02], ['Product', 1610, 150, 0.06], ['Article', 2680, 110, 0.12]].map(([label, l, n, c]) => ({ label, ...vit(l, n, c, 4000, false) })),
      pages: [['/collections/quilts', 1530], ['/', 1390], ['/collections/tablecloths', 1480], ['/products/demo-indigo-quilt', 1660], ['/blogs/news/care-guide', 2710]].map(([path, l]) => ({ path, ...vit(l, 140, 0.05, 2000, false) })),
      trend, late_note: null, errors: {},
      search: { sessions_with_searches: Math.round(sum(cur, 'sessions') * 0.033), share_of_sessions: 3.3, searcher_conversion_rate: 6.6, non_searcher_conversion_rate: 1.9,
        search_added_to_cart_rate: 16.2, search_click_rate: 67.5, searches: 5400, zero_result_searches: 31, zero_result_share: 0.6,
        top_terms: [['round tablecloth', 450, 45.6], ['quilt', 260, 51.2], ['christmas', 205, 35.1], ['napkins', 186, 38.2], ['runner', 134, 38.1]].map(([term, searches, click_rate]) => ({ term, searches, click_rate })),
        zero_result_terms: [['diary', 6], ['gift card holder', 3], ['92"', 1]].map(([term, searches]) => ({ term, searches })) } };
  }],
  ['GET', '/cro/overview-trends', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28, false);
    const { cur, base } = sessionDays(p);
    const aovOf = (d) => ({ date: d.date, aov: d.orders ? round((d.subtotal + d.discounts) / d.orders) : 0, orders: d.orders });
    const total = sum(cur, 'revenue');
    const ch = [['Online Store', 0.92], ['Shop', 0.05], ['Facebook & Instagram', 0.02], ['Draft Orders', 0.01]];
    return { brand, ...info(p), window: windowOf(cur, base), aov: cur.map(aovOf), previous_aov: base.map(aovOf), errors: {},
      channels: ch.map(([label, share]) => ({ label, total_sales: round(total * share), orders: Math.round(sum(cur, 'orders') * share), share_pct: round(share * 100, 1) })) };
  }],
  // Why checkouts are left (owner, 17 Dec 2026; modules/cro/checkout_why.py): made-up counts in the real shape.
  ['GET', '/cro/checkout-why', ({ query }) => {
    const { brand } = storeOf(query);
    const g = (key, label, went, of, rest, verdict, extra = 0) => ({ key, label, went, of, share: round((went / of) * 100, 1), rest_share: rest, verdict, extra_cents: extra });
    return { brand, cut: false, currency: 'USD', from: '2026-11-17', to: '2026-12-16', ways_from: '2026-11-17', ways_to: '2026-12-16', recent_from: '2026-12-14', stopped: '', read: 288, missing: {},
      checkouts: { left: 281, left_cents: 2654635, bought_later: 7, bought_later_cents: 46813, other_currency: 0 }, orders: 2554, store_share: 9.9,
      shipping: { orders: 2554, paid: 0 },
      products: [g('11', 'Dark Salmon Pink Quilt', 18, 57, 9.6, 'likely', 61200), g('12', 'Garnet Red Round Tablecloth', 13, 95, 9.8, 'usual'), g('13', 'Block Print Cotton Scallop Table Runner', 12, 147, 10, 'usual')],
      bands: [g('$0-50', '$0-50', 95, 1024, 10.3, 'usual'), g('$50-100', '$50-100', 95, 964, 9.9, 'usual'), g('$100-200', '$100-200', 77, 700, 9.6, 'usual'), g('$200+', '$200+', 14, 147, 9.9, 'usual')],
      codes: [g('CYBER20', 'CYBER20', 119, 991, 8.7, 'likely', 261233), g('BLACK20', 'BLACK20', 37, 422, 10, 'usual'), g('BLACK15', 'BLACK15', 6, 23, 9.7, 'too_little')],
      card_brands: [g('Mastercard', 'Mastercard', 26, 188, 3.8, 'likely'), g('Visa', 'Visa', 17, 1226, 1.4, 'usual'), g('American Express', 'American Express', 7, 481, 1.4, 'usual')],
      card_countries: [g('US', 'US', 28, 1689, 0.9, 'usual'), g('GB', 'GB', 2, 20, 1.3, 'too_little')],
      ways: [g('typed_card', 'typed_card', 47, 95, 1.0, 'likely'), g('shopify_pay', 'shopify_pay', 7, 667, 4.4, 'usual'), g('apple_pay', 'apple_pay', 1, 103, 4.6, 'usual'), g('paypal', 'paypal', 0, 54, 4.5, 'usual')] };
  }],
  ['GET', '/cro/checkout-why/payments', ({ query }) => {
    const { brand } = storeOf(query);
    const r = (key, tries, codes) => ({ key, tries, share: round((tries / 23) * 100, 1), codes });
    return { brand, from: '2026-11-17', to: '2026-12-16', stopped: '', missing: false, orders_read: 2569, orders_with_failed_try: 18, tries: 23,
      reasons: [r('bank', 12, [['DO_NOT_HONOR', 8], ['INSUFFICIENT_FUNDS', 4]]), r('fraud', 7, [['FRAUD_SUSPECTED', 7]]), r('details', 3, [['INCORRECT_CVC', 2], ['INVALID_PAYMENT_METHOD', 1]]),
        r('verification', 1, [['AUTHENTICATION_FAILED', 1]])] };
  }],
  ['GET', '/cro/checkout-extras', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28);
    const { cur, base } = sessionDays(p);
    const orders = sum(p.current, 'orders');
    const attempts = Math.round(orders * 1.03);
    const method = (label, share, ok) => ({ label, attempts: Math.round(attempts * share), successful: Math.round(attempts * share * ok), failed_attempts: Math.round(attempts * share * (1 - ok) * 1.4),
      success_rate: round(ok * 100, 1), share_of_payments: round(share * 100, 1) });
    const VALUES = [0.03, 0.08, 0.14, 0.17, 0.16, 0.12, 0.09, 0.06, 0.05, 0.03, 0.02, 0.02, 0.03];
    const threshold = db.cro.freeShipping[STORE[brand]] ?? null;
    const near = threshold ? threshold * 0.8 : null;
    const values = (n, shift) => {
      const bars = VALUES.map((share, i) => ({ from: i * 25, label: i === 12 ? '$300+' : `$${i * 25}-${i * 25 + 24}`, orders: Math.round(n * share), share: round(share * 100, 1),
        near_threshold: !!(threshold && i * 25 < threshold && i * 25 + 25 > near) }));
      const inZone = threshold ? bars.filter((b) => b.near_threshold).reduce((a, b) => a + b.orders, 0) : null;
      const above = threshold ? bars.filter((b) => b.from >= threshold).reduce((a, b) => a + b.orders, 0) : null;
      return { orders: n, average: round(sum(p.current, 'subtotal') / Math.max(1, orders) * shift), median: round(95 * shift), bars, threshold,
        near_threshold_from: near, near_threshold_orders: inZone, near_threshold_share: threshold ? rate(inZone, n, 1) : null, at_or_above_threshold_share: threshold ? rate(above, n, 1) : null,
        items: { average: round(1.77 * shift), single_item_share: round(54 / shift, 1), bars: ITEMS.map((sh, i) => ({ label: i === 4 ? '5+' : String(i + 1), orders: Math.round(n * sh), share: round(sh * 100, 1) })) } };
    };
    const ITEMS = [0.54, 0.29, 0.1, 0.04, 0.03];
    return { brand, ...info(p), window: windowOf(cur, base), order_data: orderData, payments_error: null,
      payments: { methods: [method('credit_card', 0.92, 0.983), method('paypal', 0.05, 1), method('cardserver_token', 0.03, 0.977)],
        wallets: [method('shopify_pay', 0.7, 0.983), method('apple_pay', 0.17, 0.996), method('google_pay', 0.04, 0.99)],
        attempts, successful: Math.round(attempts * 0.983), failed_attempts: Math.round(attempts * 0.024), success_rate: 98.3, previous_success_rate: 97.9,
        previous_attempts: Math.round(attempts * 0.95), previous_failed_attempts: Math.round(attempts * 0.027),
        previous_methods: [method('credit_card', 0.9, 0.979), method('paypal', 0.07, 0.99), method('cardserver_token', 0.03, 0.97)],
        previous_wallets: [method('shopify_pay', 0.68, 0.98), method('apple_pay', 0.18, 0.995), method('google_pay', 0.04, 0.99)],
        latest_day_with_data: cur.length ? cur[cur.length - 1].date : null, errors: {} },
      order_values: values(orders, 1), previous_order_values: p.baselines.length ? values(Math.round(orders * 0.95), 0.97) : null,
      free_shipping_source: threshold ? 'settings' : null };
  }],
  ['GET', '/cro/product-insights', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28, false);
    const { cur, base } = sessionDays(p);
    const ins = productInsights(db, brand, p);
    return { brand, ...info(p), window: windowOf(cur, base), ...ins, baskets: basketsDemo(ins.bought_together), order_data: orderData };
  }],
  ['GET', '/cro/discount-codes', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28, false);
    const { cur, base } = sessionDays(p);
    const now = discountSummary(cur, brand === 'ridhi' ? 0.35 : 0.32);
    const before = base.length ? discountSummary(base, brand === 'ridhi' ? 0.36 : 0.4) : null;
    return { brand, ...info(p), window: windowOf(cur, base), ...now, health: codeHealth(now, before),
      previous: before && { total_orders: before.total_orders, with_code: before.with_code, without_code: before.without_code }, skipped: [] };
  }],
  ['GET', '/cro/customers', ({ query, db }) => {
    const { brand } = storeOf(query);
    const p = plan(db, brand, query, 28, false);
    const { cur, base } = sessionDays(p);
    return { brand, ...info(p), window: windowOf(cur, base), ...customersDemo(db, brand, p, cur, base), order_data: orderData };
  }],
  ['GET', '/cro/buy-heatmap', ({ query, db }) => {
    const { brand } = storeOf(query);
    const days = Math.max(7, Math.min(56, Number(query.days) || 28));
    const c = complete(db, brand).slice(-days);
    const sessions = sum(c, 'sessions'), done = sum(c, 'done');
    const avgCvr = rate(done, sessions);
    const cells = [];
    for (let w = 0; w < 7; w++) for (let h = 0; h < 24; h++) {
      const busy = h < 6 ? 0.2 : h < 9 ? 0.6 : h < 18 ? 1 : h < 23 ? 1.3 : 0.5;
      const s = Math.round((sessions / 168) * busy * (w >= 5 ? 1.15 : 1));
      const lift = (h >= 19 && h <= 22 ? 1.35 : h < 7 ? 0.6 : 1) * (w === 1 || w === 6 ? 1.1 : 1);
      cells.push({ weekday: w, hour: h, sessions: s, orders: Math.round((s * avgCvr * lift) / 100), cvr: s >= 20 ? round(avgCvr * lift) : null });
    }
    return { brand, days, from: c[0]?.date, to: c[c.length - 1]?.date, metric: 'cvr', weekdays: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], cells,
      hours_with_data: cells.length, average_cvr: avgCvr, source: 'shopify_sessions' };
  }],
  // Home's strip by day, week or month (cro/company.py home_strip): one store's days, or both added, ending today.
  ['GET', '/cro/home-strip', ({ query, db }) => {
    const brands = query.brand ? [storeOf(query).brand] : ['ridhi', 'cpc'];
    const unit = query.unit || 'day';
    if (!['day', 'week', 'month'].includes(unit)) throw new DemoError(400, 'unit must be one of day, week, month', 'bad_request');
    const call = (path, q) => routes.find((r) => r[1] === path)[2]({ query: q, db });
    const today = brands.map((b) => rows(db, b).at(-1).date).sort()[0];
    const from = stripFrom(unit, today);
    const parts = brands.map((brand) => homeStoreDays(call('/cro/sales-trend', { brand, from, to: today, compare: 'none' }).current,
      call('/cro/conversion', { brand, from, to: today, compare: 'none' }).trend));
    return { brands, unit, from, to: today, today, days: parts.length > 1 ? homeCombineDays(parts) : parts[0] };
  }],
  ['GET', '/cro/home-period', ({ query, db }) => {
    const brands = query.brand ? [storeOf(query).brand] : ['ridhi', 'cpc'];
    const period = query.period || 'yesterday';
    if (!HOME_PERIODS.includes(period) && period !== 'custom') throw new DemoError(400, `period must be one of ${HOME_PERIODS.join(', ')} or custom`, 'bad_request');
    const call = (path, q) => routes.find((r) => r[1] === path)[2]({ query: q, db });
    const today = brands.map((b) => rows(db, b).at(-1).date).sort()[0];
    // A custom period is a tile picked on Home's strip (cro/company.py _custom_span).
    const isDay = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v ?? '');
    if (period === 'custom' && !(isDay(query.from) && isDay(query.to) && query.from <= query.to && query.to <= today))
      throw new DemoError(400, 'Pick days in order, ending today at the latest.', 'bad_request');
    const [from, to] = period === 'custom' ? [query.from, query.to] : homePeriodRange(period, today);
    const n = Math.round((Date.parse(to) - Date.parse(from)) / 86400000) + 1;
    // A picked week or month is drawn exactly; a preset or one day shows at least 14 days (cro/company.py chart_start).
    const chartFrom = period === 'custom' && n >= 2 ? from : shiftDate(to, -(Math.max(14, n) - 1));
    const prevFrom = shiftDate(from, -n);
    const spanFrom = [shiftDate(to, -27), chartFrom, prevFrom].sort()[0];
    const monthFrom = `${today.slice(0, 8)}01`;
    const parts = brands.map((brand) => {
      const one = { brand, from, to, compare: 'previous' };
      const overview = call('/cro/overview', one);
      const month = period === 'mtd' ? overview : call('/cro/overview', { brand, from: monthFrom, to: today, compare: 'none' });
      const chart = call('/cro/sales-trend', { brand, from: chartFrom, to, compare: 'previous' });
      const visits = call('/cro/conversion', { brand, from: spanFrom, to, compare: 'none' }).trend;
      return { brand, overview, breakdown: call('/cro/sales-breakdown', one), chart: { current: chart.current, previous: chart.previous },
        visits, seen: call('/cro/journey-seen', { brand, from, to }),
        days: homeStoreDays(call('/cro/sales-trend', { brand, from: spanFrom, to, compare: 'none' }).current, visits),
        monthSales: month.metrics.revenue.value, goal: db.cro.goals?.[brand] ?? 0 };
    });
    const partial = to === today;
    let { metrics } = parts[0].overview;
    let { breakdown, days, chart } = parts[0];
    let byBrand = [];
    if (parts.length > 1) {
      days = homeCombineDays(parts.map((p) => p.days));
      metrics = homeCombineMetrics(parts.map((p) => p.overview.metrics), days, [from, to], [prevFrom, shiftDate(from, -1)], partial);
      breakdown = homeCombineBreakdown(parts.map((p) => p.breakdown), (metrics.orders.value || 0) < 20);
      chart = { current: homeCombineSeries(parts.map((p) => p.chart.current)), previous: homeCombineSeries(parts.map((p) => p.chart.previous)) };
      byBrand = parts.map((p) => ({ brand: p.brand, revenue: p.overview.metrics.revenue.value, orders: p.overview.metrics.orders.value,
        share: ratio2(p.overview.metrics.revenue.value, metrics.revenue.value, 100) }));
    }
    return { brands, period, from, to, today, is_partial: partial, period_label: parts[0].overview.period_label,
      baseline_label: metrics.orders.baseline_label, timezone: parts.length === 1 ? parts[0].overview.timezone : null, metrics,
      breakdown: { rows: breakdown.rows, baseline_label: breakdown.baseline_label, too_early: breakdown.too_early }, chart, days, ...homeJourney(parts.map((p) => p.visits), parts.map((p) => p.seen), from, to), by_brand: byBrand,
      goal: homeMonthGoal(parts.map((p) => p.goal), parts.map((p) => p.monthSales), today),
      last_order_at: parts.map((p) => p.overview.health.last_order_at).sort().at(-1), orders_synced_at: orderData.last_run_at, cvr_error: null };
  }],
  ['GET', '/cro/home', ({ query, db }) => {
    const brands = query.brand ? [storeOf(query).brand] : ['ridhi', 'cpc'];
    return { stores: homeStores(db, brands) };
  }],
  ['GET', '/cro/recommendations', ({ query, db }) => {
    const { brand, store } = storeOf(query);
    const c = complete(db, brand).slice(-28);
    const sessions = sum(c, 'sessions');
    const cvr = rate(sum(c, 'done'), sessions);
    const aov = round(sum(c, 'subtotal') / Math.max(1, sum(c, 'orders')));
    const item = (kind, action, key, title, area, segment, evidence, visits, gap, extra = '') => ({ key, kind, action, effort: { landing_fix: 'Medium', landing_bounce: 'Medium', landing_promote: 'Low', source_test: 'Medium', source_promote: 'Low', payment_method: 'Low', product_leaky: 'Medium', funnel_step: 'Medium', search_clicks: 'Low' }[kind],
      area, segment, title, explanation: evidence[0], evidence: evidence[0], evidence_list: evidence, priority: action === 'fix' ? 'High' : 'Medium', suggested_action: evidence.at(-1), affected_metric: area,
      impact: round(visits * gap / 100 * aov), impact_formula: `${visits.toLocaleString('en-US')} visits × ${gap.toFixed(2)} pts conversion gap × $${Math.round(aov)} average order${extra}` });
    const v = (share) => Math.round(sessions * share);
    const recs = [
      item('landing_fix', 'fix', 'landing_fix:/collections/quilts', 'Fix how we sell quilts', 'Landing pages', 'Collection · /collections/quilts',
        [`${v(0.34).toLocaleString('en-US')} visits, 0.9 of 100 buy. We would expect ${cvr.toFixed(1)} of 100.`, `${v(0.34).toLocaleString('en-US')} visits, conversion 0.90% vs store ${cvr}%`, 'Bounce 52.0%, add to cart 2.9%', 'Main traffic: social (61% of visits)'], v(0.34), Math.max(0.2, cvr - 0.9)),
      item('source_promote', 'promote', 'source_promote:email', `Grow Email traffic: converts 4.20% vs ${cvr}% store`, 'Landing pages', 'Traffic source · Email',
        [`${v(0.06).toLocaleString('en-US')} visits, conversion 4.20%`], v(0.06), 4.2 - cvr, ' (extra earned by these visits vs average)'),
      item('landing_bounce', 'fix', 'landing_bounce:/collections/sale', 'Find what changed on the Sale page', 'Landing pages', 'Collection · /collections/sale',
        ['61 of 100 leave at once, up from 54. Fewer buy.', 'Bounce 53.8% → 61.0% (before → now)', `Conversion 1.20% → 1.10% on ${v(0.06).toLocaleString('en-US')} visits`, 'Check the change log for what changed on this page'], v(0.06), 0.1),
      item('source_test', 'test', 'source_test:pinterest', 'Test a better first page for Pinterest visitors', 'Landing pages', 'Traffic source · Pinterest',
        [`${v(0.03).toLocaleString('en-US')} visits, 0.6 of 100 buy. The store's usual is ${cvr.toFixed(1)} of 100.`, `${v(0.03).toLocaleString('en-US')} visits, conversion 0.60% vs store ${cvr}%`, 'Bounce 71.4%'], v(0.03), Math.max(0.2, cvr - 0.6)),
    ];
    recs.push(item('funnel_step', 'fix', 'funnel_step:mobile:completed_checkout', 'Fix the last checkout step on phones', 'Cart & checkout', 'Device · Mobile · checkout to order',
      ['On phones 64 of 100 go from checkout to order. On computers it is 73.', 'Place an order on a phone and note every step that slows you down'], v(0.02), 9));
    recs.push(item('search_clicks', 'fix', 'search_clicks:terms', 'Show better results for 3 popular searches', 'Search', 'Store search',
      ['Few people click the results of "round tablecloth", "runner" and 1 more.', 'Search each word on the store and put the best products first'], v(0.05), 0.4));
    if (brand === 'ridhi') {
      const leaky = productInsights(db, brand, plan(db, brand, {}, 28, false)).groups?.fix_first ?? [];
      for (const f of leaky.slice(0, 5).filter((x) => x.left_on_table >= 50)) {
        const peers = f.compared_with.toLowerCase();
        const line = `${f.views.toLocaleString('en-US')} views, ${f.conversion_rate.toFixed(1)} of 100 buy. Similar products: ${f.category_rate.toFixed(1)} of 100.`;
        recs.push({ key: `product_leaky:${f.product_id}`, kind: 'product_leaky', action: 'fix', effort: 'Medium', area: 'Products', segment: `Product · ${f.name}`,
          title: `Fix the ${f.name} page`,
          explanation: line, evidence: line, evidence_list: [line, `Added to cart on ${f.add_to_cart_rate}% of views`, 'Check the photos, price, reviews, delivery promise and stock on this page'],
          priority: 'High', suggested_action: 'Check the photos, price, reviews, delivery promise and stock on this page', affected_metric: 'Products', impact: f.left_on_table,
          impact_formula: `${f.views.toLocaleString('en-US')} views × ${(f.category_rate - f.conversion_rate).toFixed(2)} pts conversion gap × $${Math.round(f.price)} price` });
      }
    }
    recs.sort((a, b) => b.impact - a.impact);
    recs.push({ key: 'product_gap:quilt', kind: 'check', action: 'fix', effort: 'Low', area: 'Products', segment: "Alarm · no 'quilt' order for 14h", title: "Orders for 'quilt' products have stalled",
      explanation: 'No order with a quilt product in the last 14 hours (alarm at 12h).', evidence: 'Last such order: #RBP1042, 14h ago', evidence_list: ['Last such order: #RBP1042, 14h ago', 'Check availability, pricing and ads pointed at these products.'],
      priority: 'High', suggested_action: 'Check availability, pricing and ads pointed at these products.', affected_metric: 'quilt orders', impact: null, impact_formula: '' });
    // Ads x landing pages (ads_landing.items): the demo's quilts page takes most of the Meta spend.
    for (const r of demoAdsPages(db, brand).filter((x) => x.verdict === 'fix_page' && x.impact)) {
      // A page with its own landing fix gets the ad figures added to it, not a second item (ads_landing.merge).
      const own = recs.find((x) => x.key === `landing_fix:${r.path}`);
      if (own) {
        own.evidence_list = [...own.evidence_list, `$${Math.round(r.spend).toLocaleString('en-US')} Meta spend, ${r.ad_visits.toLocaleString('en-US')} ad visits to ${r.path}`];
        own.steps = [...(own.steps ?? [own.suggested_action]), ...(r.better_page ? [`Or point the ads here to ${r.better_page} for now (converts ${r.better_page_cvr}%).`] : [])];
        own.segment = `${own.segment} · paid by Meta ads`;
        continue;
      }
      recs.push({ key: `ads_page_fix:${r.path}`, kind: 'ads_page_fix', action: 'fix', effort: 'Medium', area: 'Ads x landing pages', segment: `Ads landing page · ${r.path}`,
        title: `Ads pay for ${r.path}, but it converts ${r.conversion_rate.toFixed(2)}% vs ${cvr.toFixed(2)}% store`,
        diagnosis: `Paid traffic lands on a page that converts well below the store: ${r.visits.toLocaleString('en-US')} visits, bounce ${r.bounce_rate}%.`,
        steps: [`Open ${r.path} on a phone as an ad visitor would and check what they see.`, `Make the page match the ads: same product, same offer, same words.`, ...(r.better_page ? [`Or point these ads to ${r.better_page} for now (converts ${r.better_page_cvr}%).`] : [])],
        evidence: `$${Math.round(r.spend).toLocaleString('en-US')} Meta spend, ${r.ad_visits.toLocaleString('en-US')} ad visits to ${r.path}`, evidence_list: [`$${Math.round(r.spend).toLocaleString('en-US')} Meta spend, ${r.ad_visits.toLocaleString('en-US')} ad visits to ${r.path}`],
        explanation: '', priority: 'High', suggested_action: 'Make the page match the ads', affected_metric: 'Ads x landing pages', impact: r.impact, impact_formula: r.impact_formula,
        measure: { metric: 'Conversion rate on this page', baseline: `${r.conversion_rate.toFixed(2)}%`, goal: `${cvr.toFixed(2)}%`, check_after_days: 14 }, experiment_metric: 'conversion_rate', page_path: r.path });
    }
    recs.push(...demoPlaybook(aov, cvr));
    // Honest money, proof and one card per problem, in short (priority.py): half the gap, nothing for "send more traffic", quilt pages in one card.
    for (const r of recs) {
      const sells = r.action === 'promote';
      Object.assign(r, sells ? { impact: null, impact_formula: '' } : r.impact ? { impact: round(r.impact / 2), impact_formula: `${r.impact_formula} × half, as a fix rarely closes the whole gap` } : {});
      r.proof = r.impact ? (r.impact >= 1000 ? 'strong' : r.impact >= 100 ? 'some' : 'weak') : null;
      r.part_of = r.kind === 'product_leaky' && /quilt/i.test(r.title) ? 'landing_fix:/collections/quilts' : null;
      r.top = r.impact >= 100 && !r.part_of;
      const page = r.page_path || (/^(landing|ads_page)_/.test(r.key) ? r.key.split(':')[1] : '');
      r.place = page === '/' ? 'home' : page.includes('/products/') || /^product_/.test(r.key) ? 'product' : page.startsWith('/collections') ? 'category' : /^playbook:(review_|delivery|install|giftable)/.test(r.key) ? 'product' : r.key === 'playbook:gift_threshold' ? 'checkout' : { funnel_step: 'checkout', search_clicks: 'search' }[r.kind] ?? 'store';
    }
    recs.sort((a, b) => !!a.part_of - !!b.part_of || (a.kind === 'playbook') - (b.kind === 'playbook') || b.top - a.top || (a.impact === null) - (b.impact === null) || (b.impact ?? 0) - (a.impact ?? 0));
    const status = db.cro.recStatus[store] ?? {};
    const owners = ownersOf(db, store);
    const yesterday = dayAgo(1);
    const out = recs.map((r, i) => {
      const st = status[r.key] ?? 'open';
      const o = owners[r.key] ?? {};
      const task = db.cro.tasks[store]?.[r.key];
      return { ...r, rank: i + 1, status: st, status_updated_at: null, owner: o.owner ?? null, due_date: o.due_date ?? null,
        overdue: !!o.due_date && ['open', 'in_progress'].includes(st) && o.due_date <= yesterday, task: task ? taskView(task, brand) : null };
    });
    return { brand, window: { from: c[0]?.date, to: c.at(-1)?.date, base_from: null, base_to: null }, store_conversion_rate: cvr, sessions, aov, orders: sum(c, 'orders'),
      recommendations: out, statuses_available: true, status_error: null, owners_available: true, skipped: [], order_data: orderData,
      tasks_available: true, tasks_error: null, people: db.cro.team };
  }],
  // Team tasks (cro/service.py team_board / assign_task / set_task_status / set_team): same shapes, kept in db.cro.tasks.
  ['GET', '/cro/tasks', ({ query, db }) => {
    const brands = query.brand === 'all' ? ['ridhi', 'cpc'] : [storeOf(query).brand];
    const tasks = brands.flatMap((b) => Object.values(db.cro.tasks[STORE[b]] ?? {}).map((t) => taskView(t, b)));
    const open = tasks.filter((t) => t.status !== 'done').sort((a, b) => (a.due_date ?? '9999').localeCompare(b.due_date ?? '9999'));
    const done = tasks.filter((t) => t.status === 'done').sort((a, b) => b.done_on.localeCompare(a.done_on));
    return { brand: query.brand, tasks: [...open, ...done], people: db.cro.team, roles: Object.entries(TASK_ROLES).map(([key, label]) => ({ key, label })),
      statuses: [{ key: 'todo', label: 'To do' }, { key: 'doing', label: 'Doing' }, { key: 'done', label: 'Done' }],
      today: Object.fromEntries(brands.map((b) => [b, dayAgo(0)])), available: true, error: null };
  }],
  ['POST', '/cro/tasks', ({ query, body, db }) => {
    const { brand, store } = storeOf(query);
    if (!TASK_ROLES[body.role]) throw new DemoError(400, `Choose a role: ${Object.values(TASK_ROLES).join(', ')}.`, 'bad_request');
    const card = routes.find((r) => r[1] === '/cro/recommendations')[2]({ query, db }).recommendations.find((r) => r.key === body.key);
    const mine = db.cro.tasks[store];
    const created = !mine[body.key];
    if (created && !card) throw new DemoError(400, `'${body.key}' is no longer on the Action plan.`, 'bad_request');
    if (created) mine[body.key] = { source_key: body.key, title: card.title, page_path: card.page_path || (card.key.startsWith('landing_') ? card.key.split(':').slice(1).join(':') : null),
      evidence: card.evidence ?? null, suggested_fix: (card.steps ?? [card.suggested_action]).filter(Boolean).join('\n') || null,
      money_at_stake_cents: card.impact === null ? null : Math.round(card.impact * 100), status: 'todo', done_on: null, change_log_id: null, experiment_id: null };
    Object.assign(mine[body.key], { role: body.role, person: body.person || null, due_date: body.due_date || null });
    return { ...taskView(mine[body.key], brand), created };
  }],
  ['POST', '/cro/tasks/status', ({ query, body, db }) => {
    const { brand, store } = storeOf(query);
    const t = db.cro.tasks[store][body.key];
    if (!t) throw new DemoError(400, `No team task for '${body.key}': assign the card first.`, 'bad_request');
    if (!['todo', 'doing', 'done'].includes(body.status)) throw new DemoError(400, 'The status must be one of: To do, Doing, Done.', 'bad_request');
    const cardStatus = { todo: 'open', doing: 'in_progress', done: 'done' }[body.status];
    if (body.status !== 'done') {
      Object.assign(t, { status: body.status, done_on: null });
      db.cro.recStatus[store] = { ...(db.cro.recStatus[store] ?? {}), [body.key]: cardStatus };
      return { ...taskView(t, brand), warnings: [] };
    }
    if (t.status !== 'done') {
      Object.assign(t, { status: 'done', done_on: dayAgo(0) });
      const res = routes.find((r) => r[1] === '/cro/recommendations/status' && r[0] === 'POST')[2]({ query, db,
        body: { key: body.key, status: 'done', track: { metric: 'conversion_rate', page_path: t.page_path, title: t.title, hypothesis: t.evidence, days: 14 } } });
      t.experiment_id = t.experiment_id ?? res.tracking?.experiment_id ?? null;
    }
    if (!t.change_log_id) {
      const id = nextId() + 3000;
      db.cro.changes.unshift({ id, store, entry_date: t.done_on, change: `Fixed: ${t.title} (${TASK_ROLES[t.role]}${t.person ? `, ${t.person}` : ''})`.slice(0, 1000),
        area: { developer: 'theme', graphic_designer: 'theme', pricing: 'price' }[t.role] ?? 'other', owner: t.person ?? TASK_ROLES[t.role], created_by: 'demo', created_at: new Date().toISOString() });
      t.change_log_id = String(id);
    }
    return { ...taskView(t, brand), warnings: [] };
  }],
  ['PUT', '/cro/team', ({ body, db }) => {
    const people = Array.isArray(body.people) ? body.people : [];
    const names = people.map((p) => String(p.name || '').trim());
    if (names.some((n) => !n || n.length > 100)) throw new DemoError(400, 'Each person needs a name of 1 to 100 characters.', 'bad_request');
    db.cro.team = [...people.map((p) => ({ name: p.name.trim(), roles: p.roles ?? [], active: true })),
      ...db.cro.team.filter((p) => !names.includes(p.name)).map((p) => ({ ...p, active: false }))];
    return { people: db.cro.team };
  }],
  ['POST', '/cro/recommendations/status', ({ query, body, db }) => {
    const { store } = storeOf(query);
    if (!body.key || !['open', 'in_progress', 'done', 'ignored'].includes(body.status)) throw new DemoError(400, 'status must be one of: open, in_progress, done, ignored.', 'bad_request');
    const note = String(body.note ?? '').trim();
    if (body.status === 'ignored' && ['no_orders', 'payments_failed'].includes(body.key)) throw new DemoError(400, 'A payment alert cannot be ignored. It goes away by itself when payments are fine.', 'bad_request');
    if (body.reason === 'other' && !note) throw new DemoError(400, 'Write a short note that says why.', 'bad_request');
    if (!body.key.startsWith('claude:')) db.cro.recStatus[store] = { ...(db.cro.recStatus[store] ?? {}), [body.key]: body.status };
    // The History (modules/cro/set_aside.py): one line per card, newest first.
    const ignored = body.status === 'ignored';
    const line = ignored || body.status === 'done' ? { key: body.key, title: body.title || body.key, status: body.status, reason: ignored ? IGNORE_REASONS.find((r) => r.key === body.reason)?.label ?? '' : '',
      note: ignored ? note : '', by: 'demo', on: dayAgo(0), back_on: ignored && body.reason === 'not_now' ? dayAgo(-30) : null } : null;
    db.cro.aside = { ...(db.cro.aside ?? {}), [store]: [...(line ? [line] : []), ...(db.cro.aside?.[store] ?? []).filter((r) => r.key !== body.key)] };
    // Marking one done follows its result as an experiment that starts today (service._track_done).
    let tracking = null;
    if (body.status === 'done' && body.track && typeof body.track === 'object') {
      const known = db.cro.experiments.find((e) => e.store === store && e.rec_key === body.key);
      if (known) tracking = { state: 'already_tracked', experiment_id: known.id };
      else {
        const t = body.track;
        const days = Math.max(7, Math.min(60, Number(t.days) || 14));
        const page = String(t.page_path || '').trim();
        const title = String(t.title || '').trim() || body.key;
        const row = { id: nextId() + 2000, store, name: `Fix: ${title}`.slice(0, 200), hypothesis: `Marked done today. ${t.hypothesis || title}`.slice(0, 2000),
          metric: EXP_METRICS[t.metric] ? t.metric : 'conversion_rate', page_path: page.startsWith('/') ? page : null, start_date: dayAgo(0), end_date: dayAgo(1 - days),
          owner: null, rec_key: body.key, created_by: 'demo', created_at: new Date().toISOString() };
        if (row.metric === 'aov') row.page_path = null;
        db.cro.experiments.push(row);
        tracking = { state: 'tracking', experiment_id: row.id, until: row.end_date };
      }
    }
    return { key: body.key, status: body.status, tracking, history: line };
  }],
  ['POST', '/cro/recommendations/owner', ({ query, body, db }) => {
    const { store } = storeOf(query);
    const key = String(body.key || '').trim();
    if (!key) throw new DemoError(400, "Give the recommendation's key.", 'bad_request');
    const owner = String(body.owner || '').trim() || null;
    if (owner && owner.length > 200) throw new DemoError(400, 'Keep the owner to 200 characters.', 'bad_request');
    const due = String(body.due_date || '').slice(0, 10) || null;
    if (due && !/^\d{4}-\d{2}-\d{2}$/.test(due)) throw new DemoError(400, 'The due date must be YYYY-MM-DD.', 'bad_request');
    ownersOf(db, store)[key] = { owner, due_date: due };
    return { key, owner, due_date: due };
  }],
  ['GET', '/cro/ads-landing', ({ query, db }) => {
    const { brand } = storeOf(query);
    const c = complete(db, brand).slice(-28);
    const pages = demoAdsPages(db, brand);
    return { brand, window: { from: c[0]?.date, to: c.at(-1)?.date }, available: true, reason: null, store_conversion_rate: rate(sum(c, 'done'), sum(c, 'sessions')),
      aov: round(sum(c, 'subtotal') / Math.max(1, sum(c, 'orders'))), pages, total_spend: round(pages.reduce((a, p) => a + p.spend, 0)), unlinked_spend: 120,
      flagged_spend: round(pages.filter((p) => p.verdict === 'fix_page').reduce((a, p) => a + p.spend, 0)) };
  }],
  ['GET', '/cro/brief', ({ query, db }) => {
    // Same sections as brief.compose: yesterday, what needs a look, three actions, fixes measured in the last week.
    const { brand, store } = storeOf(query);
    const days = complete(db, brand);
    const y = days.at(-1);
    const sameDay = [7, 14, 21, 28].map((n) => days.at(-1 - n)).filter(Boolean);
    const yCvr = rate(y.done, y.sessions);
    const base = round(sameDay.reduce((a, d) => a + rate(d.done, d.sessions), 0) / Math.max(1, sameDay.length));
    const drop = base ? round(((base - yCvr) / base) * 100, 0) : null;
    const wd = new Date(`${y.date}T12:00:00Z`).toLocaleDateString('en-US', { weekday: 'long', timeZone: 'UTC' });
    const headline = `Yesterday: ${y.sessions.toLocaleString('en-US')} visits, conversion ${yCvr.toFixed(2)}%${drop !== null ? ` (usual ${wd}: ${base.toFixed(2)}%)` : ''}, ${y.orders} orders, $${Math.round(y.subtotal).toLocaleString('en-US')} sales.`;
    const recs = routes.find((r) => r[1] === '/cro/recommendations')[2]({ query, db }).recommendations;
    const late = recs.filter((r) => r.overdue);
    const look = [...db.cro.alerts.filter((a) => a.store === store && !a.resolved_at).slice(0, 3).map((a) => a.message),
      ...(late.length ? [`${late.length} action${late.length > 1 ? 's are' : ' is'} overdue: ${late.slice(0, 3).map((r) => `${r.title.slice(0, 70)} (${r.owner || 'no owner'}, due ${r.due_date})`).join('; ')}`] : [])];
    const todo = recs.filter((r) => ['open', 'in_progress'].includes(r.status) && !r.part_of && r.kind !== 'playbook').slice(0, 3);
    const lines = [`*${brand === 'ridhi' ? 'Ridhi Block Print' : 'CPC'} · CRO brief · demo*`, '', '*Yesterday*', headline.replace('Yesterday: ', ''), ''];
    if (look.length) lines.push('*Needs a look*', ...look.map((x) => `• ${x}`), '');
    if (todo.length) lines.push('*Do today*', ...todo.map((r, i) => `${i + 1}. ${r.title}${r.impact ? ` · ≈ $${Math.round(r.impact).toLocaleString('en-US')}` : ''} · ${r.owner || 'no owner yet'}`), '');
    const text = lines.join('\n').trim();
    return { brand, date: dayAgo(0), subject: `CRO brief${look.length ? ' · needs a look' : ''}`, headline, needs_a_look: look,
      checkout: { flag: false }, do_today: todo.map((r) => ({ key: r.key, title: r.title, impact: r.impact, owner: r.owner, due_date: r.due_date })), text, skipped: [] };
  }],
  ['GET', '/cro/experiments', ({ query, db }) => {
    const { brand, store } = storeOf(query);
    const items = db.cro.experiments.filter((e) => e.store === store).sort((a, b) => b.start_date.localeCompare(a.start_date)).map((e) => withResult(db, brand, e));
    const finished = items.filter((e) => e.result.state === 'finished');
    const won = finished.filter((e) => ['win', 'better'].includes(e.result.verdict)).length;
    // What the conversion wins earned (experiments.won_value): visits during × rise in points × average order of the last 28 days.
    const c28 = complete(db, brand).slice(-28);
    const aov = round(sum(c28, 'subtotal') / Math.max(1, sum(c28, 'orders')));
    const wins = items.filter((e) => e.metric === 'conversion_rate' && ['win', 'win_so_far'].includes(e.result.verdict) && e.result.change > 0 && e.result.during_n);
    const extra = wins.reduce((a, e) => a + (e.result.during_n * e.result.change) / 100, 0);
    return { brand, experiments: items, change_log: db.cro.changes.filter((c) => c.store === store), metrics: Object.entries(EXP_METRICS).map(([key, v]) => ({ key, ...v })),
      summary: { total: items.length, planned: items.filter((e) => e.result.state === 'planned').length, running: items.filter((e) => e.result.state === 'running').length,
        finished: finished.length, won, win_rate: finished.length ? Math.round((won / finished.length) * 100) : null,
        won_value: { count: wins.length, orders: round(extra, 1), value: wins.length && aov ? round(extra * aov) : null, aov } } };
  }],
  ['POST', '/cro/experiments', ({ query, body, db }) => {
    const { brand, store } = storeOf(query);
    const row = { id: nextId() + 2000, store, ...cleanExperiment(body), created_by: 'demo', created_at: new Date().toISOString() };
    db.cro.experiments.push(row);
    return withResult(db, brand, row);
  }],
  ['PATCH', '/cro/experiments/:id', ({ params, query, body, db }) => {
    const { brand, store } = storeOf(query);
    const row = db.cro.experiments.find((e) => String(e.id) === params.id && e.store === store);
    if (!row) throw new DemoError(400, 'No such experiment for this store.', 'bad_request');
    Object.assign(row, cleanExperiment(body));
    return withResult(db, brand, row);
  }],
  ['DELETE', '/cro/experiments/:id', ({ params, query, db }) => {
    const { store } = storeOf(query);
    const i = db.cro.experiments.findIndex((e) => String(e.id) === params.id && e.store === store);
    if (i < 0) throw new DemoError(404, 'No such experiment for this store.', 'not_found');
    db.cro.experiments.splice(i, 1);
    return { deleted: Number(params.id) };
  }],
  // The monthly revenue goal (modules/cro/goals.py).
  ['GET', '/cro/goal', ({ query, db }) => ({ brand: storeOf(query).brand, monthly_revenue: db.cro.goals?.[storeOf(query).brand] ?? 0, updated_at: null })],
  // What to do now (modules/cro/decisions.py), as the server writes it: a sure one and one to look at first.
  ['GET', '/cro/decisions', ({ query, db }) => decisionsDemo(db, storeOf(query).brand)],
  ['GET', '/cro/action-history', ({ query, db }) => ({ brand: storeOf(query).brand, rows: db.cro.aside?.[storeOf(query).store] ?? [] })],
  ['GET', '/cro/goal-pace', ({ query, db }) => goalPaceDemo(db, storeOf(query).brand)],
  // The journey's Impressions step, with Google 3 days late.
  ['GET', '/cro/journey-seen', ({ query, db }) => journeySeenDemo(db, storeOf(query).brand, query)],
  ['PUT', '/cro/goal', ({ query, body, db }) => {
    const { brand } = storeOf(query);
    const v = Number(body.monthly_revenue);
    if (!Number.isFinite(v) || v < 0) throw new DemoError(400, 'monthly_revenue must be a number.', 'bad_request');
    db.cro.goals = { ...(db.cro.goals ?? {}), [brand]: v };
    return { brand, monthly_revenue: v, updated_at: hoursAgo(0) };
  }],
  // Claude's action plan (modules/cro/ai_advice.py). The demo never calls Claude: a fixed, fictional plan is shown.
  ['GET', '/cro/ai-advice', ({ query, db }) => adviceState(db, storeOf(query).brand)],
  ['POST', '/cro/ai-advice', ({ query, db }) => {
    const { brand } = storeOf(query);
    db.cro.advice = { ...(db.cro.advice ?? {}), [brand]: hoursAgo(0) };
    return adviceState(db, brand);
  }],
  ['GET', '/cro/benchmarks', () => ({ benchmarks: BENCHMARKS })],
  ['GET', '/cro/alarms', ({ query, db }) => {
    const { brand, store } = storeOf(query);
    const rules = rulesOf(db, store).map((r) => {
      const mine = db.cro.alerts.filter((a) => a.rule_id === r.id).sort((a, b) => (a.triggered_at < b.triggered_at ? 1 : -1));
      return { ...r, open_alert: mine.find((a) => !a.resolved_at) ?? null, last_triggered_at: mine[0]?.triggered_at ?? null };
    });
    return { brand, alarms_enabled: db.cro.enabled[store], rules };
  }],
  ['POST', '/cro/alarms', ({ query, body, db }) => {
    const { store } = storeOf(query);
    if (!['cvr_drop', 'no_product_orders'].includes(body.kind)) throw new DemoError(400, 'kind must be cvr_drop or no_product_orders.', 'bad_request');
    checkKeyword(body.kind, body);
    const kw = body.kind === 'no_product_orders' ? String(body.product_keyword).trim() : null;
    if (rulesOf(db, store).some((r) => r.kind === body.kind && (r.product_keyword || '').toLowerCase() === (kw || '').toLowerCase())) throw new DemoError(409, 'Another run is already in progress, or the row already exists.', 'conflict');
    const rule = { id: nextId() + 100, store, kind: body.kind, title: String(body.title || '').trim() || 'New alarm', threshold: checkThreshold(body.kind, body.threshold),
      product_keyword: kw, is_active: body.is_active !== false, last_checked_at: null };
    db.cro.rules.push(rule);
    return rule;
  }],
  ['PATCH', '/cro/alarms/:id', ({ params, query, body, db }) => {
    const { store } = storeOf(query);
    const rule = rulesOf(db, store).find((r) => String(r.id) === params.id);
    if (!rule) throw new DemoError(404, 'No such alarm rule for this store.', 'not_found');
    if ('is_active' in body) rule.is_active = !!body.is_active;
    if ('threshold' in body) rule.threshold = checkThreshold(rule.kind, body.threshold);
    if ('title' in body) rule.title = String(body.title).trim() || rule.title;
    if ('product_keyword' in body) { checkKeyword(rule.kind, body); rule.product_keyword = String(body.product_keyword).trim(); }
    return rule;
  }],
  ['GET', '/cro/alerts', ({ query, db }) => {
    const { brand, store } = storeOf(query);
    const titles = Object.fromEntries(db.cro.rules.map((r) => [r.id, r.title]));
    return { brand, alerts: db.cro.alerts.filter((a) => a.store === store).map((a) => ({ ...a, details: {}, rule: titles[a.rule_id] })) };
  }],
  ['GET', '/cro/settings', ({ query, db }) => {
    const { brand, store } = storeOf(query);
    return { brand, store, timezone: TZ[brand], alarms_enabled: db.cro.enabled[store], shopify_configured: true,
      sync: { store, cursor: hoursAgo(0.1), last_status: 'ok', last_run_at: hoursAgo(0.1) }, order_data: orderData,
      free_shipping_threshold: db.cro.freeShipping[store] ?? null, email_alerts: false };
  }],
  ['PATCH', '/cro/settings', ({ query, body, db }) => {
    const { brand, store } = storeOf(query);
    if (!('alarms_enabled' in body) && !('free_shipping_threshold' in body)) throw new DemoError(400, 'Send alarms_enabled and/or free_shipping_threshold.', 'bad_request');
    if ('alarms_enabled' in body) {
      if (typeof body.alarms_enabled !== 'boolean') throw new DemoError(400, 'alarms_enabled must be true or false.', 'bad_request');
      db.cro.enabled[store] = body.alarms_enabled;
    }
    if ('free_shipping_threshold' in body) {
      const v = body.free_shipping_threshold === null || body.free_shipping_threshold === '' ? null : Number(body.free_shipping_threshold);
      if (v !== null && !(v > 0 && v < 100000)) throw new DemoError(400, 'The free-shipping amount must be above 0 and below 100,000.', 'bad_request');
      db.cro.freeShipping[store] = v;
    }
    return { brand, store, alarms_enabled: db.cro.enabled[store], email_alerts: false, free_shipping_threshold: db.cro.freeShipping[store] ?? null };
  }],
  ['POST', '/cro/sync', ({ query }) => {
    const { store } = storeOf(query);
    return { store, state: 'ok', mode: 'changes', orders_read: 0, orders_written: 0, alarms: { store, state: 'checked', rules: {} } };
  }],
  ['GET', '/cro/status', () => ({ last_run: { at: hoursAgo(0.1), stores: {} } })],
  ['GET', '/cro/change-log', ({ query, db }) => {
    const { brand, store } = storeOf(query);
    const since = dayAgo(Math.max(1, Math.min(730, Number(query.days) || 90)));
    const entries = db.cro.changes.filter((e) => e.store === store && e.entry_date >= since).sort((a, b) => (a.entry_date < b.entry_date ? 1 : -1));
    return { brand, areas: ['theme', 'app', 'price', 'promo', 'ad', 'other'], entries };
  }],
  ['POST', '/cro/change-log', ({ query, body, db }) => {
    const { store } = storeOf(query);
    let change = String(body.change || '').trim();
    if (!change || change.length > 1000) throw new DemoError(400, 'Describe the change in 1 to 1000 characters.', 'bad_request');
    if (body.page) change = `[${String(body.page).toLowerCase()}] ${change}`;  // Page clicks: the page leads the line
    const entry = { id: nextId() + 1000, store, entry_date: body.entry_date || dayAgo(0), change,
      area: ['theme', 'app', 'price', 'promo', 'ad', 'other'].includes(body.area) ? body.area : 'other',
      owner: String(body.owner || '').trim() || null, created_by: 'demo', created_at: new Date().toISOString() };
    db.cro.changes.push(entry);
    return entry;
  }],
  ['DELETE', '/cro/change-log/:id', ({ params, query, db }) => {
    const { store } = storeOf(query);
    const i = db.cro.changes.findIndex((e) => String(e.id) === params.id && e.store === store);
    if (i < 0) throw new DemoError(404, 'No such change-log entry for this store.', 'not_found');
    db.cro.changes.splice(i, 1);
    return { deleted: Number(params.id) };
  }],
  // Store notes for Claude (modules/cro/ai_advice.py notes / set_notes).
  ['GET', '/cro/store-notes', ({ query, db }) => notesOf(db, storeOf(query).brand)],
  ['PUT', '/cro/store-notes', ({ query, body, db }) => {
    const { brand } = storeOf(query);
    const text = String(body.text ?? '').trim();
    if (text.length > 3000) throw new DemoError(400, 'Keep the notes to 3,000 characters or fewer.', 'bad_request');
    db.cro.notes = { ...(db.cro.notes ?? {}), [brand]: { text, updated_at: new Date().toISOString(), updated_by: 'demo' } };
    return notesOf(db, brand);
  }],
  // Landing pages week / month compare, funnel by page, date-wise and one page's deep dive (modules/cro/landing_detail.py).
  ['GET', '/cro/landing-compare', ({ query, db }) => {
    const { brand } = storeOf(query);
    const mode = lpMode(query);
    const { cur, base } = lpWindows(db, brand, mode);
    const pages = DEMO_PAGES.map((pg) => {
      const d = lpDaily(db, brand, pg);
      const now = lpTotal(lpIn(d, cur)), before = lpTotal(lpIn(d, base));
      return { path: pg[0], page_type: pg[1], now, before, change: lpChange(now, before), low_data: now.sessions < 100 || before.sessions < 100 };
    }).sort((a, b) => b.now.sessions - a.now.sessions);
    return { brand, mode, current: lpSpan(cur), previous: lpSpan(base), min_sessions: 100, revenue_available: true, pages, errors: {} };
  }],
  ['GET', '/cro/landing-funnel', ({ query, db }) => {
    const { brand } = storeOf(query);
    const mode = lpMode(query);
    const { cur, base } = lpWindows(db, brand, mode);
    const pages = DEMO_PAGES.map((pg) => {
      const d = lpDaily(db, brand, pg);
      const now = lpFunnel(lpTotal(lpIn(d, cur)), pg), before = lpFunnel(lpTotal(lpIn(d, base)), pg);
      const step_change_pts = Object.fromEntries(now.steps.map((s, i) => [s.key, s.pct_of_sessions === null || before.steps[i].pct_of_sessions === null ? null : round(s.pct_of_sessions - before.steps[i].pct_of_sessions)]));
      return { path: pg[0], page_type: pg[1], now, before, sessions_change: now.sessions - before.sessions,
        sessions_change_pct: before.sessions ? round(((now.sessions - before.sessions) / before.sessions) * 100, 1) : null, step_change_pts, low_data: now.sessions < 100 || before.sessions < 100 };
    }).sort((a, b) => b.now.sessions - a.now.sessions);
    return { brand, mode, current: lpSpan(cur), previous: lpSpan(base), min_sessions: 100, pages, errors: {} };
  }],
  ['GET', '/cro/landing-daily', ({ query, db }) => {
    const { brand } = storeOf(query);
    const n = Math.max(7, Math.min(60, Number(query.days) || 60));
    const choices = DEMO_PAGES.map((pg) => ({ path: pg[0], page_type: pg[1], sessions: lpTotal(lpDaily(db, brand, pg).slice(-30)).sessions })).sort((a, b) => b.sessions - a.sessions);
    const asked = String(query.paths || '').split(',').map((p) => p.trim()).filter(Boolean);
    const chosen = (asked.length ? asked.filter((p) => DEMO_PAGES.some((pg) => pg[0] === p)) : choices.slice(0, 8).map((c) => c.path)).slice(0, 12);
    const pages = chosen.map((path) => {
      const pg = DEMO_PAGES.find((x) => x[0] === path);
      return { path, page_type: pg[1], rows: lpDaily(db, brand, pg).slice(-n) };
    });
    return { brand, from: pages[0]?.rows[0]?.date ?? null, to: pages[0]?.rows.at(-1)?.date ?? null, pages, choices, revenue_available: true, errors: {} };
  }],
  ['GET', '/cro/landing-page', ({ query, db }) => {
    const { brand } = storeOf(query);
    const pg = DEMO_PAGES.find((x) => x[0] === String(query.path || '').trim().toLowerCase());
    if (!pg) throw new DemoError(400, 'Give a landing page path like /collections/quilts.', 'bad_request');
    const daily = lpDaily(db, brand, pg);
    const blocks = {};
    const segs = {};
    const funnel = {};
    for (const mode of ['week', 'month']) {
      const { cur, base } = lpWindows(db, brand, mode);
      const now = lpTotal(lpIn(daily, cur)), before = lpTotal(lpIn(daily, base));
      blocks[mode] = { current: lpSpan(cur), previous: lpSpan(base), now, before, change: lpChange(now, before) };
      segs[`sources_${mode}`] = lpSegments(now, before, [['social', 0.66, 1.1], ['direct', 0.18, 0.8], ['search', 0.1, 1.3], ['email', 0.04, 1.8], ['unknown', 0.02, 0.5]], mode === 'week' ? 50 : 100);
      segs[`devices_${mode}`] = lpSegments(now, before, [['mobile', 0.84, 0.95], ['desktop', 0.11, 1.3], ['tablet', 0.05, 1.0]], mode === 'week' ? 50 : 100);
      const dev = (t, label, share, lift) => ({ label, ...lpFunnel({ ...t, sessions: Math.round(t.sessions * share), added_to_cart_rate: t.added_to_cart_rate * lift, orders: Math.round(t.orders * share * lift) }, pg) });
      const split = (t) => ({ all: lpFunnel(t, pg), devices: [dev(t, 'Mobile', 0.84, 0.95), dev(t, 'Desktop', 0.11, 1.3), dev(t, 'Tablet', 0.05, 1.0)] });
      funnel[mode] = { now: split(now), before: split(before) };
    }
    return { brand, path: pg[0], days: daily.length, week: blocks.week, month: blocks.month, daily, ...segs, funnel,
      what_changed: lpWhatChanged(blocks.week, blocks.month, segs.sources_week), revenue_available: true, errors: {} };
  }],
  ['GET', '/cro/drop-points', ({ query, db }) => dropPoints(db, query)],
  ['GET', '/cro/drop-points/why', ({ query, db }) => dropPointWhy(db, query)],
];

/* ------------------------------------------------------------------ store notes and landing pages (demo) */
function notesOf(db, brand) {
  const n = db.cro.notes?.[brand];
  return { brand, text: n?.text ?? '', updated_at: n?.updated_at ?? null, updated_by: n?.updated_by ?? null, max_length: 3000 };
}

/** The demo's landing pages: [path, page type, share of the store's visits, bounce %, conversion %, top source]. */
const DEMO_PAGES = [['/collections/quilts', 'Collection', 0.34, 52, 0.9, 'social'], ['/', 'Homepage', 0.22, 38, 3.4, 'direct'], ['/collections/tablecloths', 'Collection', 0.14, 49, 1.6, 'social'],
  ['/products/demo-indigo-quilt', 'Product', 0.08, 44, 2.8, 'search'], ['/collections/sale', 'Collection', 0.06, 61, 1.1, 'email'], ['/blogs/news/care-guide', 'Article', 0.03, 78, 0.3, 'search'],
  ['/pages/about', 'Page', 0.004, 70, 0.4, 'direct']];
const lpMode = (query) => (query.mode === 'month' ? 'month' : 'week');
const lpSeed = (s) => [...s].reduce((a, c) => (Math.imul(a, 31) + c.charCodeAt(0)) >>> 0, 7);
/** The page's last 60 complete days, generated from the store's own days so totals stay in line with the other tabs. */
function lpDaily(db, brand, [path, , share, bounce, cvr]) {
  const r = rng(lpSeed(`${brand}${path}`));
  const aov = brand === 'ridhi' ? 104 : 92;
  return complete(db, brand).slice(-60).map((d) => {
    const s = Math.round(d.sessions * share * (0.85 + r() * 0.3));
    const orders = Math.round((s * cvr * (0.7 + r() * 0.6)) / 100);
    const revenue = round(orders * aov * (0.9 + r() * 0.2));
    return { date: d.date, sessions: s, bounce_rate: round(bounce * (0.92 + r() * 0.16)), added_to_cart_rate: round(cvr * 3.2 * (0.85 + r() * 0.3)),
      conversion_rate: s ? round((orders / s) * 100) : null, orders, revenue, revenue_per_session: s ? round(revenue / s) : null, aov: orders ? round(revenue / orders) : null };
  });
}
function lpWindows(db, brand, mode) {
  const days = complete(db, brand).slice(-60).map((d) => d.date);
  const n = mode === 'month' ? 30 : 7;
  return { cur: days.slice(-n), base: days.slice(-2 * n, -n) };
}
const lpIn = (daily, dates) => daily.filter((d) => dates.includes(d.date));
const lpSpan = (dates) => ({ from: dates[0], to: dates[dates.length - 1] });
function lpTotal(rows) {
  const s = sum(rows, 'sessions');
  const w = (k) => (s ? round(rows.reduce((a, r) => a + (r[k] || 0) * r.sessions, 0) / s) : null);
  const revenue = round(sum(rows, 'revenue'));
  const orders = sum(rows, 'orders');
  return { sessions: s, bounce_rate: w('bounce_rate'), added_to_cart_rate: w('added_to_cart_rate'), conversion_rate: w('conversion_rate'), orders, revenue,
    revenue_per_session: s ? round(revenue / s) : null, aov: orders ? round(revenue / orders) : null };
}
const lpPct = (a, b) => (a === null || !b ? null : round(((a - b) / Math.abs(b)) * 100, 1));
const lpPts = (a, b) => (a === null || b === null ? null : round(a - b));
const lpChange = (n, b) => ({ sessions: n.sessions - b.sessions, sessions_pct: lpPct(n.sessions, b.sessions), bounce_pts: lpPts(n.bounce_rate, b.bounce_rate),
  added_to_cart_pts: lpPts(n.added_to_cart_rate, b.added_to_cart_rate), conversion_pts: lpPts(n.conversion_rate, b.conversion_rate), orders: n.orders - b.orders,
  orders_pct: lpPct(n.orders, b.orders), revenue: round(n.revenue - b.revenue), revenue_pct: lpPct(n.revenue, b.revenue),
  revenue_per_session_pct: lpPct(n.revenue_per_session, b.revenue_per_session), aov_pct: lpPct(n.aov, b.aov) });
/** A page's funnel from its totals: product pages are a product view by definition; others about a third. */
function lpFunnel(t, pg) {
  const s = t.sessions;
  const viewed = Math.round(s * (pg[1] === 'Product' ? 1 : 0.35));
  const cart = Math.min(viewed, Math.round((s * (t.added_to_cart_rate || 0)) / 100));
  const done = Math.min(cart, t.orders);
  const checkout = Math.max(done, Math.round(cart * 0.45));
  const counts = [['viewed_product', viewed], ['added_to_cart', cart], ['reached_checkout', checkout], ['completed_checkout', done]];
  return { sessions: s, steps: counts.map(([key, count], i) => ({ key, count, pct_of_sessions: rate(count, s), step_pct: rate(count, i ? counts[i - 1][1] : s, 1) })),
    purchase_rate: rate(done, s), checkout_abandonment: rate(checkout - done, checkout, 1) };
}
/** A page's sources or devices: the page's totals split by fixed shares, conversion lifted per segment. */
function lpSegments(now, before, parts, least) {
  const one = (t, share, lift, k) => ({ sessions: Math.round(t.sessions * share * (k ? 0.97 : 1)), bounce_rate: round((t.bounce_rate || 0) / Math.sqrt(lift)),
    added_to_cart_rate: round((t.added_to_cart_rate || 0) * lift), conversion_rate: round((t.conversion_rate || 0) * lift) });
  return parts.map(([label, share, lift], k) => {
    const v = one(now, share, lift, 0), p = one(before, share, lift, k % 2);
    const low = v.sessions < least || p.sessions < least;
    return { label, ...v, share: round(share * 100, 1), previous_sessions: p.sessions, sessions_change: v.sessions - p.sessions, sessions_change_pct: lpPct(v.sessions, p.sessions),
      bounce_change_pts: low ? null : lpPts(v.bounce_rate, p.bounce_rate), added_to_cart_change_pts: low ? null : lpPts(v.added_to_cart_rate, p.added_to_cart_rate),
      conversion_change_pts: low ? null : lpPts(v.conversion_rate, p.conversion_rate), low_data: low };
  });
}
function lpWhatChanged(week, month, sources) {
  const out = [];
  const c = week.change;
  if (c.bounce_pts !== null && Math.abs(c.bounce_pts) >= 3) out.push({ text: `Bounce rate ${c.bounce_pts > 0 ? 'up' : 'down'} ${Math.abs(c.bounce_pts).toFixed(1)} pts week on week.`, tone: c.bounce_pts > 0 ? 'bad' : 'good' });
  if (c.conversion_pts !== null && Math.abs(c.conversion_pts) >= 0.3) out.push({ text: `Conversion ${c.conversion_pts > 0 ? 'up' : 'down'} ${Math.abs(c.conversion_pts).toFixed(2)} pts week on week.`, tone: c.conversion_pts > 0 ? 'good' : 'bad' });
  for (const [label, b] of [['WoW', week], ['MoM', month]]) {
    if (b.change.sessions_pct !== null && Math.abs(b.change.sessions_pct) >= 5) out.push({ text: `Sessions ${b.change.sessions_pct > 0 ? '+' : ''}${Math.round(b.change.sessions_pct)}% ${label} (${b.before.sessions.toLocaleString()} -> ${b.now.sessions.toLocaleString()}).`, tone: b.change.sessions_pct > 0 ? 'good' : 'bad' });
  }
  if (sources[0]) out.push({ text: `Biggest traffic source: ${sources[0].label} (${sources[0].share}% of visits). Demo figures.`, tone: 'info' });
  return out;
}

/* ------------------------------------------------------------------ Claude's action plan (demo) */
function adviceState(db, brand) {
  const top = [...db.cro.products[brand]].sort((a, b) => b.units30 * b.price - a.units30 * a.price)[0];
  const away = new Set((db.cro.aside?.[STORE[brand]] ?? []).map((r) => r.key));
  return {
    brand, configured: true, status: 'ready', fresh: true, day: dayAgo(0), generated_at: db.cro.advice?.[brand] ?? hoursAgo(2), by: 'demo',
    model: 'demo', not_available: [], error: null, estimate_usd: 0.3,
    budget: { todayUsd: 0.6, dailyLimitUsd: 3, remainingTodayUsd: 2.4, monthlyBudgetUsd: 90, monthUsd: 21.4, warning: null },
    advice: {
      summary: `Demo plan. Sales are steady against last month; most visitors leave between the cart and checkout. '${top.name}' carries the store, so its page is the best place to test first.`,
      actions: [
        { title: 'Show delivery cost and time before checkout', impact: 'High', effort: 'Low', area: 'checkout', metric: 'Checkout completion',
          why: 'About two thirds of shoppers who add to cart do not reach checkout. Surprise costs are the most common reason.',
          evidence: 'Demo figures: cart rate 7.1%, checkout rate 3.2% over the last 30 days.',
          steps: ['Add a delivery estimate under the Add to cart button', 'State the free-delivery threshold in the cart', 'Check the cart on a phone'] },
        { title: `Feature '${top.name}' on the home page and in ads`, impact: 'High', effort: 'Medium', area: 'merchandising', metric: 'Revenue',
          why: 'Your best seller earns the most per visit; more visitors on its page should mean more orders.',
          evidence: `Demo figures: ${top.units30} sold in 30 days, the highest of any product.`,
          steps: ['Move it into the first home-page banner', 'Point the best-performing ad at its page', 'Add 3 more lifestyle photos'] },
        { title: 'Win back mobile shoppers', impact: 'Medium', effort: 'Medium', area: 'product_page', metric: 'Mobile conversion',
          why: 'Phones bring most sessions but convert below desktop.',
          evidence: 'Demo figures: mobile converts at about half the desktop rate.',
          steps: ['Shorten the product description above the fold', 'Make the Add to cart button sticky on phones'] },
        { title: 'Ask happy customers for reviews', impact: 'Medium', effort: 'Low', area: 'trust', metric: 'Conversion rate',
          why: 'Reviews raise trust on product pages with few photos.', evidence: 'Demo figures: refunds stay under 3% of orders.',
          steps: ['Send a review request 10 days after delivery', 'Show the review count under each product title'] },
      ].map((a, i) => ({ ...a, key: `claude:demo-${i + 1}` })).filter((a) => !away.has(a.key)),
    },
  };
}

/* ------------------------------------------------------------------ drop points (demo) */
// The same answer shape as modules/cro/drop_funnel.py (8 Dec 2026). The step rule is a demo copy of the server's
// two-proportion test, so the demo marks steps the way the real page does. Figures are generated from the store's
// own days: one page (quilts on mobile, cart step) is made worse this week so the screen has a drop to show.
const DP_FLOW = ['visits', 'viewed_product', 'added_to_cart', 'reached_checkout', 'completed_checkout'];
const DP_DEVICES = { all: 1, mobile: 0.84, desktop: 0.11, tablet: 0.05 };
const DP_MIN = 30;
const DP_Z = 1.96;
const DP_ROWS = 15;
const dpAdd = (iso, n) => new Date(Date.parse(`${iso}T12:00:00Z`) + n * 864e5).toISOString().slice(0, 10);

function dpCounts(db, brand, [from, to], scale) {
  const days = complete(db, brand).filter((d) => d.date >= from && d.date <= to);
  const visits = Math.round(sum(days, 'sessions') * scale.share);
  const done = Math.round(sum(days, 'done') * scale.share * scale.buy);
  const checkout = Math.max(done, Math.round(sum(days, 'checkout') * scale.share * scale.buy));
  const cart = Math.max(checkout, Math.round(sum(days, 'cart') * scale.share * scale.cart));
  const viewed = Math.min(visits, Math.max(cart, Math.round(visits * scale.view)));
  return { visits, viewed_product: viewed, added_to_cart: cart, reached_checkout: checkout, completed_checkout: done };
}

function dpVerdict([n1, b1], [n0, b0]) {
  if (b1 < DP_MIN || b0 < DP_MIN) return 'too_little';
  const pooled = (Math.min(n1, b1) + Math.min(n0, b0)) / (b1 + b0);
  const spread = Math.sqrt(pooled * (1 - pooled) * (1 / b1 + 1 / b0));
  if (!spread) return 'usual';
  const z = (Math.min(n1, b1) / b1 - Math.min(n0, b0) / b0) / spread;
  return z <= -DP_Z ? 'worse' : z >= DP_Z ? 'better' : 'usual';
}

function dpCard([before, key], t, digits = 1) {
  const judged = (c) => (c && c[before] >= DP_MIN ? rate(c[key], c[before], digits) : null);
  const state = t.usual ? dpVerdict([t.now[key], t.now[before]], [t.usual[key], t.usual[before]]) : 'no_usual';
  const lost = t.usual && (state === 'worse' || state === 'better') ? Math.round((t.usual[key] / t.usual[before]) * t.now[before] - t.now[key]) : null;
  return { key, count: t.now[key], before: t.now[before], rate: rate(t.now[key], t.now[before], digits), usual_rate: judged(t.usual),
    last_year_rate: judged(t.last_year), state, lost };
}

const DP_AOV_CENTS = 7400;
const DP_CLARITY_NOTE = 'Clarity has 2 of the 21 days of its own figures it needs to vote, so until it does a page is a drop point only when Shopify and GA4 both say it is worse.';
const DP_UNCLEAR = { key: 'unclear', cause: 'Unclear', look_at: "The page's recordings in Clarity for this device" };
const DP_SLOW = { key: 'slow_on_phones', cause: 'The page is too slow on phones', look_at: "The page's mobile LCP and INP against Google's limits" };

/** The Why of one demo page (shapes of cro/drop_cards.py judge): Shopify's orders and GA4's carts vote, Clarity has too few days. */
function dpWhy(t, steps, lost, device, speed, planted) {
  const share = (c, n, of) => (c && c[of] ? round((c[n] / c[of]) * 100, 1) : null);
  const cart = steps.find((s) => s.key === 'added_to_cart');
  // The demo's planted drop (quilts, off desktop) is too small in a few demo orders to pass the 95% test, so it is called worse here.
  const orders = planted ? 'worse' : t.usual ? dpVerdict([t.now.completed_checkout, t.now.visits], [t.usual.completed_checkout, t.usual.visits]) : 'too_little';
  const witness = (vote, key, now, usual, days) => ({ vote, days, need: 21, measures: [{ key, now, usual, vote, votes: true }] });
  const votes = {
    shopify: witness(orders, 'orders', share(t.now, 'completed_checkout', 'visits'), share(t.usual, 'completed_checkout', 'visits'), 28),
    ga4: witness(cart.state === 'no_usual' ? 'too_little' : cart.state, 'carts', cart.rate, cart.usual_rate, 28),
    clarity: { vote: 'too_little', days: 2, need: 21, measures: [] },
  };
  const worse = Object.values(votes).filter((w) => w.vote === 'worse').length;
  const better = Object.values(votes).some((w) => w.vote === 'better');
  const verdict = worse >= 2 ? 'drop_point' : worse === 1 && better ? 'disagree' : worse === 1 ? 'watch' : 'no_drop';
  const cause = verdict === 'drop_point' || verdict === 'watch' ? (speed === 'poor' && device === 'mobile' ? DP_SLOW : DP_UNCLEAR) : null;
  return { verdict, votes, money_cents: lost === null ? null : Math.max(0, lost) * DP_AOV_CENTS, cause, speed };
}

function dpFunnel(t, periods) {
  const days = (p) => (Date.parse(p.to) - Date.parse(p.from)) / 864e5 + 1;
  const perDay = (c, p) => (c && c.visits ? round(c.visits / days(p), 1) : null);
  const steps = DP_FLOW.slice(1).map((k, i) => dpCard([DP_FLOW[i], k], t));
  const worse = steps.filter((s) => s.state === 'worse' && s.usual_rate);
  const worst = worse.length ? worse.reduce((a, b) => ((b.rate || 0) / b.usual_rate < (a.rate || 0) / a.usual_rate ? b : a)).key : null;
  return { visits: { count: t.now.visits, per_day: perDay(t.now, periods.now), usual_per_day: perDay(t.usual, periods.usual),
    last_year_per_day: perDay(t.last_year, periods.last_year) }, steps, worst };
}

// The published medians beside the store's cards, as modules/cro/industry.py sends them (Littledata, 8 Dec 2026).
const DP_INDUSTRY = [
  { card: 'visits', went: 'completed_checkout', of: 'visits', median: { all: 1.0, mobile: 1.1, desktop: 1.3 }, top: 1.9, url: 'https://www.littledata.io/benchmarks/home' },
  { card: 'added_to_cart', went: 'added_to_cart', of: 'visits', median: { all: 5.9 }, top: 9.6, url: 'https://www.littledata.io/benchmarks/home' },
  { card: 'completed_checkout', went: 'completed_checkout', of: 'reached_checkout', median: { all: 44.0 }, top: 63.0,
    url: 'https://www.littledata.io/benchmarks/checkout-completion-rate' },
];
const DP_INDUSTRY_SOURCE = { label: 'Littledata, median of 78 Home & Furniture Shopify stores, 31 Aug - 28 Nov 2026',
  url: 'https://www.littledata.io/benchmarks/home', checked: '2026-12-08' };

function dpIndustry(now, device) {
  return Object.fromEntries(DP_INDUSTRY.filter((f) => f.median[device] !== undefined).map((f) => [f.card, {
    industry: f.median[device], top_fifth: device === 'all' ? f.top : null, ours: rate(now[f.went], now[f.of], 1), url: f.url }]));
}

function dpSeen(by) {
  const line = (went, p) => (p.now.impressions ? dpCard(['impressions', went], p, 2) : null);
  return { search: by.search ? line('clicks', by.search) : null, ads: by.ads ? line('lpv', by.ads) : null };
}

function dropPoints(db, query) {
  const { brand } = storeOf(query);
  const device = query.device || 'all';
  if (!(device in DP_DEVICES)) throw new DemoError(400, 'device must be one of: all, mobile, desktop, tablet.', 'bad_request');
  const last = complete(db, brand).at(-1).date;
  const to = /^\d{4}-\d{2}-\d{2}$/.test(query.to ?? '') && query.to <= last ? query.to : last;
  const from = /^\d{4}-\d{2}-\d{2}$/.test(query.from ?? '') && query.from <= to ? query.from : to;
  const normal = !query.compare || ['usual', 'none'].includes(query.compare);   // any other pick takes the place of "normal"
  const usual = compareRange(normal ? 'usual' : query.compare, from, to, query.cfrom);
  const periods = { now: { from, to }, usual, last_year: { from: dpAdd(from, -364), to: dpAdd(to, -364) } };
  const span = (p) => [periods[p].from, periods[p].to];
  const share = DP_DEVICES[device];
  const trio = (scale, nowScale = scale) => ({ now: dpCounts(db, brand, span('now'), nowScale), usual: dpCounts(db, brand, span('usual'), scale),
    last_year: dpCounts(db, brand, span('last_year'), { ...scale, share: scale.share * 0.7 }) });
  const days = (Date.parse(to) - Date.parse(from)) / 864e5 + 1;
  const least = days <= 1 ? 30 : 100;
  const storeTrio = trio({ share, view: 0.6, cart: 1, buy: 1 });
  const store = { ...dpFunnel(storeTrio, periods), industry: dpIndustry(storeTrio.now, device) };
  const pages = DEMO_PAGES.map(([path, pageType, pageShare, bounce, cvr, source]) => {
    const scale = { share: share * pageShare, view: pageType === 'Product' ? 1 : 0.55, cart: cvr / 2, buy: cvr / 2 };
    const dropped = path === '/collections/quilts' && device !== 'desktop' ? { ...scale, cart: scale.cart * 0.55, buy: scale.buy * 0.6 } : scale;
    const t = trio(scale, dropped);
    const lost = t.usual.visits >= least ? Math.round((t.usual.completed_checkout / t.usual.visits) * t.now.visits - t.now.completed_checkout) : null;
    const seen = (k, went, mult) => Object.fromEntries(Object.entries(t).map(([p, c]) => [p, { impressions: c.visits * mult, [went]: Math.round(c.visits * (k === 'search' ? 0.8 : 0.55)) }]));
    const funnel = dpFunnel(t, periods);
    const row = { path, page_type: pageType, ...funnel, orders_lost: lost, why: dpWhy(t, funnel.steps, lost, device, null, dropped !== scale),
      ga4: { visits: Math.round(t.now.visits * 0.9), engaged_pct: round(100 - bounce, 1), scrolled_pct: round(12 + pageShare * 60, 1), seconds_per_visit: Math.round(14 + cvr * 4), days: Math.min(days, 3), of_days: days } };
    if (device === 'all') row.seen = dpSeen({ search: source === 'search' ? seen('search', 'clicks', 30) : null, ads: source === 'social' ? seen('ads', 'lpv', 22) : null });
    return row;
  }).filter((r) => r.visits.count >= least);
  pages.sort((a, b) => (a.orders_lost === null) - (b.orders_lost === null) || (b.orders_lost ?? 0) - (a.orders_lost ?? 0) || b.visits.count - a.visits.count);
  if (device === 'all') {
    // Search impressions are for blog pages only, as on the real page; Cotton Print Club's demo shows the "not read" note.
    const v = trio({ share, view: 0.6, cart: 1, buy: 1 });
    const search = { now: { impressions: Math.round(v.now.visits * 0.9), clicks: Math.round(v.now.visits * 0.02) },
      usual: { impressions: Math.round(v.usual.visits * 0.9), clicks: Math.round(v.usual.visits * 0.022) }, last_year: null };
    const ads = { now: { impressions: v.now.visits * 14, lpv: Math.round(v.now.visits * 0.48) },
      usual: { impressions: v.usual.visits * 14, lpv: Math.round(v.usual.visits * 0.5) },
      last_year: { impressions: v.last_year.visits * 14, lpv: Math.round(v.last_year.visits * 0.45) } };
    store.seen = dpSeen({ search: brand === 'cpc' ? null : search, ads });
  }
  const offset = Math.max(0, Number(query.offset) || 0);
  return { brand, window: { from, to, base_from: null, base_to: null }, device, periods, normal, min_visits: least, store,
    pages: pages.slice(offset, offset + DP_ROWS), left_out: DEMO_PAGES.length - pages.length, offset, page_size: DP_ROWS, total_pages: pages.length,
    cut_off: false, search_pages: 'blogs', industry_source: DP_INDUSTRY_SOURCE, clarity: DEMO_CLARITY, home: brand === 'cpc' ? 'cpc.example' : 'ridhi.example',
    ...(device === 'all' ? { seen_read: { search: brand === 'cpc' ? 'not_read' : 'read', ads: 'read' } } : {}),
    missing: { ...(brand === 'cpc' ? { search: 'Google search impressions could not be read: demo shows this note for Cotton Print Club.' } : {}), clarity_votes: DP_CLARITY_NOTE } };
}

/** One page's Why with its mobile speed: only the quilts page is slow, and only its phones show it. */
function dropPointWhy(db, query) {
  const path = query.path || '';
  const page = dropPoints(db, { ...query, offset: 0 }).pages.find((p) => p.path === path);
  if (!page) throw new DemoError(400, `${path} is not one of this store's landing pages for these days.`, 'bad_request');
  const speed = path === '/collections/quilts' ? 'poor' : 'good';
  const why = page.why.cause && speed === 'poor' && (query.device || 'all') === 'mobile' ? { ...page.why, cause: DP_SLOW, speed } : { ...page.why, speed };
  return { path, why, missing: { clarity_votes: DP_CLARITY_NOTE } };
}
