// Run with: node --test tests/instagram-gifts.test.mjs   (from the frontend folder; no packages needed)
// Instagram > Gift orders (owner, 21 and 22 Dec 2026; docs/plans/instagram-gift-orders.md, instagram-gift-go-live.md).
// The rules and the address check are the server's, pinned in tests/unit/instagram/test_gifts.py, test_gift_service.py
// and test_gift_send.py; these pin the screen: which rounds show Send a gift, the sizes that can be picked, what the save sends, and that the address and
// the note stay in the open form. Made-up data only.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { PAGE_TABS, pageFor } from '../src/lib/instagram.js';
import { creatorHistoryText } from '../src/lib/instagramCreators.js';
import {
    ADDRESS_FIELDS, STATES, arrivalText, canCancel, canCorrect, choiceKey, emptyAddress, giftBody, giftParams, giftable, handleSearch, itemsText, moneyText,
    mostOf, pickedLines, quoteKey, stockText, typedCents, unpriced, valueCents, withStockNow,
} from '../src/lib/instagramGifts.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const screen = read('../src/components/instagramGifts.jsx');
const sending = read('../src/components/instagramGiftSend.jsx');
const collabs = read('../src/components/instagramCollabs.jsx');
const view = read('../src/views/Instagram.jsx');
const demo = read('../src/demo/modules/instagramGifts.js');

const queen = { handle: 'indigo-quilt', product_title: 'Indigo Quilt', variant_id: 'v-q', size: 'Queen', seller_sku: 'IQ-Q', fulfillable: 4, at_amazon: true, as_of: '2026-12-16T18:00:00Z' };
const round = { id: 'r1', creator_id: 'c1', creator: { handle: 'linen.home', do_not_work: false }, archived: false, stage: 'agreed' };

test('Gift orders is its own Instagram page', () => {
    assert.ok(PAGE_TABS.includes('gifts'));
    assert.deepEqual(pageFor('gifts', true), { tab: 'gifts', column: '' });
    assert.match(view, /tab === 'gifts' \? <GiftOrdersPage/);
});

test('only an open round offers Send a gift', () => {
    assert.ok(giftable(round));
    assert.ok(giftable({ ...round, stage: 'shortlisted' }), 'earlier stages may be skipped');
    for (const changed of [{ creator_id: null }, { archived: true }, { stage: 'declined' }, { stage: 'no_reply' }, { stage: 'closed' },
        { creator: { do_not_work: true } }])
        assert.equal(giftable({ ...round, ...changed }), false, JSON.stringify(changed));
});

test('Send a gift opens Gift orders with that round, its own panel closed', () => {
    const next = giftParams('?tab=collabs&collab=r1&brand=ridhi', 'r1');
    assert.equal(next.get('tab'), 'gifts');
    assert.equal(next.get('gift_round'), 'r1');
    assert.equal(next.get('collab'), null);
    assert.equal(next.get('brand'), 'ridhi', 'the top bar brand stays');
    assert.match(collabs, /pagesOff \?\? \[\]\)\.includes\('instagramGifts'\) \|\| !giftable\(round\)/, 'hidden while the switch is off');
});

test('the handle search asks only once there are 2 handle letters', () => {
    assert.equal(handleSearch('l'), '');
    assert.equal(handleSearch('@LI'), 'li');
    assert.equal(handleSearch(' linen.home '), 'linen.home');
    assert.equal(handleSearch('linen home'), '');
    assert.match(screen, /setTimeout\(\(\) => setAsked\(handleSearch\(typed\)\), SEARCH_WAIT_MS\)/, 'waits for typing to stop');
});

test('a size can be picked only where Amazon holds it, up to 3', () => {
    assert.equal(mostOf(queen, 3), 3);
    assert.equal(mostOf({ ...queen, fulfillable: 2 }, 3), 2);
    assert.equal(mostOf({ ...queen, fulfillable: 0 }, 3), 0);
    assert.equal(mostOf({ ...queen, at_amazon: false, seller_sku: null, fulfillable: null }, 3), 0);
});

test('stock says how many and when Flowmerce last read it, and "not at Amazon" is never 0', () => {
    assert.match(stockText(queen), /^4 at Amazon · as of /);
    assert.equal(stockText({ ...queen, at_amazon: false, fulfillable: null }), 'Not at Amazon');
    assert.equal(stockText({ handle: 'old', gone: true }), 'No longer in the store');
});

test('one size under two seller SKUs is two choices, and only picked ones are sent', () => {
    const old = { ...queen, seller_sku: 'IQ-Q-OLD', fulfillable: 1 };
    assert.notEqual(choiceKey(queen), choiceKey(old));
    const lines = pickedLines([queen, old, { handle: 'x', gone: true }], { [choiceKey(old)]: 1, [choiceKey(queen)]: 0 });
    assert.deepEqual(lines, [{ variant_id: 'v-q', seller_sku: 'IQ-Q-OLD', quantity: 1 }]);
});

test('the save sends the round, lines, speed, note and a US address, with an id made once per form', () => {
    const address = { ...emptyAddress(), name: 'Testa', line1: '1 Sample Street', city: 'Exampleville', state: 'NY', zip: '10001' };
    const body = giftBody({ id: 'g1', roundId: 'r1', lines: [{ variant_id: 'v-q', seller_sku: 'IQ-Q', quantity: 1 }], speed: 'Standard', note: 'Enjoy', address });
    assert.deepEqual(Object.keys(body).sort(), ['address', 'collab_id', 'id', 'items', 'note', 'speed']);
    assert.equal(body.address.country, 'US');
    assert.deepEqual(ADDRESS_FIELDS.map(([k]) => k), ['name', 'line1', 'line2', 'city', 'state', 'zip', 'phone']);
    assert.match(screen, /const \[newOne\] = useState\(newId\)/);
    assert.match(screen, /id=\{correct\?\.id \?\? newOne\}/, 'a corrected gift keeps its id, so its number');
});

test('the address and note stay in the open form: no address bar, no browser storage, no autofill memory', () => {
    assert.doesNotMatch(screen + sending, /localStorage|sessionStorage|setSp\(|console\./);
    assert.equal((screen.match(/autoComplete="off"/g) ?? []).length, 2, 'the note box and every address box');
    assert.match(demo, /never body\.address or body\.note/);
    assert.doesNotMatch(demo.split('const order = ')[1].split(';')[0], /address|note/, 'the demo keeps neither');
});

test('a test order and a cancel read in words on the round history', () => {
    assert.equal(creatorHistoryText({ change: { gift_order: 'RBP-GIFT-20261216-01', test: true } }), 'Test gift order RBP-GIFT-20261216-01 made, not sent');
    assert.equal(creatorHistoryText({ change: { gift_order: 'RBP-GIFT-20261216-01', cancelled: true } }), 'Test gift order RBP-GIFT-20261216-01 cancelled');
});

test('the list shows each order in one line', () => {
    assert.equal(itemsText([{ product: 'Indigo Quilt', size: 'Queen', quantity: 2 }, { product: 'Runner', size: 'One size', quantity: 1 }]),
        'Indigo Quilt Queen × 2, Runner One size × 1');
    assert.equal(itemsText([]), '—');
});

test('the page makes one request on open and the form at most two more', () => {
    assert.equal((screen.match(/useApi\(/g) ?? []).length, 4, 'list, round search, round choices, stock now');
    assert.match(screen, /useApi\(limits\.ask_amazon \? /, 'Amazon is not asked while its switch is off');
    assert.doesNotMatch(sending, /useApi\(/, 'fees and sending only on a click');
    assert.match(screen, /useApi\(asked \? /, 'the search reads nothing until 2 letters are typed');
    assert.match(screen, /disabled=\{!lines\.length/, 'nothing to save without a size');
});

test('two prints no longer in the store keep their own rows', () => {
    const gone = [{ handle: 'old-runner', gone: true }, { handle: 'old-quilt', gone: true }];
    assert.equal(new Set([...gone, queen].map(choiceKey)).size, 3);
    assert.deepEqual(pickedLines(gone, { [choiceKey(gone[0])]: 1 }), [], 'a removed print is never sent');
});

test('a shared link does not open the form for someone with View only', () => {
    assert.match(screen, /\{form && canChange \? <GiftForm/);
});

test('on a phone each order and each size is a card with labelled cells', () => {
    const css = read('../src/app/globals.css');
    assert.equal((screen.match(/className="t compact ig-gift-t"/g) ?? []).length, 2, 'the list and the sizes');
    assert.match(screen, /data-label="Quantity"/);
    assert.match(css, /@media \(max-width: 640px\) \{\s*\.ig-gift-t thead/);
    assert.match(css, /\.ig-gift-t td\[data-label\]::before \{ content: attr\(data-label\)/);
    const phone = css.slice(css.indexOf('.ig-gift-t thead'), css.indexOf('}', css.indexOf('.ig-gift-t td[data-label]')) + 1);
    assert.doesNotMatch(phone, /font-size: (?:[0-9]|1[01])(?:\.[0-9]+)?px/, 'no text under 12px on a phone (owner, 8 Dec 2026)');
});

// ---------------------------------------------------------------- real gifts (owner, 22 Dec 2026)
const line = { variant_id: 'v-q', seller_sku: 'IQ-Q', quantity: 2 };

test('Amazon\u2019s stock now replaces the stored figure, and a failed read leaves it', () => {
    assert.equal(withStockNow([queen], { 'IQ-Q': 1 })[0].fulfillable, 1);
    assert.equal(stockText(withStockNow([queen], { 'IQ-Q': 1 })[0]), '1 at Amazon', 'no old time beside a figure of now');
    assert.deepEqual(withStockNow([queen], null), [queen]);
    const unlisted = { ...queen, at_amazon: false, seller_sku: null };
    assert.deepEqual(withStockNow([unlisted], { 'IQ-Q': 1 }), [unlisted]);
});

test('another size, quantity or address needs a new comparison of speeds', () => {
    const address = { ...emptyAddress(), zip: '10001' };
    const key = quoteKey([line], address);
    assert.equal(key, quoteKey([{ ...line }], { ...address }));
    assert.notEqual(key, quoteKey([{ ...line, quantity: 1 }], address));
    assert.notEqual(key, quoteKey([line], { ...address, zip: '10002' }));
    assert.match(screen, /quote\?\.key === quoteKey\(lines, address\) \? quote : null/);
});

test('a price is typed only where Amazon gives none, and a missing one is never 0', () => {
    const prices = { 'IQ-Q': { price_cents: 12999, currency: 'USD' } };
    assert.deepEqual(unpriced([line, { seller_sku: 'IQ-K' }], prices), ['IQ-K']);
    assert.equal(valueCents([line], prices, {}), 25998);
    assert.equal(valueCents([line], {}, {}), null);
    assert.equal(valueCents([line], {}, { 'IQ-Q': '24.5' }), 4900);
    for (const [typed, cents] of [['24.50', 2450], ['$24', 2400], ['0', null], ['', null], ['-5', null], ['1.005', null], ['abc', null]])
        assert.equal(typedCents(typed), cents, typed);
});

test('money that is hidden or unknown is a dash, and a free fee is $0', () => {
    assert.equal(moneyText(null, 'USD'), '—');
    assert.match(moneyText(845, 'USD'), /8\.45/);
    assert.match(moneyText(0, 'USD'), /0/);
});

test('arrival is one day or two', () => {
    assert.equal(arrivalText({ arrive_from: null, arrive_by: null }), '—');
    assert.doesNotMatch(arrivalText({ arrive_from: '2026-12-21', arrive_by: '2026-12-21' }), / to /);
    assert.match(arrivalText({ arrive_from: '2026-12-21', arrive_by: '2026-12-23' }), / to /);
});

test('a gift Amazon may have is only sent again unchanged; the rest follows its state', () => {
    assert.ok(canCorrect({ state: 'not_sent', locked: false }));
    assert.equal(canCorrect({ state: 'not_sent', locked: true }), false);
    for (const [state, can] of [['test', true], ['not_sent', true], ['with_amazon', true], ['checking', false], ['shipped', false], ['delivered', false], ['cancelling', false], ['cancelled', false], ['problem', false]]) {
        assert.equal(canCancel({ state: 'with_amazon', shown_state: state }), can, state);
        assert.ok(STATES[state], state);
    }
});

test('every colour a state uses is one the pills have', () => {
    const css = read('../src/app/globals.css');
    for (const [, tone] of Object.values(STATES)) assert.ok(tone === 'neutral' || css.includes(`.pill.${tone} {`), tone);
});

test('nothing is sent without a fee that was seen and the last check', () => {
    assert.match(sending, /shown_fee_cents: offer\.fee_cents/);
    assert.match(sending, /disabled=\{!!why\} onClick=\{\(\) => setChecking\(true\)\}/);
    assert.match(sending, /onConfirm=\{send\}/);
    assert.equal((sending.match(/gift-orders\/send'/g) ?? []).length, 1);
    assert.match(sending, /This round already has a gift/);
    assert.match(sending, /typed_prices: prices, seen_gifts: seen/, 'the server lets a second gift go only when the first was shown');
    assert.match(sending, /<OtherGifts seen=\{seen\}\/>/);
});

test('a real gift reads in words on the round history', () => {
    const number = 'RBP-GIFT-20261222-01';
    assert.equal(creatorHistoryText({ change: { gift_order: number, sent: true } }), `Gift order ${number} sent to Amazon`);
    assert.equal(creatorHistoryText({ change: { gift_order: number, live: true, cancelled: true } }), `Gift order ${number} cancelled`);
});
