// Run with: node --test tests/creative-google.test.mjs   (from the frontend folder; no packages needed)
// Creative > Google (owner, 31 Dec 2026): the words on the page and which lines stand out.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fmtInt } from '../src/lib/format.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const page = read('../src/components/creativeGoogle.jsx');
// The page's own small functions, run as they are: everything between the constants and the first component.
const small = page.slice(page.indexOf('export const purchases'), page.indexOf('export function GoogleTab')).replaceAll('export ', '');
const { purchases, reason, standingOut, mediaOf, toWrite, costLine } = new Function('fmtInt', `${small}; return { purchases, reason, standingOut, mediaOf, toWrite, costLine };`)(fmtInt);

const line = (o) => ({ id: '1', kind: 'Headline', words: 'x', verdict: null, cost: 1, clicks: 510, views: 8575, purchases: 4, expected: 31.1, ...o });

test('unknown purchases are a dash, never 0; parts of a purchase keep one decimal', () => {
    assert.deepEqual([null, 0, 4, 16.58].map(purchases), ['—', '0', '4', '16.6']);
});

test('each verdict says why in one sentence', () => {
    assert.equal(reason(line({ verdict: 'less' })), '4 purchases from 510 clicks. The other headlines bring about 31 from as many.');
    assert.equal(reason(line({ verdict: 'best', kind: 'Long headline', purchases: 9 })), '9 purchases from 510 clicks. The other long headlines bring about 31 from as many.');
    assert.equal(reason(line({ verdict: 'hardly', purchases: null, expected: null })), '8,575 views: Google shows the other headlines of this ad far more.');
});

test('the lines that stand out come from every ad, the most costly first, and name their ad', () => {
    const ads = [{ id: 'a', name: 'Round', lines: [line({ id: '1', verdict: 'hardly', cost: 2 }), line({ id: '2' }), line({ id: '3', verdict: 'best', cost: 90 })] },
        { id: 'b', name: 'Runner', lines: [line({ id: '1', verdict: 'less', cost: 50 })] }];
    const found = standingOut(ads, ['less', 'hardly']);
    assert.deepEqual(found.map((l) => [l.ad, l.verdict]), [['Runner', 'less'], ['Round', 'hardly']]);
    assert.equal(new Set(found.map((l) => l.key)).size, 2);
    assert.deepEqual(standingOut(ads, ['best']).map((l) => l.id), ['3']);
});

test('an ad with pictures but no words still shows them, under its own name', () => {
    const d = { ads: [{ id: 'a' }, { id: 'b' }], media: [{ id: 1, ad: 'a' }, { id: 2, ad: 'b' }, { id: 3, ad: 'z' }] };
    assert.deepEqual(mediaOf(d, d.ads[0]).map((m) => [m.id, m.elsewhere]), [[1, false], [3, true]]);
    assert.deepEqual(mediaOf({ ads: [], media: d.media }, undefined).length, 3);
});

test('only ads with a weak line still without words get the button, with how many', () => {
    const ads = [{ id: 'a', name: 'Round', lines: [line({ needsWords: true }), line({ needsWords: false }), line({}), line({ needsWords: true })] },
        { id: 'b', name: 'Runner', lines: [line({ needsWords: false }), line({})] }];
    assert.deepEqual(toWrite(ads), [{ id: 'a', name: 'Round', lines: 2 }]);
});

test('the cost and the week so far are said beside the button', () => {
    assert.equal(costLine({ weekUsd: 0.1, limitUsd: 3 }), 'Claude writes them: about $0.10 an ad. This week $0.10 of $3.00 is used.');
});

test('a line with a problem has no Copy', () => {
    assert.match(page, /\{c\.problems\.length \? null : <Button [^\n]*>Copy<\/Button>\}/);
});

test('the page asks for one thing, sends only on a press, and says figures of lines are not added up', () => {
    assert.equal(page.match(/useApi\(/g).length, 1);
    assert.deepEqual(page.match(/api\.(post|patch|put|delete)/g), ['api.post']);
    assert.match(page, /const write = async \(ad\) => \{[^}]*api\.post\(/s);
    assert.match(page, /never add them up/);
});

test('links leave safely', () => {
    for (const [a] of page.matchAll(/<a [^>]+>/g)) assert.match(a, /rel="noopener noreferrer"/);
});
