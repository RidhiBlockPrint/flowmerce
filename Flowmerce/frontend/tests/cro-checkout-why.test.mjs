// Run with: node --test tests/cro-checkout-why.test.mjs   (from the frontend folder; no packages needed)
// CRO "Why checkouts are left" (owner, 17 Dec 2026; docs/plans/cro-checkout-why.md): the words (lib/cro.js), the card
// asking nothing until opened, the switch, text 15 px or more, and the demo answer in the shape of /api/cro/checkout-why.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CHECKOUT_TABLES, VERDICT_KEY, checkoutReasons, countryName, shippingLine, verdictWords } from '../src/lib/cro.js';
import { demoRequest } from '../src/demo/index.js';

const g = (key, verdict, extra = 0, label = key) => ({ key, label, went: 12, of: 57, share: 21.1, rest_share: 9.7, verdict, extra_cents: extra });

test('only the likely groups become reasons, biggest value first, card failures last', () => {
    const r = checkoutReasons({
        products: [g('11', 'likely', 50_000, 'Quilt'), g('12', 'usual'), g('13', 'too_little'), g('14', 'less')],
        bands: [g('$200+', 'likely', 120_000)],
        codes: [g('CYBER20', 'likely', 80_000)],
        card_brands: [g('Mastercard', 'likely')],
        card_countries: [g('US', 'likely')],
    });
    assert.deepEqual(r.map((x) => x.key), ['bands-$200+', 'codes-CYBER20', 'products-11', 'card_brands-Mastercard', 'card_countries-US']);
    assert.deepEqual(r.map((x) => x.kind), ['Basket size', 'Discount code', 'Product', 'Card', 'Card country']);
    assert.equal(r[2].title, '"Quilt" is left in 21.1% of checkouts, the rest of the store 9.7%');
    assert.equal(r[2].count, '12 left of 57');
    assert.equal(r[3].cents, null);
    assert.equal(r[3].count, '12 of 57 payment attempts failed');
    assert.match(r[4].title, /^Cards from United States fail 21\.1%/);
    assert.match(r[1].todo, /CYBER20/);
});

test('a missing part (null) gives no reasons and no error', () => {
    assert.deepEqual(checkoutReasons({ products: null, bands: [], codes: null }), []);
    assert.deepEqual(checkoutReasons(null), []);
});

test('card countries read as names; Shopify words stay as they are', () => {
    assert.equal(countryName('GB'), 'United Kingdom');
    assert.equal(countryName('Unknown Credit Card Country'), 'Unknown Credit Card Country');
    assert.equal(countryName(''), 'Unknown');
});

test('shipping is told from the orders', () => {
    assert.equal(shippingLine({ orders: 2554, paid: 0 }), 'All 2,554 orders had free shipping.');
    assert.equal(shippingLine({ orders: 10, paid: 3 }), '3 of 10 orders paid for shipping (7 were free).');
    assert.equal(shippingLine({ orders: 0, paid: 0 }), null);
});

test('every verdict the server sends has plain words', () => {
    // owner, 17 Dec 2026: "Like the rest" was not understood; Normal and Too few are plain text, no chip
    assert.deepEqual(verdictWords('likely'), { label: 'Left more · check', lane: 'lane-event' });
    assert.deepEqual(verdictWords('likely', true), { label: 'Fails more · check', lane: 'lane-event' });
    assert.deepEqual(verdictWords('less'), { label: 'Left less', lane: 'lane-live' });
    assert.deepEqual(verdictWords('usual'), { label: 'Normal', lane: null });
    assert.deepEqual(verdictWords('too_little', true), { label: 'Too few to judge', lane: null });
    assert.deepEqual(verdictWords('anything else'), { label: 'Normal', lane: null });
    assert.match(VERDICT_KEY, /^Normal: .*Check: .*Too few to judge: under 30\.$/);
});

test('each table says what it compares, in its own words', () => {
    assert.deepEqual(CHECKOUT_TABLES.map((t) => t[0]), ['products', 'bands', 'codes', 'card_brands', 'card_countries']);
    assert.deepEqual(CHECKOUT_TABLES.map((t) => t[3]), ['Other products', 'Other baskets', 'Other checkouts', 'Other cards', 'Other countries']);
    assert.deepEqual(CHECKOUT_TABLES.map((t) => t[5]), [false, false, false, true, true]);
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.doesNotMatch(card, /The rest<|Like the rest|>Of</);
    assert.match(card, /failed \? 'Payment attempts' : 'Checkouts \+ orders'/);
    assert.match(card, /v\.lane \? <span className=\{`lane-chip/);
});

test('the card asks nothing until opened, and only while the switch is on', () => {
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.match(card, /useApi\(open \? `\/cro\/checkout-why/);
    assert.match(card, /Show why checkouts are left/);
    const view = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    assert.match(view, /includes\('croCheckoutWhy'\)/);
    assert.match(view, /\{whyOn \? <CheckoutWhy rq=\{rq\}\/> : null\}/);
});

test('the card says the amounts overlap and shows the server\'s own words for what is missing', () => {
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.match(card, /reasons\.filter\(\(r\) => r\.cents\)\.length > 1 \? <div style=\{T\.note\}>The amounts overlap/);
    assert.match(card, /const lines = Object\.values\(d\.missing \?\? \{\}\);/);
    assert.doesNotMatch(card, /not the reason|shows no pattern/);
});

test('the card has no text under 15 px and no class that shrinks it', () => {
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.doesNotMatch(card, /fontSize: 1[0-4]\b/);
    assert.doesNotMatch(card, /className="[^"]*\b(small|xs)\b/);
    assert.doesNotMatch(card, /\bsub=/); // the card sub line is 12.5 px
});

test('the demo answers in the server shape', async () => {
    const d = await demoRequest('GET', '/cro/checkout-why?brand=ridhi');
    for (const k of ['checkouts', 'orders', 'store_share', 'shipping', 'products', 'bands', 'codes', 'card_brands', 'card_countries', 'missing', 'stopped', 'recent_from']) assert.ok(k in d, k);
    assert.ok(checkoutReasons(d).length >= 2);
});
