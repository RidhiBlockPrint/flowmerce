// Run with: node --test tests/cro-batch4.test.mjs   (from the frontend folder; no packages needed)
// CRO batch 4: the demo answers for the Products tab (Shopify sales and refunds, GA4 views, product groups, price
// bands, bought together) and the Sales tab's discount codes, in the same shapes as modules/cro/products.py.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);
const GROUPS = ['star', 'hidden_gem', 'leaky', 'dead_weight'];

test('product insights: Shopify sales, GA4 views and the four groups for a store with enough GA4 days', async () => {
    resetDemo();
    const r = await get('/cro/product-insights?brand=ridhi');
    assert.equal(r.views.state, 'ready');
    assert.equal(r.sales_source, 'shopify');
    assert.ok(r.window.from && r.window.to);
    for (const p of r.products) {
        for (const k of ['product_id', 'name', 'category', 'orders', 'items', 'net_sales', 'views', 'add_to_cart_rate', 'conversion_rate', 'group']) assert.ok(k in p, k);
    }
    const sales = r.products.map((p) => p.net_sales);
    assert.deepEqual(sales, [...sales].sort((a, b) => b - a));
    assert.deepEqual(r.groups.groups.map((g) => g.group), GROUPS);
    assert.equal(r.groups.groups.reduce((a, g) => a + g.products, 0), r.products.filter((p) => p.group).length);
    const left = r.groups.fix_first.map((f) => f.left_on_table);
    assert.deepEqual(left, [...left].sort((a, b) => b - a));
    assert.ok(r.groups.fix_first.every((f) => r.products.find((p) => p.product_id === f.product_id).group === 'leaky'));
    assert.ok(r.products.some((p) => p.views && !p.orders));   // viewed but never bought
});

test('product insights: a store still collecting GA4 days shows no groups, but sales, refunds, bands and baskets', async () => {
    resetDemo();
    const r = await get('/cro/product-insights?brand=cpc');
    assert.equal(r.views.state, 'collecting');
    assert.ok(r.views.days < 7 && r.views.message.includes('once it has 7'));
    assert.equal(r.groups, null);
    assert.ok(r.products.every((p) => p.group === null));
    assert.ok(r.refunds.store_refund_rate > 0 && r.refunds.by_rate.every((x) => x.gross_sales >= r.refunds.min_gross_sales));
    assert.ok(r.price_bands.length && r.price_bands.every((b) => b.conversion_rate === null));
    assert.ok(r.bought_together.rows.every((x) => x.orders_together >= r.bought_together.min_orders_together));
});

test('discount codes: with vs without a code add up to all orders, with the comparison', async () => {
    resetDemo();
    const d = await get('/cro/discount-codes?brand=ridhi');
    assert.equal(d.with_code.orders + d.without_code.orders, d.total_orders);
    assert.ok(d.codes.length && d.code_count >= d.codes.length);
    for (const c of d.codes) for (const k of ['code', 'orders', 'aov', 'discount_given', 'discount_pct', 'share_of_orders']) assert.ok(k in c, k);
    assert.ok(d.previous && d.previous.with_code.orders > 0);
});

test('goal pace (CRO_GOAL_PACE): no goal gives no pace; with a goal the month adds up to it and only complete days count', async () => {
    resetDemo();
    await demoRequest('PUT', '/cro/goal?brand=ridhi', { monthly_revenue: 0 });
    const none = await get('/cro/goal-pace?brand=ridhi');
    assert.equal(none.goal, 0);
    assert.ok(!('month' in none));
    await demoRequest('PUT', '/cro/goal?brand=ridhi', { monthly_revenue: 90000 });
    const p = await get('/cro/goal-pace?brand=ridhi');
    assert.equal(p.month.target, 90000);
    assert.ok(['last_year', 'weekdays'].includes(p.method));
    assert.ok(p.month.complete_days < p.month.days && p.week.days === 7);
    assert.ok(['on_pace', 'behind', 'not_started'].includes(p.month.state));
    assert.ok(p.month.target_so_far <= p.month.target);
});

test('bundles (CRO_BUNDLES): pairs carry support, confidence, lift and revenue; ideas need 5+ orders above chance', async () => {
    resetDemo();
    const r = await get('/cro/product-insights?brand=ridhi');
    const b = r.baskets;
    for (const x of [...b.pairs, ...b.families]) for (const k of ['key', 'a', 'b', 'orders_together', 'support', 'confidence_a_b', 'confidence_b_a', 'lift', 'revenue', 'revenue_share']) assert.ok(k in x, k);
    for (const x of [...b.ideas_by_lift, ...b.ideas_by_revenue]) assert.ok(x.orders_together >= b.min_bundle_orders && x.lift > 1);
    assert.ok(b.idea_count >= 1);
    const lifts = b.ideas_by_lift.map((x) => x.lift);
    assert.deepEqual(lifts, [...lifts].sort((x, y) => y - x));
});

test('bundles trust check (CRO_BASKET_RULES): every pair has a trust label and extra orders; ideas are real links only', async () => {
    resetDemo();
    const b = (await get('/cro/product-insights?brand=ridhi')).baskets;
    const labels = ['real', 'maybe', 'chance', 'few'];
    for (const x of [...b.pairs, ...b.families]) {
        assert.ok(labels.includes(x.trust), x.key);
        assert.equal(typeof x.extra_orders, 'number');
        if (x.orders_together < b.trust.min_orders) assert.equal(x.trust, 'few');
    }
    for (const x of [...b.ideas_by_lift, ...b.ideas_by_revenue]) assert.equal(x.trust, 'real');
    assert.deepEqual(Object.keys(b.trust_counts), labels);
    assert.equal(Object.values(b.trust_counts).reduce((a, n) => a + n, 0), b.pair_count);
});

test('matching designs (CRO_BASKET_RULES phase 2): the demo answer has the shape of designs.py, most orders first', async () => {
    resetDemo();
    const d = (await get('/cro/product-insights?brand=ridhi')).baskets.designs;
    for (const k of ['orders', 'multi_product_orders', 'matching_orders', 'matching_share', 'named_share', 'design_count', 'rows']) assert.ok(k in d, k);
    assert.ok(d.matching_orders <= d.multi_product_orders && d.multi_product_orders <= d.orders);
    assert.ok(d.rows.length >= 1 && d.rows.length <= 15);
    for (const x of d.rows) {
        for (const k of ['design', 'orders', 'combo', 'combo_orders', 'revenue']) assert.ok(k in x, k);
        assert.ok(x.combo_orders <= x.orders);
    }
    const orders = d.rows.map((x) => x.orders);
    assert.deepEqual(orders, [...orders].sort((x, y) => y - x));
});

test('sets of three (CRO_BASKET_RULES phase 3): the demo answer has the shape of baskets.py, most orders first', async () => {
    resetDemo();
    const s = (await get('/cro/product-insights?brand=ridhi')).baskets.sets;
    for (const k of ['max_products', 'left_out', 'orders_with_three', 'min_orders_with_three', 'enough', 'set_count', 'rows']) assert.ok(k in s, k);
    assert.ok(s.rows.length <= 15 && s.rows.length <= s.set_count);
    for (const x of s.rows) {
        for (const k of ['key', 'a', 'b', 'then', 'orders_together', 'ab_orders', 'support', 'confidence', 'lift', 'trust']) assert.ok(k in x, k);
        assert.ok(x.orders_together <= x.ab_orders && x.orders_together >= 5);
    }
    const orders = s.rows.map((x) => x.orders_together);
    assert.deepEqual(orders, [...orders].sort((x, y) => y - x));
});

test('the Bundles card shows Sets of three with the trust check, and says when there are too few orders', () => {
    const src = readFileSync(new URL('../src/components/croBundles.jsx', import.meta.url), 'utf8');
    assert.match(src, /\{b\.sets && t \? <SetsOfThree s=\{b\.sets\} minOrders=\{t\.min_orders\}\/> : null\}/);
    assert.match(src, /\{!s\.enough \? <div className="muted small"[^>]*>Needs \{fmtInt\(s\.min_orders_with_three\)\}\+ orders with 3\+ products; these days have \{fmtInt\(s\.orders_with_three\)\}/);
    assert.match(src, /→ also \{x\.then\}/);
    assert.match(src, /<td className="r num">\{pct\(x\.confidence, 1\)\}<\/td>/);
});

test('the Bundles card shows Matching designs only when the answer has them, with the share and the usual combination', () => {
    const src = readFileSync(new URL('../src/components/croBundles.jsx', import.meta.url), 'utf8');
    assert.match(src, /\{b\.designs \? <MatchingDesigns d=\{b\.designs\}\/> : null\}/);
    assert.match(src, /<b>\{pct\(d\.matching_share, 1\)\}<\/b> of orders with 2\+ products had two of one design/);
    assert.match(src, /<th>Design<\/th><th className="r">Orders<\/th><th>Usual combination<\/th><th className="r">Revenue<\/th>/);
    // a design is a name read from titles: the card says so, with the share of items that have one
    assert.match(src, /<InfoMark text=\{`The design is read from product titles \(\$\{pct\(d\.named_share, 1\)\}/);
});

test('promo code health (CRO_CODE_HEALTH): every listed code has revenue and a trend, and the codes to check', async () => {
    resetDemo();
    const d = await get('/cro/discount-codes?brand=ridhi');
    const h = d.health;
    for (const c of d.codes) for (const k of ['revenue', 'revenue_share', 'previous_orders', 'orders_change_pct', 'revenue_change_pct', 'is_new']) assert.ok(k in h.codes[c.code], `${c.code} ${k}`);
    assert.equal(h.codes.SPRING15.is_new, true);
    assert.ok(h.unused_live.every((u) => !h.codes[u.code]));   // a live code with orders is never "not used"
    assert.ok(h.stopped.every((s) => !h.codes[s.code] && s.previous_orders >= h.min_stopped_orders));
    assert.equal(h.live_check.state, 'ready');
});

test('leaky products join the impact-ranked recommendations', async () => {
    resetDemo();
    const r = await get('/cro/recommendations?brand=ridhi');
    const leaky = r.recommendations.filter((x) => x.key.startsWith('product_leaky:'));
    assert.ok(leaky.length >= 1);
    assert.ok(leaky.every((x) => x.area === 'Products' && x.impact > 0 && x.evidence_list.length === 3));
    assert.ok(leaky.every((x) => !/quilt/i.test(x.title) || x.part_of === 'landing_fix:/collections/quilts'));   // one problem, one card
    const cpc = await get('/cro/recommendations?brand=cpc');
    assert.ok(!cpc.recommendations.some((x) => x.key.startsWith('product_leaky:')));
});

test('Products words as Meta Ads says them: short columns, Confidence High/Medium/Low, how to read behind an info mark (owner, 17 Dec 2026)', () => {
    const src = readFileSync(new URL('../src/components/croBundles.jsx', import.meta.url), 'utf8');
    assert.match(src, /<th className="r">Orders<\/th><th className="r">% of orders<\/th><th className="r">Bought with<\/th>/);
    assert.match(src, /<th className="r">Lift<\/th>\{t \? <><th>Confidence<\/th>/);
    assert.match(src, /real: \{ label: 'High'/);
    assert.match(src, /maybe: \{ label: 'Medium'/);
    assert.match(src, /chance: \{ label: 'Low'/);
    assert.match(src, /`\$\{fmtInt\(b\.pair_count\)\} pairs bought together`/);
    assert.match(src, /<InfoMark text=\{HOW_TO_READ\}\/>/);
    assert.doesNotMatch(src, /vs chance|Orders together|If the first, the second|Real link/);
});

test('the Confidence info mark carries this answer\'s own thresholds', async () => {
    const { trustInfo } = await import('../src/lib/cro.js');
    assert.match(trustInfo({ min_orders: 5, chance_limit: 0.05 }), /High: 5\+ orders together and a check so strict that we are 95% sure/);
    assert.match(trustInfo({ min_orders: 8, chance_limit: 0.1 }), /High: 8\+ orders .* 90% sure.* Medium: under 10% chance/);
});

// ---- Products in four tabs (owner, 1 Jan 2027: easy for anyone)
const view = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
const part = (name) => view.match(new RegExp(`\\nfunction ${name}\\([\\s\\S]*?\\n\\}`))[0];

test('Products shows one tab at a time from one request, and a group opens its products', () => {
    const t = part('ProductsTab');
    assert.equal(t.match(/useApi\(/g).length, 1);
    assert.match(t, /onGroup=\{\(g\) => \{ setGroup\(g\); setView\('all'\); \}\}/);
    for (const piece of ['GroupsCard', 'FixFirstCard', 'RefundsCard', 'PriceBandsCard', 'BundlesCard', 'BoughtTogetherCard', 'ProductTable']) assert.ok(t.includes(`<${piece}`), piece);
});

test('a range too short for the groups offers the last 28 days; a longer one that waits for GA4 does not', async () => {
    const { tooFewDays, PRODUCT_TABS } = await import('../src/lib/cro.js');
    assert.equal(tooFewDays({ state: 'collecting', window_days: 1 }), true);
    assert.equal(tooFewDays({ state: 'collecting', window_days: 6 }), true);
    assert.equal(tooFewDays({ state: 'collecting', window_days: 7 }), false);
    assert.equal(tooFewDays({ state: 'ga4_error', window_days: 1 }), false);
    assert.match(part('GroupsCard'), /tooFewDays\(v\) \? <Button onClick=\{\(\) => onRange\(\{ r: 'last-28-days' \}\)\}>Show last 28 days</);
    assert.deepEqual(PRODUCT_TABS.map((t) => t.label), ['What to do', 'Refunds and prices', 'Bought together', 'All products']);
});

test('how many buy, in words: none, a few, and no figure', async () => {
    const { buyText } = await import('../src/lib/cro.js');
    assert.equal(buyText(1.44), '1.4 of 100 buy');
    assert.equal(buyText(0), 'nobody bought');
    assert.equal(buyText(0.04), '0.04 of 100 buy');   // not "0.0"
    assert.equal(buyText(null), 'no figure yet');
});

test('Price bands: the headings use the same columns as the rows, and a small share stands beside its bar', () => {
    const b = part('PriceBandsCard');
    assert.match(b, /className=\{`cro-band hd\$\{withViews \? '' : ' nov'\}`\}/);
    assert.match(b, /<\/span><em>\{pct\(b\.share_of_sales, 1\)\}<\/em><\/span>/);   // after its bar, never on it
});

test('a page beside its category never shows the same number twice, or 0.0', async () => {
    const { buyBeside } = await import('../src/lib/cro.js');
    assert.equal(buyBeside(1.4, 2.3), '1.4 of 100 buy. Others: 2.3');
    assert.equal(buyBeside(0.55, 0.64), '0.55 of 100 buy. Others: 0.64');
    assert.equal(buyBeside(0, 0.04), 'nobody bought. Others: 0.04');
    assert.equal(buyBeside(0, 2.3), 'nobody bought. Others: 2.3');
    assert.equal(buyBeside(1.4, null), '1.4 of 100 buy');
});

test('All products says when its views cover fewer days than its orders, and why they are missing', async () => {
    const { viewsNote } = await import('../src/lib/cro.js');
    assert.equal(viewsNote({ state: 'collecting', days: 3, window_days: 28 }, 'ga4'), 'Views cover 3 of 28 days. Orders cover all of them.');
    assert.equal(viewsNote({ state: 'ready', days: 28, window_days: 28 }, 'ga4'), '');
    assert.match(viewsNote({ state: 'ga4_error', days: 0, window_days: 28 }, null), /GA4 could not be read/);
    assert.match(part('ProductTable'), /sub=\{viewsNote\(d\.views, d\.views_source\)/);
    assert.match(part('ProductsTab'), /group=\{d\.groups \? group : null\}/);   // a range without groups never keeps an old group's filter
});
