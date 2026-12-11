// Run with: node --test tests/cro-homepage.test.mjs   (from the frontend folder; no packages needed)
// CRO Homepage ideas, phase 1 (owner, 11 Dec 2026; docs/plans/cro-homepage-ideas.md): the sidebar page, the words the
// view uses (lib/cro.js) and the demo answers in the same shape as /api/cro/homepage-ideas and /api/cro/homepage-sites.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { HOMEPAGE_DEVICES, HOMEPAGE_STATUS, TABS, homepageFigures, sectionName } from '../src/lib/cro.js';
import { NAV, tabLabel } from '../src/lib/routes.mjs';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);

test('Homepage ideas is its own CRO page, right after Page attention', () => {
    const items = NAV.find((e) => e.id === 'cro').items.map((i) => i.tab);
    assert.equal(items[items.indexOf('attention') + 1], 'homepage');
    assert.equal(tabLabel('/cro', 'homepage'), 'Homepage ideas');
    assert.ok(TABS.some((t) => t.key === 'homepage')); // the link does not fall back to the Overview
});

test('a section reads in plain words: the top bar, known kinds, an app block, or its own words', () => {
    assert.equal(sectionName({ role: 'top_bar', kind: 'announcement-bar' }), 'Top bar');
    assert.equal(sectionName({ role: 'section', kind: 'best_sellers' }), 'Best sellers');
    assert.equal(sectionName({ role: 'section', kind: 'review-cards' }), 'Reviews');
    assert.equal(sectionName({ role: 'section', kind: 'static_primary_hero' }), 'Hero');
    assert.equal(sectionName({ role: 'section', kind: '1773663127dc24ddf4' }), 'App block');
    assert.equal(sectionName({ role: 'section', kind: 'b8df6134-366e-4a80-bd20-5be906a434f1' }), 'App block');
    assert.equal(sectionName({ role: 'section', kind: 'shop_the_look' }), 'Shop the look');
    assert.equal(sectionName({ kind: '' }), 'App block');
    assert.equal(sectionName({ headings: ['Old'] }), 'App block'); // a gone section with no kind
});

test('every status but a good read says something', () => {
    assert.equal(HOMEPAGE_STATUS.read, null);
    for (const k of ['refused', 'not_readable', 'failed', 'not_read_yet']) assert.ok(HOMEPAGE_STATUS[k].length > 10, k);
    assert.deepEqual(HOMEPAGE_DEVICES.map((d) => d.key), ['mobile', 'desktop']);
});

test('the figures for a device come from GA4 and Clarity; missing parts are null, never 0', () => {
    const figures = {
        ga4: { visits: { mobile: { home_rate: 0.0557, store_rate: 0.0295, home_visits: 3251 } }, next: { mobile: { pages: [{ path: '/q', share: 0.2 }] } } },
        clarity: { devices: { mobile: { visits: 85, scroll: 17.8, problems: { quick_backs: { rate: 0.18 }, script_errors: { rate: 0.68 } } }, desktop: { visits: 0, scroll: null, problems: {} } } },
    };
    const m = homepageFigures(figures, 'mobile');
    assert.deepEqual([m.homeRate, m.storeRate, m.homeVisits, m.scroll, m.quickBacks, m.scriptErrors], [0.0557, 0.0295, 3251, 17.8, 0.18, 0.68]);
    assert.equal(m.next.length, 1);
    const d = homepageFigures(figures, 'desktop');
    assert.deepEqual([d.homeRate, d.scroll, d.quickBacks, d.next.length], [null, null, null, 0]); // no Clarity visits: no figures
    const none = homepageFigures(null, 'mobile');
    assert.deepEqual([none.homeRate, none.scroll, none.next.length], [null, null, 0]);
});

test('the demo page answers in one request with ours first, then the watched brands', async () => {
    resetDemo();
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(d.sites[0].is_ours, true);
    assert.deepEqual(d.sites.slice(1).map((s) => s.site), d.watch.sites);
    assert.ok(d.sites.every((s) => Array.isArray(s.sections) && Array.isArray(s.removed)));
    assert.ok(d.figures.ga4.next.mobile.pages.length > 0);
    assert.ok(d.sites.some((s) => s.sections.some((x) => x.mark === 'new')));
    assert.ok(d.sites.every((s) => !/brooklinen|robshaw|heather/i.test(s.site))); // made-up brands in the demo
});

test('saving the watched brands in the demo cleans the addresses and changes the page', async () => {
    resetDemo();
    const saved = await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['https://www.Rival-Two.example/x', 'rival-two.example'] });
    assert.deepEqual(saved.sites, ['rival-two.example']);
    assert.equal(saved.saved, true);
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.deepEqual(d.sites.map((s) => s.site), ['ridhi.example', 'rival-two.example']);
});
