// Run with: node --test tests/instagram-sales.test.mjs   (from the frontend folder; no packages needed)
// Instagram > Sales and the tracked links (owner, 18 Dec 2026; docs/plans/instagram-sales-and-creator-finder.md, phase A):
// the plain helpers behind the page. Which orders are Instagram is the server's rule (backend tests/unit/instagram/
// test_sales.py); these pin how the page shows the figures and how the tracked links are built.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { NO_FORMAT_NAME, brandSplit, centsText, formatName, linkName, shareText, shortName, trackedLink, weekSeries } from '../src/lib/instagramSales.js';
import { PAGE_TABS } from '../src/lib/instagram.js';

test('money hidden or not addable shows as a dash, never as zero', () => {
    assert.equal(centsText(null, 'USD'), '—');
    assert.equal(centsText(undefined, 'USD'), '—');
    assert.equal(centsText(0, 'USD'), '$0.00');
    assert.equal(centsText(123450, 'USD'), '$1,234.50');
    assert.equal(centsText(123450, ''), '1,234.50', 'no guessed currency');
    assert.equal(centsText(123450, null), '1,234.50');
});

test('a share is whole percent, and a dash when there were no orders', () => {
    assert.equal(shareText(27), '27%');
    assert.equal(shareText(0), '0%');
    assert.equal(shareText(null), '—');
});

test('on All each brand gets its own figure; one brand needs no split', () => {
    const brands = { ridhi: { n: 12 }, cpc: { n: 4 } };
    assert.equal(brandSplit(brands, (f) => f.n), 'Ridhi 12 · CPC 4');
    assert.equal(brandSplit({ ridhi: { n: 12 } }, (f) => f.n), '');
    assert.equal(brandSplit(undefined, (f) => f.n), '');
});

test('the 13 weeks become two lines, ads and our own Instagram, by week start', () => {
    const series = weekSeries([{ start: '2026-12-05', ads: 3, own: 1 }, { start: '2026-12-12', ads: 5, own: 0 }]);
    assert.deepEqual(series.map((s) => s.label), ['Instagram ads', 'Our own Instagram']);
    assert.deepEqual(series[0].points, [{ x: '2026-12-05', y: 3 }, { x: '2026-12-12', y: 5 }]);
    assert.deepEqual(series[1].points.map((p) => p.y), [1, 0]);
    assert.deepEqual(weekSeries(undefined)[0].points, []);
});

test('a short name is small letters and dashes, at most 40 characters', () => {
    assert.equal(shortName('Spring Quilt Reel!'), 'spring-quilt-reel');
    assert.equal(shortName('  Café — table  '), 'cafe-table');
    assert.equal(shortName(''), '');
    assert.equal(shortName('a'.repeat(39) + ' b'), 'a'.repeat(39));
    assert.equal(shortName(null), '');
});

test('the bio link goes to the home page, tagged as our own Instagram', () => {
    assert.equal(trackedLink('ridhiblockprint.com', { campaign: 'bio' }),
        'https://ridhiblockprint.com/?utm_source=instagram&utm_medium=social&utm_campaign=bio');
});

test('a post link keeps the shop page typed, adds the post short name and format, and replaces old tags', () => {
    const link = trackedLink('cottonprintclub.com', {
        campaign: 'Spring quilt Reel', content: 'reel',
        page: 'https://cottonprintclub.com/products/quilt?variant=12&utm_source=facebook&fbclid=x',
    });
    const url = new URL(link);
    assert.equal(url.pathname, '/products/quilt');
    assert.equal(url.searchParams.get('variant'), '12');
    assert.equal(url.searchParams.get('utm_source'), 'instagram');
    assert.equal(url.searchParams.get('utm_campaign'), 'spring-quilt-reel');
    assert.equal(url.searchParams.get('utm_content'), 'reel');
    assert.equal(url.searchParams.getAll('utm_source').length, 1);
});

test('a page on another site, or no address at all, links to our home page instead', () => {
    assert.equal(new URL(trackedLink('ridhiblockprint.com', { campaign: 'x', page: 'https://evil.example/products/quilt' })).pathname, '/');
    assert.equal(new URL(trackedLink('ridhiblockprint.com', { campaign: 'x', page: 'not a link' })).host, 'ridhiblockprint.com');
    assert.equal(new URL(trackedLink('ridhiblockprint.com', { campaign: 'x', page: '/collections/quilts' })).pathname, '/collections/quilts');
    const www = new URL(trackedLink('ridhiblockprint.com', { campaign: 'x', page: 'https://www.ridhiblockprint.com/products/quilt' }));
    assert.equal(www.host, 'ridhiblockprint.com', 'the www. address is our shop');
    assert.equal(www.pathname, '/products/quilt');
    assert.equal(new URL(trackedLink('ridhiblockprint.com', { campaign: 'x', page: 'https://www.evil.example/products/quilt' })).pathname, '/');
});

test('no link without a shop or a campaign word', () => {
    assert.equal(trackedLink('', { campaign: 'bio' }), '');
    assert.equal(trackedLink('ridhiblockprint.com', { campaign: '!!' }), '');
});

test('Sales is one of the Instagram pages the address can open', () => {
    assert.ok(PAGE_TABS.includes('sales'));
});

/* -------------------------------------------- sales from our own links (owner, 21 Dec 2026; instagram-look.md, phase D) */
const salesSource = readFileSync(new URL('../src/components/instagramSales.jsx', import.meta.url), 'utf8');

test('a format tag reads as words, and links without a post format are named as such', () => {
    assert.equal(formatName('reel'), 'Reel');
    assert.equal(formatName('static-post'), 'Static post');
    assert.equal(formatName(''), NO_FORMAT_NAME);
    assert.equal(formatName(null), NO_FORMAT_NAME);
    assert.equal(formatName('-'), NO_FORMAT_NAME);
});

test('a link is named the way the team knows it', () => {
    assert.equal(linkName('bio'), 'Bio link');
    assert.equal(linkName('story'), 'Story link');
    assert.equal(linkName('spring-quilt-reel'), 'spring-quilt-reel');
    assert.equal(linkName(''), 'Untitled link');
});

test('the links card comes only with the new look and reads nothing until it is opened', () => {
    assert.match(salesSource, /\{look \? <FromOurLinks brand=\{brand\} period=\{d\.period\}\/> : null\}/);
    assert.match(salesSource, /useApi\(open \? `\/instagram\/sales\/links\$\{qs\(\{ brand, period \}\)\}` : null\)/);
});
