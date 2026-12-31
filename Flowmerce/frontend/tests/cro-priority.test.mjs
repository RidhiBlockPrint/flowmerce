/* CRO > Action plan, "Do these first" (owner, 31 Dec 2026): the five checks worth the most extra sales, the rest in folds. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { planGroups, PROOF } from '../src/lib/cro.js';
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
    assert.ok(at('>Do these first<') < at('Show smaller ones (') && at('Show smaller ones (') < at('Ideas to try, no sales figure yet ('));
    assert.ok(at('<Decisions key={brand}') < at('>Do these first<') && at('>Do these first<') < at('<AiAdvice brand={brand}'));
    assert.match(page, /\+\{money\(r\.impact, 'USD', 0\)\}<\/b><span>in 28 days, estimate/);
});
