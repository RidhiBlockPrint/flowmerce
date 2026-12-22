// Run with: node --test tests/creative-reviews.test.mjs   (from the frontend folder; no packages needed)
// Creative > Customer words (owner, 22 Dec 2026).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { canSort, countLine, readAll, reviewsChangeable, sortLabel, sortedLine } from '../src/lib/creativeReviews.js';
import { NAV, moduleLists } from '../src/lib/routes.mjs';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const page = read('../src/components/creativeReviews.jsx');
const brief = read('../src/components/creativeBrief.jsx');

test('a product type says how many reviews it has and how many are imported', () => {
    assert.equal(countLine({ reviews: 1200, imported: 960, stars: 4.8 }), '1,200 reviews, 960 imported, 4.8 stars on average');
    assert.equal(countLine({ reviews: 1, imported: 0, stars: 5 }), '1 review, 5 stars on average');
});

test('what the last sorting used, and newer reviews', () => {
    assert.equal(sortedLine({ themes: null }, 'x'), null);
    assert.equal(sortedLine({ themes: {}, used: 250, fresh: 0 }, '22 Dec 2026'), 'Sorted from 250 reviews, 22 Dec 2026.');
    assert.equal(sortedLine({ themes: {}, used: 6, fresh: 3 }, '22 Dec 2026'), 'Sorted from 6 reviews, 22 Dec 2026. 3 newer since.');
});

test('the paid button names its price, and too few reviews are not sorted', () => {
    assert.equal(sortLabel({ themes: null }, 1), 'Sort with Claude (up to $1)');
    assert.equal(sortLabel({ themes: {} }, 1), 'Sort again (up to $1)');
    assert.deepEqual([4, 5].map((n) => canSort({ reviews: n }, 5)), [false, true]);
});

test('only full access to Creative reads and sorts', () => {
    assert.deepEqual([undefined, { creative: 'full' }, { creative: 'view' }, {}].map(reviewsChangeable), [true, true, false, false]);
});

test('reading goes on until the last page, and stops at a failure', async () => {
    const asked = [];
    const told = [];
    const answers = { 1: { kept: 300, next: 4 }, 4: { kept: 12, next: null } };
    assert.equal(await readAll(async (p) => { asked.push(p); return answers[p]; }, (n) => told.push(n)), 312);
    assert.deepEqual([asked, told], [[1, 4], [300, 312]]);
    await assert.rejects(readAll(async () => { throw new Error('refused'); }, () => {}), /refused/);
});

test('Customer words shows only while CREATIVE_REVIEWS is on, and not to people with only My creatives', () => {
    const menu = (off, sections) => moduleLists(NAV.find((e) => e.id === 'creative'), () => true, off, sections).items.map((i) => i.label);
    assert.equal(menu(['creativeReviews']).includes('Customer words'), false);
    assert.ok(menu([]).includes('Customer words'));
    assert.equal(menu([], ['creators']).includes('Customer words'), false);
});

test('the page and the brief both say these are not quotes', () => {
    assert.match(page, /needs that customer’s permission/);
    assert.equal(page.match(/NOT_QUOTES/g).length, 3);
    assert.match(brief, /c\.customer \? <CustomerWords/);
});

test('its messages use the calls the shared messages have', () => {
    const has = read('../src/components/overlays.jsx').split('export function useToast()')[1];
    for (const [, call] of page.matchAll(/toast\.(\w+)\(/g)) assert.match(has, new RegExp(`\\b${call}: \\(`), call);
});
