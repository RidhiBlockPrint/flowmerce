/* CRO > Action plan, "Most extra sales" (owner, 31 Dec 2026; one list with filters since 1 Jan 2027): the five worth the most, then a part of the website at a time. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { bucketLine, placeBuckets, planFilters, planGroups, planTabs, PLACES, PROOF, storeRead } from '../src/lib/cro.js';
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

test('six buckets: every open card in one, the first five too', () => {
    const recs = [...['a', 'b', 'c', 'd', 'e', 'f'].map((k) => rec(k, { place: 'product', impact: 100 })), rec('q', { place: 'category', impact: 50 }),
        rec('s', { place: 'product', top: false, impact: 900 }), rec('i', { place: 'store', top: false, kind: 'playbook' }), rec('u', { top: false, impact: 70 })];
    const b = Object.fromEntries(placeBuckets(recs).map((x) => [x.key, x]));
    assert.deepEqual(Object.keys(b), ['home', 'category', 'product', 'checkout', 'search', 'store']);
    assert.deepEqual([keys(b.product.proven), keys(b.product.smaller)], ['abcdef', 's']);
    assert.deepEqual([keys(b.category.proven), keys(b.store.smaller), keys(b.store.ideas)], ['q', 'u', 'i']);   // no part given: the whole store
    recs[0].status = 'done';
    assert.equal(keys(placeBuckets(recs)[2].proven), 'bcdef');
    assert.equal(placeBuckets(undefined).length, PLACES.length);
});

test('the filters: Top 5 first, then every part with its number of proven problems', () => {
    const recs = [rec('a', { place: 'category' }), rec('b', { place: 'category' }), rec('s', { place: 'search', top: false })];
    const f = () => planFilters(placeBuckets(recs), true).map((x) => x.label);
    assert.deepEqual(f(), ['Top 5', 'Home page 0', 'Category pages 2', 'Product pages 0', 'Cart and checkout 0', 'Search 0', 'Whole store 0']);
    recs[2].overdue = true;
    assert.equal(f()[5], 'Search 0 · 1 overdue');
    recs[0].status = 'done';
    assert.equal(f()[2], 'Category pages 1');
});

test('the tabs: To do counts quick fixes and proven problems, and no number while something is not read', () => {
    const recs = [rec('a'), rec('b', { place: 'search' }), rec('s', { top: false }), rec('d', { status: 'done' })];
    const labels = (x) => planTabs({ history: 0, ...x }).map((t) => t.label);
    assert.deepEqual(labels({ decisions: { on: true, decisions: [1, 2, 3] }, recs, actions: [1] }), ['To do (5)', 'Claude’s ideas (1)', 'Results', 'History (0)']);
    assert.deepEqual(labels({ decisions: { on: false }, recs, actions: undefined }), ['To do (2)', 'Claude’s ideas', 'Results', 'History (0)']);
    assert.deepEqual(labels({ decisions: null, recs, actions: [] }), ['To do', 'Claude’s ideas (0)', 'Results', 'History (0)']);
    assert.equal(labels({ decisions: { on: true, decisions: [1] }, recs: undefined })[0], 'To do');
    assert.equal(planTabs({ history: null }).at(-1).label, 'History');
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

test('the page: quick fixes, one money list with filters, a problem is drawn once, and the rest in tabs', () => {
    const page = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    const tab = page.slice(page.indexOf('function RecommendationsTab'), page.indexOf('function PlanResults'));
    const at = (s) => { const i = tab.indexOf(s); assert.ok(i > 0, s); return i; };
    assert.ok(at('<Decisions key={brand}') < at('<>Most extra sales ') && at('<>Most extra sales ') < at('planFilters(buckets, storeRead(d.skipped))') && at('planFilters(buckets, storeRead(d.skipped))') < at('Show smaller ones ('));
    assert.ok(at('Show smaller ones (') < at('Ideas to try, no sales figure yet ('));
    assert.match(tab, /const rows = part \? part\.proven : first;/);   // either the five or a part, never both
    assert.ok(at("view === 'results'") < at('<PlanResults ') && at("view === 'claude'") < at('<AiAdvice ') && at('<AiAdvice ') < at('<StoreNotes '));
    assert.doesNotMatch(tab, /<MorningBrief|<FixResults/);
    const card = page.slice(page.indexOf('function RecCard'), page.indexOf('const OWNER_HINTS'));
    const [line, inside] = card.split('</summary>');
    assert.match(line, /\+\{money\(r\.impact, 'USD', 0\)\}<\/b>/);
    assert.doesNotMatch(line, /<Button|SetAsideBar/);   // the buttons wait inside the opened line
    assert.match(inside, /<SetAsideBar /);
    assert.match(line, /r\.proof && !r\.top \?/);   // a smaller one says how sure it is beside its money
});

test('the same shoppers are not counted twice in a part\'s money', () => {
    const store = (...rows) => placeBuckets(rows.map(([kind, impact], i) => rec(`k${i}`, { kind, impact, place: 'checkout' })))[3].money;
    assert.equal(store(['funnel_step', 500], ['funnel_step', 70]), 570);
    assert.equal(store(['funnel_step', 500], ['payment_method', 200]), 500);
    assert.equal(store(['device_gap', 900], ['source_test', 400], ['landing_fix', 100]), 900);
    assert.equal(store(), 0);
});

test('a filter shows no 0 for a part while a report is not read', () => {
    const f = planFilters(placeBuckets([rec('a', { place: 'category' })]), false).map((x) => x.label);
    assert.deepEqual([f[2], f[5]], ['Category pages 1', 'Search']);
});
