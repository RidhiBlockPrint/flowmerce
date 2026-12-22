// Run with: node --test tests/instagram-gift-results.test.mjs   (from the frontend folder; no packages needed)
// What gifts cost and brought in (owner, 22 Dec 2026, part 4; docs/plans/instagram-gift-go-live.md 2.5 and 2.6). The counting
// is the server's, pinned in tests/unit/instagram/test_gift_money.py, test_link_report.py and test_gift_results.py; these pin
// what the screens say, what an upload needs, and the demo's answers. Made-up data only.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { creatorHistoryText } from '../src/lib/instagramCreators.js';
import { leftOutText, linkSalesText, resultOf, resultsOn, showsProfit, totalsNotes, uploadProblem, uploadedText } from '../src/lib/instagramGiftResults.js';
import { giftParams } from '../src/lib/instagramGifts.js';
import * as gifts from '../src/demo/modules/instagramGifts.js';
import * as results from '../src/demo/modules/instagramGiftResults.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const screen = read('../src/components/instagramGiftResults.jsx');
const page = read('../src/components/instagramGifts.jsx');
const sending = read('../src/components/instagramGiftSend.jsx');
const panel = read('../src/components/instagramCollabs.jsx');

test('typed costs and gifts without a price are said beside the totals, never hidden', () => {
    assert.deepEqual(totalsNotes({ typed_rounds: 0, typed_cents: 0, left_out: 0 }), []);
    const notes = totalsNotes({ typed_rounds: 2, typed_cents: 6000, left_out: 1 });
    assert.match(notes[0], /\$60\.00 typed by hand on 2 older rounds, not in the figures above/);
    assert.match(notes[1], /1 gift without a price or fee in US dollars is not in the money/);
});

test('a creator nobody can follow is Not tracked, and an unknown result is a dash, never 0', () => {
    assert.equal(resultOf({ tracked: false, result_cents: null }).text, 'Not tracked');
    assert.equal(resultOf({ tracked: true, result_cents: null }).text, '—');
    assert.deepEqual([resultOf({ tracked: true, result_cents: -500 }).text, resultOf({ tracked: true, result_cents: -500 }).tone], ['-$5.00', 'neg']);
    assert.deepEqual([resultOf({ tracked: true, result_cents: 0 }).text, resultOf({ tracked: true, result_cents: 0 }).tone], ['$0.00', 'pos']);
});

test('what a brand leaves out is named', () => {
    assert.equal(leftOutText({ untracked: 0, left_out: 0 }), '');
    assert.match(leftOutText({ untracked: 1, untracked_cents: 10745, left_out: 2 }), /1 creator cannot be followed \(gifts worth \$107\.45, counted as cost\); 2 creators left out/);
});

test('the estimated profit shows only once a percentage is given, 0 included', () => {
    assert.equal(showsProfit({}), false);
    assert.equal(showsProfit(null), false, 'View people get no percentage');
    assert.equal(showsProfit({ ridhi: 0 }), true);
});

test('an upload needs a brand, both days in order and a file that is not too large', () => {
    const ok = { brand: 'ridhi', first: '2026-12-14', last: '2026-12-20', file: { size: 10 } };
    assert.equal(uploadProblem(ok), '');
    assert.equal(uploadProblem({ ...ok, last: ok.first }), '', 'one day is a period');
    for (const missing of [{ brand: '' }, { first: '' }, { last: '' }, { file: null }, { last: '2026-12-13' }, { file: { size: 5 * 1024 * 1024 + 1 } }])
        assert.notEqual(uploadProblem({ ...ok, ...missing }), '', JSON.stringify(missing));
});

test('an upload says what was found and what was not', () => {
    const out = { first_day: '2026-12-14', last_day: '2026-12-20', names: 5, matched: 3, empty: 1, other_currency: ['Paris'] };
    assert.match(uploadedText(out), /3 gifts found; 2 names without a gift, listed below; 1 row without figures skipped; not added because of another currency: Paris\./);
    assert.match(linkSalesText({ clicks: 42, purchases: 1, sales_cents: 12999, last_day: '2026-12-20' }), /42 clicks · 1 order · \$129\.99 on Amazon/);
    assert.match(linkSalesText(null), /No report/);
});

test('the round history names the link and the answer about a typed cost', () => {
    assert.equal(creatorHistoryText({ change: { gift_order: 'RBP-GIFT-20261222-01', amazon_link: 'saved' } }), 'Amazon link of RBP-GIFT-20261222-01 saved');
    assert.match(creatorHistoryText({ change: { gift_cost_same: false } }), /another gift/);
});

test('Collaborations opens Gift orders without a round', () => {
    const next = giftParams('?tab=collabs&brand=cpc', '');
    assert.deepEqual([next.get('tab'), next.has('gift_round'), next.get('brand')], ['gifts', false, 'cpc']);
});

test('the totals come with the page and only while the switch is on; the results are read when opened', () => {
    assert.equal(resultsOn({ pagesOff: ['instagramGiftResults'] }), false);
    assert.match(page, /d\.totals \? <GiftTotals/);
    assert.match(screen, /open \? <ResultsByCreator/);
    assert.match(panel, /<RoundGifts round=\{r\} gifts=\{page\.gifts\}/);
});

test('a typed cost has to be answered in the last check before the gift can be sent', () => {
    assert.match(sending, /blocked=\{!!typedCost && same === null\}/);
    assert.match(sending, /typedCost \? \{ typed_cost_same: same \} : \{\}/);
    assert.match(read('../src/components/overlays.jsx'), /const ok = !blocked &&/);
});

const ask = (module, db) => (method, path, given = {}) => {
    const [, , fn] = module.routes.find(([m, p]) => m === method && p === path);
    return fn({ db, query: {}, params: {}, body: {}, ...given });
};

test('the demo follows a gift from its link to its sales, and asks about a typed cost once', () => {
    const round = { id: 'r1', brand: 'ridhi', creator_id: 'c1', round: 1, stages: { gift_sent: { on: '2026-12-20' } }, products: [{ id: 'quilt', title: 'Quilt' }], gift_cost_cents: 2450 };
    const db = { instagramCreators: { creators: [{ id: 'c1', handle: 'linen.home' }], collabs: [round] } };
    const orders = ask(gifts, db);
    const after = ask(results, db);
    assert.equal(orders('GET', '/instagram/gift-orders/choices', { query: { round: 'r1' } }).ask_same_gift, true);
    const address = { name: 'A Person', line1: '1 Test St', city: 'Austin', state: 'TX', zip: '78701' };
    const body = { id: 'o1', collab_id: 'r1', items: [{ variant_id: 'quilt-0', seller_sku: 'QUILT-QUEEN', quantity: 1 }], speed: 'Standard', note: 'Enjoy', address, typed_cost_same: true };
    orders('POST', '/instagram/gift-orders/send', { body });

    assert.equal(orders('GET', '/instagram/gift-orders/choices', { query: { round: 'r1' } }).ask_same_gift, undefined);
    const totals = orders('GET', '/instagram/gift-orders').totals;
    assert.deepEqual([totals.gifts, totals.worth_cents, totals.typed_rounds], [1, 13844, 0]);
    assert.throws(() => after('POST', '/instagram/gift-orders/:id/link', { params: { id: 'o1' }, body: { url: 'https://amzn.to/x' } }));
    after('POST', '/instagram/gift-orders/:id/link', { params: { id: 'o1' }, body: { url: 'https://www.amazon.com/dp/B0?maas=x' } });
    const week = { brand: 'ridhi', first: '2026-12-14', last: '2026-12-20' };
    after('POST', '/instagram/gift-orders/reports', { query: week });
    after('POST', '/instagram/gift-orders/reports', { query: week });

    assert.equal(after('GET', '/instagram/gift-orders/reports').total, 1, 'the same days replace');
    assert.equal(after('GET', '/instagram/gift-orders/results').creators[0].result_cents, 25998 - 13844);
    assert.equal(results.roundGiftsOf(db, round).gifts[0].amazon.purchases, 2);
    assert.doesNotMatch(JSON.stringify(db), /Test St|Enjoy/);
});
