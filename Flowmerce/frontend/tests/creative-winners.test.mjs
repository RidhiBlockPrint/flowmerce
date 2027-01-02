// Run with: node --test tests/creative-winners.test.mjs   (from the frontend folder; no packages needed)
// Creative Strategist > Winners (owner, 22 Dec 2026): what a card tells an editor about a video, one request when the
// page opens, 15 cards a page and one column on a phone. Read from the source because the page is JSX.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { FIX_RESULTS, hasFixResult, isFixResult } from '../src/lib/creativeFix.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const page = read('../src/components/creativeWinners.jsx');
const css = read('../src/app/creative/creative.css');
const tags = read('../src/components/creativeTags.jsx');

/** The page's own viewersLine, run as it is written. */
const piece = (from, to) => page.slice(page.indexOf(from), page.indexOf(to, page.indexOf(from)));
const viewersLine = new Function(`${piece('const PARTS', '\n\n')}\n${piece('const percent', '\n')}\n${piece('function viewersLine', '\n}\n')}\n}\nreturn viewersLine;`)();
const part = (share, level = 'usual') => ({ share, level });
const USUAL = { p1: 26, p2: 50, p3: 60, p4: 65 };

test('a weak part is named with its share and what is usual', () => {
    const video = { gap: { part: 'p2' }, parts: { p1: part(40, 'strong'), p2: part(43.4, 'weak') } };
    assert.equal(viewersLine(video, USUAL), 'Fix the second quarter: 43% stay through it, 50% is usual here.');
});

test('without a weak part the strong ones are kept, and an ordinary video says so', () => {
    assert.equal(viewersLine({ gap: null, parts: { p1: part(44, 'strong'), p4: part(80, 'strong') } }, USUAL),
        'Keep the opening and the ending: better than your other videos.');
    assert.equal(viewersLine({ gap: null, parts: { p1: part(26) } }, USUAL), 'No part is clearly weaker than your other videos.');
});

test('the page opens with one request; the tag lists wait for Edit tags', () => {
    // The others wait: Faded for the cards and its switch, Make a new version for its box.
    assert.equal((page.match(/useApi\(/g) ?? []).length, 3);
    assert.match(page, /useApi\(d\.fadedMarks \? `\/creative\/winners\/faded/);
    assert.match(page, /\{versioning \? <NewVersion/);
    assert.doesNotMatch(page, /taxonomy|creative\/products/);
    assert.match(page, /\{editing \? <EditAdTags/);
    assert.match(tags, /export function EditAdTags[\s\S]{0,400}\/creative\/taxonomy/);
});

test('the tag box offers the stored product, never the guess from the link, when it saves for all copies', () => {
    assert.match(tags, /product_handle: \(details \? editing\.tags\.product_handle : editing\.tags\.product\) \?\? ''/);
    assert.doesNotMatch(tags, /<AdTagDialog[^>]*initial=/);
});

test('fifteen cards a page, and a lost Meta picture is said, not shown broken', () => {
    assert.match(page, /const CARDS = 15;/);
    assert.match(page, /size=\{CARDS\}/);
    assert.match(page, /referrerPolicy="no-referrer" onError=/);
});

test('dates that ended earlier do not say an ad is running', () => {
    assert.match(page, /const now = range\.to >= addDays\(today, -RUNNING_DAYS\);/);
    assert.match(page, /\{now \? <Pill/);
});

test('three cards across, two on a small laptop, one on a phone', () => {
    assert.match(css, /\.cw-grid \{[^}]*repeat\(3, minmax\(0, 1fr\)\)/);
    assert.match(css, /max-width: 1100px\) \{ \.cw-grid \{ grid-template-columns: repeat\(2/);
    assert.match(css, /max-width: 680px\) \{ \.cw-grid \{ grid-template-columns: minmax\(0, 1fr\)/);
});

const results = new Function('FIX_RESULTS', 'isFixResult', 'hasFixResult', `${piece('const RESULTS', '\n')}\n${piece('const resultOf', '\n')}\n${piece('const resultsWith', '\n')}\n${piece('const under', '\n')}\nreturn { resultOf, resultsWith, under };`)(FIX_RESULTS, isFixResult, hasFixResult);

test('a loser that sold well before is Faded, and nothing else is', () => {
    const faded = { 1: { purchases: 200, roas: 1.97 } };
    assert.equal(results.resultOf({ adId: '1', verdict: 'loser' }, faded), 'faded');
    assert.equal(results.resultOf({ adId: '2', verdict: 'loser' }, faded), 'loser');
    assert.equal(results.resultOf({ adId: '1', verdict: 'winner' }, faded), 'winner');
});

test('the Faded choice shows only once it is known which ads faded', () => {
    assert.ok(!results.resultsWith(null).some(([k]) => k === 'faded'));
    assert.deepEqual(results.resultsWith({}).at(-1), ['faded', 'Faded']);
    assert.match(page, /before\.data\.from === d\.from && before\.data\.to === d\.to/);
});

test('To fix and Stop show only with the verdicts, and choose by them', () => {
    assert.deepEqual(results.resultsWith({}, true).slice(-3).map(([k]) => k), ['faded', 'fix', 'stop']);
    assert.equal(results.resultsWith({}, undefined).length, 5);
    const c = { adId: '1', verdict: 'loser', fix: { verdict: 'fix_click' } };
    assert.deepEqual(['', 'loser', 'fix', 'stop', 'winner'].map((k) => results.under(c, k, {})), [true, true, true, false, false]);
    assert.ok(results.under(c, 'faded', { 1: {} }));
});

test('a loser waits for the earlier sales, and is judged as it stands when they cannot be read', () => {
    assert.match(page, /const unsure = Boolean\(d\.fixes && d\.fadedMarks && !marks && !before\.error\);/);
    assert.match(page, /const isChecking = \(c\) => unsure && c\.verdict === 'loser';/);
    assert.match(page, /if \(checking\) return [^\n]*Checking earlier sales/);
    assert.match(page, /const fixable = onFix && !checking && worthFixing\(c\.fix\);/);
});

test('Make the fix sends the dates on screen and nothing about the verdict', () => {
    assert.match(page, /\{ source: 'version', adId: c\.adId, fix: \{ from: d\.from, to: d\.to \} \}/);
    assert.match(page, /onFix=\{boardOn && boardChangeable\(me\.access\?\.levels\) \? makeFix : null\}/);
});

test('a faded card says what it sold before, and a failed read is said', () => {
    assert.match(page, /Sold well before these dates:<\/b> \{fmtInt\(sold\.purchases\)\} purchases, ROAS \{times\(sold\.roas\)\}/);
    assert.match(page, /before\.error \? .*show as losers.*onClick=\{before\.reload\}/);
    assert.match(tags, /faded: \{ label: 'Faded', tone: 'warn' \}/);
});

test('the cards never wait for the earlier sales: that read is outside the page load gate', () => {
    const [tab, cards] = [page.slice(page.indexOf('export function WinnersTab'), page.indexOf('function Winners({')), page.slice(page.indexOf('function Winners({'))];
    assert.match(tab, /<LoadGateContext\.Provider value=\{null\}><Winners /);
    assert.doesNotMatch(tab, /winners\/faded/);
    assert.match(cards, /winners\/faded/);
});
