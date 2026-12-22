// Run with: node --test tests/creative-winners.test.mjs   (from the frontend folder; no packages needed)
// Creative Strategist > Winners (owner, 22 Dec 2026): what a card tells an editor about a video, one request when the
// page opens, 15 cards a page and one column on a phone. Read from the source because the page is JSX.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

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
    // The second read belongs to Make a new version, and is asked only once that box is open.
    assert.equal((page.match(/useApi\(/g) ?? []).length, 2);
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
