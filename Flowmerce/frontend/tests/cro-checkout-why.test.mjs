// Run with: node --test tests/cro-checkout-why.test.mjs   (from the frontend folder; no packages needed)
// CRO "Why checkouts are left" (owner, 17 Dec 2026; docs/plans/cro-checkout-why.md): the words (lib/cro.js), the card
// asking nothing until opened, the switch, text 15 px or more, and the demo answer in the shape of /api/cro/checkout-why.
// "Why payments fail" (owner, 17 Dec 2026): ways to pay and Shopify's reasons for failed tries, in plain words.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import {
    CHECKOUT_TABLES, PAY_FAIL_REASONS, TABLE_NAMES, VERDICT_KEY, checkoutReasons, countryName, payFailLines, payStoppedLine, shippingLine,
    verdictWords, wayName, waysDays, waysShown,
} from '../src/lib/cro.js';
import { demoRequest } from '../src/demo/index.js';

const g = (key, verdict, extra = 0, label = key) => ({ key, label, went: 12, of: 57, share: 21.1, rest_share: 9.7, verdict, extra_cents: extra });

test('only the likely groups become reasons, biggest value first, card failures last', () => {
    const r = checkoutReasons({
        products: [g('11', 'likely', 50_000, 'Quilt'), g('12', 'usual'), g('13', 'too_little'), g('14', 'less')],
        bands: [g('$200+', 'likely', 120_000)],
        codes: [g('CYBER20', 'likely', 80_000)],
        card_brands: [g('Mastercard', 'likely')],
        card_countries: [g('US', 'likely')],
        ways: [g('typed_card', 'likely'), g('paypal', 'usual')],
    });
    assert.deepEqual(r.map((x) => x.key), ['bands-$200+', 'codes-CYBER20', 'products-11', 'card_brands-Mastercard', 'card_countries-US', 'ways-typed_card']);
    assert.deepEqual(r.map((x) => x.kind), ['Basket size', 'Discount code', 'Product', 'Card', 'Card country', 'Way to pay']);
    assert.equal(r[5].cents, null);
    assert.equal(r[5].count, '12 of 57 payment attempts failed');
    assert.equal(r[5].title, 'Card typed in by hand: 21.1% of payments fail, other ways 9.7%');
    assert.match(r[5].todo, /^Put Shop Pay, Apple Pay and PayPal first/);
    assert.match(checkoutReasons({ ways: [g('apple_pay', 'likely')] })[0].todo, /failed Apple Pay payments/);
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
    assert.deepEqual(CHECKOUT_TABLES.map((t) => t[0]), ['products', 'bands', 'codes', 'card_brands', 'card_countries', 'ways']);
    assert.deepEqual(CHECKOUT_TABLES.map((t) => t[3]), ['Other products', 'Other baskets', 'Other checkouts', 'Other cards', 'Other countries', 'Other ways']);
    assert.deepEqual(CHECKOUT_TABLES.map((t) => t[5]), [false, false, false, true, true, true]);
    assert.equal(TABLE_NAMES.ways('typed_card'), 'Card typed in by hand');
    assert.equal(TABLE_NAMES.card_countries('GB'), 'United Kingdom');
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.doesNotMatch(card, /The rest<|Like the rest|>Of</);
    assert.match(card, /failed \? 'Payment attempts' : 'Checkouts \+ orders'/);
    assert.match(card, /v\.lane \? <span className=\{`lane-chip/);
});

test('the card asks nothing until opened, and only while the switch is on', () => {
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.match(card, /useApi\(open \? `\/cro\/checkout-why\$\{qs\(\{ brand: rq\.brand, from: rq\.from, to: rq\.to \}\)\}` : null\)/);
    assert.match(card, /Show why checkouts are left/);
    const view = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    assert.match(view, /includes\('croCheckoutWhy'\)/);
    assert.match(view, /\{whyOn \? <CheckoutWhy rq=\{rq\}\/> : null\}/);
});

test('ways to pay read as people say them, the typed card always in the line', () => {
    assert.equal(wayName('shopify_pay'), 'Shop Pay');
    assert.equal(wayName('paypal'), 'PayPal');
    assert.equal(wayName('cardserver_token'), 'Cardserver token');
    assert.equal(wayName(''), 'Other');
    const w = (key, of, share) => ({ key, label: key, of, share });
    const names = (rows) => waysShown(rows).map((x) => x.name);
    // the typed card is the smallest way but is shown first; then the biggest three
    assert.deepEqual(names([w('shopify_pay', 667, 1), w('apple_pay', 103, 1), w('paypal', 54, 0), w('shopify_installments', 17, 0), w('typed_card', 9, 49.5)]),
        ['Card typed in by hand', 'Shop Pay', 'Apple Pay', 'PayPal']);
    assert.deepEqual(waysShown([w('typed_card', 9, 49.5)]), [{ key: 'typed_card', name: 'Card typed in by hand', share: 49.5, of: 9 }]);
    // without it: the biggest four
    assert.deepEqual(names([w('paypal', 54, 0), w('shopify_pay', 667, 1), w('apple_pay', 103, 1), w('shopify_installments', 17, 0), w('google_pay', 5, 0)]),
        ['Shop Pay', 'Apple Pay', 'PayPal', 'Shop Pay Installments']);
    assert.deepEqual(waysShown([w('paypal', 0, null)]), []);
    assert.deepEqual(waysShown(null), []);
});

test('Shopify\'s failed-try reasons read as what happened and what to do', () => {
    const lines = payFailLines({ tries: 23, reasons: [
        { key: 'bank', tries: 15, share: 65.2, codes: [['DO_NOT_HONOR', 8], ['INSUFFICIENT_FUNDS', 4]] },
        { key: 'something_new', tries: 8, share: 34.8, codes: [['NONE_GIVEN', 8]] },
    ] });
    assert.deepEqual(lines.map((l) => l.label), ['The bank said no', 'Other, or no reason given']);
    assert.equal(lines[0].count, '15 of 23 failed tries (65%)');
    assert.equal(lines[0].codes, 'DO_NOT_HONOR 8 · INSUFFICIENT_FUNDS 4');
    assert.equal(lines[1].todo, null);
    for (const k of ['bank', 'fraud', 'details', 'verification', 'setup', 'other']) assert.ok(PAY_FAIL_REASONS[k]?.label && PAY_FAIL_REASONS[k].means, k);
    assert.match(PAY_FAIL_REASONS.fraud.means, /real: they paid on a later try/);
    assert.deepEqual(payFailLines(null), []);
    assert.equal(payStoppedLine({ stopped: '' }), null);
    assert.match(payStoppedLine({ stopped: 'failed', missing: true }), /could not give the orders/);
    assert.match(payStoppedLine({ stopped: 'time', missing: false }), /counts are low/);
});

test('the ways-to-pay tiles name their own days, the same 30 days as the reasons (owner, 18 Dec 2026)', async () => {
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.match(card, /by way to pay, \{fmtDay\(d\.ways_from\)\} – \{fmtDay\(d\.ways_to\)\}:/);
    const d = await demoRequest('GET', '/cro/checkout-why?brand=ridhi');
    const p = await demoRequest('GET', '/cro/checkout-why/payments?brand=ridhi');
    assert.deepEqual([d.ways_from, d.ways_to], [p.from, p.to]);
});

test('a way to pay standing out names its 30 days, the other reasons keep the page\'s days (reviewer, 18 Dec 2026)', () => {
    const d = { ways_from: '2026-11-17', ways_to: '2026-12-16', ways: [g('typed_card', 'likely')], card_brands: [g('Visa', 'likely')] };
    assert.equal(waysDays(d), 'Last 30 complete days: 17 Nov – 16 Dec.');
    const [card, way] = [...checkoutReasons(d)].sort((a, b) => a.key.localeCompare(b.key));
    assert.equal(way.count, '12 of 57 payment attempts failed. Last 30 complete days: 17 Nov – 16 Dec.');
    assert.equal(card.count, '12 of 57 payment attempts failed');
    // an older answer without the days: the count stays as it was
    assert.equal(waysDays({}), '');
    assert.equal(checkoutReasons({ ways: [g('typed_card', 'likely')] })[0].count, '12 of 57 payment attempts failed');
    const card2 = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.match(card2, /line=\{part === 'ways' \? `\$\{line\} \$\{waysDays\(d\)\}` : line\}/); // the All figures table too
});

test('the reasons are asked only when their button is pressed', () => {
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.match(card, /useApi\(open \? `\/cro\/checkout-why\/payments\$\{qs\(\{ brand \}\)\}` : null\)/);
    assert.match(card, /Show the reasons Shopify gives/);
    assert.match(card, /Shopify gives no reason for shoppers who left after a failed payment/);
    assert.match(card, /\{p\.missing \? null : \(<div style=\{T\.note\}>\s*<div>\{fmtDay\(p\.from\)\}/); // no "0 of 0 orders" over "could not give"
});

test('the card says the amounts overlap and shows the server\'s own words for what is missing', () => {
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    assert.match(card, /reasons\.filter\(\(r\) => r\.cents\)\.length > 1 \? <div style=\{T\.note\}>The amounts overlap/);
    assert.match(card, /const lines = Object\.values\(d\.missing \?\? \{\}\);/);
    assert.doesNotMatch(card, /not the reason|shows no pattern/);
});

test('the card has no text under 15 px and no class that shrinks it', () => {
    const card = readFileSync(new URL('../src/components/croCheckoutWhy.jsx', import.meta.url), 'utf8');
    // owner, 17 Dec 2026: "make text clearly visible": sentences in dark ink, never the light grey
    assert.doesNotMatch(card, /color: 'var\(--muted\)'/);
    assert.match(card, /note: \{ fontSize: 15, lineHeight: 1\.65, color: 'var\(--ink-2\)' \}/);
    assert.match(card, /const TODO = \{ \.\.\.T\.body, marginTop: 10/);
    assert.doesNotMatch(card, /fontSize: 1[0-4]\b/);
    assert.doesNotMatch(card, /className="[^"]*\b(small|xs)\b/);
    assert.doesNotMatch(card, /\bsub=/); // the card sub line is 12.5 px
});

test('the demo answers in the server shape', async () => {
    const d = await demoRequest('GET', '/cro/checkout-why?brand=ridhi');
    for (const k of ['checkouts', 'orders', 'store_share', 'shipping', 'products', 'bands', 'codes', 'card_brands', 'card_countries', 'ways', 'missing', 'stopped', 'recent_from', 'ways_from', 'ways_to']) assert.ok(k in d, k);
    assert.ok(checkoutReasons(d).length >= 2);
    const p = await demoRequest('GET', '/cro/checkout-why/payments?brand=ridhi');
    for (const k of ['from', 'to', 'stopped', 'missing', 'orders_read', 'orders_with_failed_try', 'tries', 'reasons']) assert.ok(k in p, k);
    assert.equal(p.reasons.reduce((a, r) => a + r.tries, 0), p.tries);
});
