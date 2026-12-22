// Run with: node --test tests/creative-footage.test.mjs   (from the frontend folder; no packages needed)
// Creative > To make: a brief's footage and product (owner, 22 Dec 2026).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { dropboxLink, ideaPhotos, price, priceRange, searchIdeas, soldLine } from '../src/lib/creativeFootage.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const box = read('../src/components/creativeFootage.jsx');
const brief = read('../src/components/creativeBrief.jsx');

test('prices read as in a shop, cents only when there are any', () => {
    assert.deepEqual([price(12900, 'USD'), price(4950, 'USD'), price(0, 'USD'), price(null, 'USD')], ['$129', '$49.50', '$0', '']);
    assert.equal(priceRange({ priceFrom: 7900, priceTo: 12900, currency: 'USD' }), '$79 to $129');
    assert.equal(priceRange({ priceFrom: 7900, priceTo: 7900, currency: 'USD' }), '$79');
    assert.equal(priceRange({ priceFrom: null, priceTo: null }), null);
});

test('none sold is said; units that could not be read are left out', () => {
    assert.equal(soldLine({ sold: 0, soldDays: 90 }), '0 in the last 90 days');
    assert.equal(soldLine({ sold: null, soldDays: 90 }), null);
});

test('a link to the file in its Dropbox folder', () => {
    assert.equal(dropboxLink('/Ads 2026/CR420 & co.mp4'), 'https://www.dropbox.com/home/Ads%202026?preview=CR420%20%26%20co.mp4');
    assert.equal(dropboxLink('/a.mp4'), 'https://www.dropbox.com/home?preview=a.mp4');
});

test('words to search for come from the ad’s code and the product', () => {
    assert.deepEqual(searchIdeas({ ad: { name: 'CR420 | Tablecloth' } }, { title: 'Floral Tablecloth, Blue' }), ['CR420', 'Floral Tablecloth']);
    assert.deepEqual(searchIdeas({ ad: { name: 'New ad' }, product: 'Quilt' }, null), ['Quilt']);
    assert.deepEqual(searchIdeas({}, null), []);
});

test('a brief keeps the photos it started with while no product is shown, and both prints of a swap', () => {
    const one = [{ title: 'Floral' }];
    const swap = [{ title: 'Stripe' }, { title: 'Floral' }];
    assert.deepEqual(ideaPhotos(one, null), one);
    assert.deepEqual(ideaPhotos(one, { title: 'Floral' }), []);
    assert.deepEqual(ideaPhotos(swap, { title: 'Stripe' }), swap);
    assert.match(box, /ideaPhotos\(c\.brief\.photos, p\)/);
});

test('nothing is searched before a person asks', () => {
    assert.match(box, /useApi\(words \? `\/creative\/board\/footage/);
    assert.match(box, /useApi\(words \? `\/creative\/board\/products/);
});

test('switched off, the brief shows its old Material card', () => {
    assert.match(brief, /c\.material \? .* : <Material c=\{c\}\/>/);
    assert.match(brief, /c\.material \? \(<>\s*<Footage/);
});

test('no spend and no revenue in the box', () => assert.doesNotMatch(box, /roas|revenue(?!:)\b.*\{|\.spend/i));
