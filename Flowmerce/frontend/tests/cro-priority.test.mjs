/* CRO > Action plan, "Do these first" (owner, 31 Dec 2026): the five checks worth the most extra sales, the rest in folds. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { bucketLine, firstPlace, placeBuckets, planGroups, PLACES, PROOF, storeRead } from '../src/lib/cro.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const rec = (key, over = {}) => ({ key, kind: 'landing_fix', status: 'open', top: true, part_of: null, ...over });
const keys = (rows) => rows.map((r) => r.key).join('');

test('five first, and the next one moves up when one is fixed or ignored', () => {
    const recs = ['a', 'b', 'c', 'd', 'e', 'f', 'g'].map((k) => rec(k));
    assert.equal(keys(planGroups(recs).top), 'abcde');
    assert.equal(keys(planGroups(recs).smaller), 'fg');
    recs[1].status = 'done'; recs[3].status = 'ignored';
    assert.equal(keys(planGroups(recs).top), 'acefg');
    assert.equal(planGroups(recs).smaller.length, 0);
});

test('ideas stand apart, and a part of another problem shows only while someone works on it', () => {
    const recs = [rec('a', { top: false }), rec('i', { top: false, kind: 'playbook' }), rec('p', { top: false, part_of: 'a' }),
        rec('q', { top: false, part_of: 'a', status: 'in_progress' }), rec('o', { top: false, part_of: 'a', owner: 'Ads' }), rec('t', { top: false, part_of: 'a', task: { status: 'todo' } })];
    const g = planGroups(recs);
    assert.deepEqual([keys(g.top), keys(g.smaller), keys(g.ideas)], ['', 'aqot', 'i']);
    recs[0].status = 'ignored';   // the main card is closed: its parts are to be seen again
    assert.equal(keys(planGroups(recs).smaller), 'pqot');
    assert.deepEqual(planGroups(undefined), { top: [], smaller: [], ideas: [] });
});

test('six buckets: every open card in one, the first five too, money only from the proven ones', () => {
    const recs = [...['a', 'b', 'c', 'd', 'e', 'f'].map((k) => rec(k, { place: 'product', impact: 100 })), rec('q', { place: 'category', impact: 50 }),
        rec('s', { place: 'product', top: false, impact: 900 }), rec('i', { place: 'store', top: false, kind: 'playbook' }), rec('u', { top: false, impact: 70 })];
    const b = Object.fromEntries(placeBuckets(recs).map((x) => [x.key, x]));
    assert.deepEqual(Object.keys(b), ['home', 'category', 'product', 'checkout', 'search', 'store']);
    assert.deepEqual([keys(b.product.proven), b.product.money, keys(b.product.smaller)], ['abcdef', 600, 's']);
    assert.deepEqual([keys(b.category.proven), keys(b.store.smaller), keys(b.store.ideas)], ['q', 'u', 'i']);   // no part given: the whole store
    recs[0].status = 'done';
    assert.equal(placeBuckets(recs)[2].money, 500);
    assert.equal(placeBuckets(undefined).length, PLACES.length);
});

test('the same shoppers are not counted twice inside a part', () => {
    const store = (...rows) => placeBuckets(rows.map(([kind, impact], i) => rec(`k${i}`, { kind, impact, place: 'checkout' })))[3].money;
    assert.equal(store(['funnel_step', 500], ['funnel_step', 70]), 570);
    assert.equal(store(['funnel_step', 500], ['payment_method', 200]), 500);
    assert.equal(store(['device_gap', 900], ['source_test', 400], ['landing_fix', 100]), 900);
    assert.equal(store(), 0);
});

test('the first open part is the one worth the most among open cards, not a finished one', () => {
    const recs = [rec('a', { place: 'category', impact: 3000 }), rec('b', { place: 'product', impact: 300 })];
    assert.equal(firstPlace(recs), 'category');
    recs[0].status = 'done';
    assert.equal(firstPlace(recs), 'product');
});

test('a part whose problem sits in another part says so, and overdue cards are counted', () => {
    const recs = [rec('c', { place: 'category', impact: 3000, overdue: true }), rec('p', { place: 'product', top: false, part_of: 'c' })];
    const product = () => placeBuckets(recs)[2];
    assert.equal(product().inside, 'Category pages');
    assert.equal(placeBuckets(recs)[1].overdue, 1);
    recs[1].status = 'ignored';
    assert.equal(product().inside, null);
    Object.assign(recs[1], { status: 'open', place: 'category' });
    assert.equal(placeBuckets(recs)[1].inside, null);
});

test('a bucket says what was found, and never "nothing open" when something could not be read', () => {
    const b = { proven: [], smaller: [], ideas: [] };
    assert.equal(bucketLine(b, true), 'Nothing open');
    assert.equal(bucketLine(b, false), 'Not all data read');
    assert.equal(bucketLine({ ...b, inside: 'Category pages', smaller: [1] }, true), 'Counted in Category pages');
    assert.equal(bucketLine({ ...b, ideas: [1] }, true), 'Nothing proven yet');
    assert.equal(bucketLine({ ...b, smaller: [1] }, false), 'Nothing proven yet');
    assert.equal(bucketLine({ ...b, proven: [1] }, false), '1 problem');
    assert.equal(bucketLine({ ...b, proven: [1, 2] }, true), '2 problems');
});

test('only a missing store report changes the buckets, not the missing ads check', () => {
    const ads = 'ads x landing pages (no account set)';
    assert.equal(storeRead([]), true);
    assert.equal(storeRead([ads]), true);
    assert.equal(storeRead([ads, 'landing pages (timeout)']), false);
    const server = readFileSync(new URL('../../src/flowmerce/modules/cro/service.py', import.meta.url), 'utf8');
    assert.ok(server.includes('skipped.append(f"ads x landing pages ('));   // the name both sides use
});

test('sample data: the first cards carry money and proof, "send more traffic" carries none', async () => {
    resetDemo();
    const r = await demoRequest('GET', '/cro/recommendations?brand=ridhi');
    const { top, ideas } = planGroups(r.recommendations);
    assert.ok(top.length >= 2 && top.length <= 5);
    assert.ok(top.every((x) => x.impact >= 100 && PROOF[x.proof] && x.proof !== 'weak'));
    assert.deepEqual(top.map((x) => x.impact), top.map((x) => x.impact).sort((a, b) => b - a));
    assert.equal(ideas.length, 7);
    assert.ok(r.recommendations.filter((x) => x.action === 'promote').every((x) => x.impact === null));
});

test('the page: first list, then the folds, money as extra sales', () => {
    const page = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    const at = (s) => { const i = page.indexOf(s); assert.ok(i > 0, s); return i; };
    assert.ok(at('>Do these first<') < at('>By part of the website<') && at('>By part of the website<') < at('Show smaller ones ('));
    assert.ok(at('Show smaller ones (') > 0 && at('Show smaller ones (') < at('Ideas to try, no sales figure yet ('));
    assert.ok(at('<Decisions key={brand}') < at('>Do these first<') && at('>Do these first<') < at('<AiAdvice brand={brand}'));
    assert.match(page, /\+\{money\(r\.impact, 'USD', 0\)\}<\/b><span>in 28 days, estimate/);
});
