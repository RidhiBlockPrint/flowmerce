// Run with: node --test tests/cro-homepage.test.mjs   (from the frontend folder; no packages needed)
// CRO Homepage ideas, phase 1 (owner, 11 Dec 2026; docs/plans/cro-homepage-ideas.md): the sidebar page, the words the
// view uses (lib/cro.js) and the demo answers in the same shape as /api/cro/homepage-ideas and /api/cro/homepage-sites.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { HOMEPAGE_DEVICES, HOMEPAGE_STATUS, TABS, attentionEmpty, checkText, gapCount, gapsText, homepageFigures, ideasByMark, linkedFrom, offerLines, offerTags, offersCompareText, pageName, sectionName, signalWhere, weeklyText } from '../src/lib/cro.js';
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

// ----------------------------------------------------------------------------- Offers calendar (owner, 12 Dec 2026)
const none = { pct: null, pct_up_to: false, product_pct: null, dollars_off: null, free_ship: false, free_ship_over: null, codes: [], deadline: null, events: [], sale: false };

test('a calendar cell shows the main discount first, then free shipping', () => {
    assert.deepEqual(offerLines({ ...none, pct: 70, pct_up_to: true, free_ship: true, free_ship_over: 0 }), ['Up to 70% off', 'Free shipping, all orders']);
    assert.deepEqual(offerLines({ ...none, pct: 25, free_ship: true, free_ship_over: 100 }), ['25% off', 'Free shipping over $100']);
    assert.deepEqual(offerLines({ ...none, dollars_off: 135 }), ['$135 off']);
    assert.deepEqual(offerLines({ ...none, product_pct: 47, sale: true }), ['Some products 47% off']); // never as store-wide
    assert.deepEqual(offerLines({ ...none, sale: true, free_ship: true }), ['Sale', 'Free shipping']);
    assert.deepEqual(offerLines(none), []);
    assert.deepEqual(offerLines(null), []);
});

test('the tags under a cell: events, the deadline, then codes', () => {
    assert.deepEqual(offerTags({ ...none, events: ['Gift guide'], deadline: 'Ends soon', codes: ['XMAS15'] }), ['Gift guide', 'Ends soon', 'Code XMAS15']);
    assert.deepEqual(offerTags(null), []);
});

test('the comparison line sets ours against the watched brands', () => {
    const c = { week: '2026-12-07', ours_pct: 70, ours_free_ship: true, ours_free_ship_over: 0, theirs_read: 6, theirs_pct: [25, 40], theirs_with_pct: 2, theirs_with_free_ship: 4, theirs_free_ship_over: [100, 250] };
    assert.equal(offersCompareText(c), 'Biggest discount: ours 70%, theirs 25%–40% (2 of 6 brands). Free shipping: ours on every order; theirs 4 of 6 brands, minimum $100–$250.');
    assert.equal(offersCompareText({ ...c, ours_pct: null, theirs_pct: [40, 40], theirs_with_pct: 1, ours_free_ship: false, ours_free_ship_over: null, theirs_with_free_ship: 0, theirs_free_ship_over: null }),
        'Biggest discount: ours none shown, theirs 40% (1 of 6 brands). Free shipping: ours none shown; theirs none shown.');
});

test('free shipping words: a minimum, no minimum shown, and every order', () => {
    const c = { ours_pct: 70, theirs_read: 6, theirs_pct: null, theirs_with_pct: 0 };
    const ship = (x) => offersCompareText({ ...c, ...x }).split('Free shipping: ')[1];
    // the live week of 7 Dec 2026: Ridhi says "Free Worldwide Shipping" with no minimum; theirs run from every order to $250
    assert.equal(ship({ ours_free_ship: true, ours_free_ship_over: null, theirs_with_free_ship: 6, theirs_free_ship_over: [0, 250] }),
        'ours yes, no minimum shown; theirs 6 of 6 brands, minimum $0–$250.');
    assert.equal(ship({ ours_free_ship: true, ours_free_ship_over: 100, theirs_with_free_ship: 2, theirs_free_ship_over: [0, 0] }),
        'ours over $100; theirs 2 of 6 brands, on every order.');
    assert.equal(ship({ ours_free_ship: true, ours_free_ship_over: 0, theirs_with_free_ship: 3, theirs_free_ship_over: [150, 150] }),
        'ours on every order; theirs 3 of 6 brands, minimum $150.');
    assert.equal(ship({ ours_free_ship: false, ours_free_ship_over: null, theirs_with_free_ship: 1, theirs_free_ship_over: null }),
        'ours none shown; theirs 1 of 6 brands.');
    assert.equal(offersCompareText({ ...c, theirs_read: 0 }), null); // no brand read: no comparison
    assert.equal(offersCompareText(null), null);
});

test('the demo calendar answers 12 weeks for ours and the watched brands', async () => {
    resetDemo();
    const page = await get('/cro/homepage-ideas?brand=ridhi');
    const d = await get('/cro/homepage-offers?brand=ridhi');
    assert.equal(d.weeks.length, 12);
    assert.deepEqual(d.sites.map((s) => s.site), page.sites.map((s) => s.site));
    assert.equal(d.weeks.at(-1), page.figures_week);
    assert.ok(d.sites.every((s) => d.weeks.every((w) => s.cells[w])));
    assert.equal(d.compare.week, d.weeks.at(-1));
    assert.ok(d.sites.some((s) => Object.values(s.cells).some((c) => c.status === 'failed' && c.offers === null)));
});

// ----------------------------------------------------------------------------- They do it, we don't (owner, 12 Dec 2026)
test('where a signal was seen: the top bar or the section number', () => {
    assert.equal(signalWhere({ words: 'Order by Dec 14', at: 1, top_bar: true }), 'in the top bar');
    assert.equal(signalWhere({ words: 'Big sale', at: 3, top_bar: false }), 'near the top of the page');
    assert.equal(signalWhere({ words: 'Shop the look', at: 4, top_bar: false }), 'further down the page');
});

test('the gap card says how many brands were read and how many things we do not show', () => {
    assert.equal(gapsText(null), null);
    assert.equal(gapsText({ read: 0, ours_read: true, gaps: 0 }), null); // nothing read: no card
    assert.equal(gapsText({ read: 6, ours_read: true, gaps: 7 }), "We checked 6 competitor homepages. They do 7 things that we don't.");
    assert.equal(gapsText({ read: 1, ours_read: true, gaps: 1 }), "We checked 1 competitor homepage. They do 1 thing that we don't.");
    assert.equal(gapsText({ read: 3, ours_read: true, gaps: 0 }), "We checked 3 competitor homepages. They do nothing on this list that we don't.");
    assert.match(gapsText({ read: 3, ours_read: false, gaps: 0 }), /our own homepage could not be checked/);
    assert.equal(gapCount({ brands: [{}, {}, {}, {}] }, 10), '4 of 10 brands do this');
    assert.equal(gapCount({ brands: [{}] }, 1), '1 of 1 brand does this');
    assert.equal(gapCount({ brands: [] }, 1), '0 of 1 brand do this');
});

test('the demo page carries the gap count in the same answer, gaps first, only watched brands', async () => {
    resetDemo(); // the demo keeps a saved watch list, so set the three demo brands first
    await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['rival-one.example', 'rival-two.example', 'big-brand.example'] });
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    const g = d.gaps;
    assert.equal(g.read, 3);
    assert.equal(g.gaps, g.rows.filter((r) => r.gap).length);
    assert.ok(g.gaps > 0);
    assert.ok(g.rows.slice(0, g.gaps).every((r) => r.gap)); // what they show and we don't comes first
    assert.ok(g.rows.every((r) => r.brands.every((b) => d.watch.sites.includes(b.site) && b.words && b.at)));
    await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['rival-two.example'] });
    const one = (await get('/cro/homepage-ideas?brand=ridhi')).gaps;
    assert.equal(one.read, 1);
    assert.ok(one.rows.every((r) => r.brands.every((b) => b.site === 'rival-two.example')));
    assert.equal(one.rows.find((r) => r.key === 'order_by').gap, false); // only big-brand showed it
});

test('the watch list can take brands from the competitor list (demo), and holds up to 12', async () => {
    resetDemo();
    const s = await get('/cro/homepage-sites/suggest?brand=ridhi');
    assert.ok(s.brands.length > 0 && s.brands.every((b) => b.name && /\.example$/.test(b.site)));
    assert.equal(typeof s.no_website, 'number');
    assert.equal(s.off, null);
    const many = Array.from({ length: 14 }, (_, i) => `rival-${i}.example`);
    const saved = await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: many });
    assert.equal(saved.max, 12);
    assert.equal(saved.sites.length, 12);
});

test('a next page reads in words, with the parts of our homepage that link to it', () => {
    assert.equal(pageName('/collections/rectangle-tablecloths'), 'Rectangle tablecloths');
    assert.equal(pageName('/products/dark-salmon-pink-quilt'), 'Dark salmon pink quilt');
    assert.equal(pageName('/search'), 'Search');
    assert.equal(pageName('/collections'), 'All collections');
    assert.equal(pageName('/blogs/news/how-to-wash-linens'), 'Blog: How to wash linens');
    assert.equal(pageName('/'), 'Homepage');
    assert.equal(pageName('/collections/50%-off'), '50% off'); // a malformed % does not break the page
    assert.equal(pageName('/products/' + 'x'.repeat(90)).length, 70);
    assert.equal(linkedFrom([]), null);
    assert.equal(linkedFrom([{ at: 2, top_bar: false, name: 'Main photo' }, { at: 1, top_bar: true, name: 'Top bar' }, { at: 9, top_bar: false, name: 'Journal' }]),
        'Main photo (near the top of the page), Top bar (in the top bar), Journal (further down the page)');
});

test('the visitors card says why it is empty, and the demo fills it', async () => {
    assert.match(attentionEmpty(null), /Not read yet/);
    assert.match(attentionEmpty({ state: 'no_read' }), /has not been read yet/);
    assert.match(attentionEmpty({ state: 'no_links' }), /next weekly read/);
    assert.match(attentionEmpty({ state: 'no_ga4' }), /GA4/);
    assert.equal(attentionEmpty({ state: 'ok' }), null);
    resetDemo();
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(attentionEmpty(d.attention), null);
    const phone = d.attention.devices.mobile;
    assert.ok(phone.pages.length > 0 && phone.pages.some((p) => !p.parts.length)); // one page from the menu
    assert.ok(phone.quiet.every((q) => q.name && q.at > 0));
});

test('a homepage change reads where its 14-day check stands', () => {
    assert.equal(checkText(null), null);
    assert.match(checkText({ day: 0, days: 14, ready: false }), /starts tomorrow and runs 14 days/);
    assert.equal(checkText({ day: 5, days: 14, ready: false }), 'Checking: day 5 of 14.');
    assert.match(checkText({ day: 14, days: 14, ready: true }), /finished\. See the result in Experiments/);
});

test('the weekly order rate reads before and after, or when the after figure comes', () => {
    const side = (rate) => ({ devices: { mobile: { rate, visits: 3000 } } });
    assert.equal(weeklyText({ before: null, after: null }, 'mobile', '12 Jan'), null);
    assert.equal(weeklyText({ before: side(0.0557), after: null }, 'mobile', '12 Jan 2027'),
        'Before: 5.6% of homepage visits ordered. After: comes with the weekly read of 12 Jan 2027.');
    assert.equal(weeklyText({ before: side(0.0557), after: side(0.0612) }, 'mobile', 'x'),
        'Before: 5.6% of homepage visits ordered. After: 6.1% (+0.5 points).');
    assert.match(weeklyText({ before: side(0.06), after: side(0.05) }, 'mobile', 'x'), /\(-1\.0 points\)/);
    assert.match(weeklyText({ before: side(0), after: side(0) }, 'mobile', 'x'), /Before: 0\.0%.*\(\+0\.0 points\)/);
    assert.equal(weeklyText({ before: side(0.05), after: null }, 'desktop', 'x'), null); // no computer figure
});

test('marked ideas leave the list: done goes to Changes we made, not for us to its own fold', async () => {
    const rows = [{ key: 'a', gap: true }, { key: 'b', gap: true }, { key: 'c', gap: true }, { key: 'd', gap: false }];
    const got = ideasByMark(rows, { b: { state: 'done' }, c: { state: 'not_for_us' }, d: { state: 'not_for_us' } });
    assert.deepEqual(got.toTry.map((r) => r.key), ['a']);
    assert.deepEqual(got.notForUs.map((r) => r.key), ['c']); // d is not an idea: we already do it
    assert.deepEqual(ideasByMark(rows, undefined).toTry.map((r) => r.key), ['a', 'b', 'c']);
    resetDemo();
    // an earlier test saves 12 made-up brands; watch the demo's three again so its ideas show
    await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['rival-one.example', 'rival-two.example', 'big-brand.example'] });
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.ok(ideasByMark(d.gaps.rows, d.marks).toTry.some((r) => r.key === 'gift_guide'));
    assert.equal(d.changes.length, 1);
    assert.equal(d.changes[0].check.days, 14);
    assert.match(checkText(d.changes[0].check), /Checking: day \d+ of 14/);
    assert.ok(weeklyText(d.changes[0].weekly, 'mobile', 'x'));
    const saved = await demoRequest('POST', '/cro/homepage-ideas/mark?brand=ridhi', { key: 'gift_guide', state: 'done', live: d.changes[0].live, note: '' });
    assert.equal(saved.created, true);
    assert.equal(saved.mark.label, 'Gift guide');
    const after = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(after.changes.length, 2);
    assert.equal(ideasByMark(after.gaps.rows, after.marks).toTry.some((r) => r.key === 'gift_guide'), false);
    await demoRequest('POST', '/cro/homepage-ideas/mark?brand=ridhi', { key: 'gift_guide', state: 'undone' });
    const back = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(back.changes.length, 1);
    assert.ok(ideasByMark(back.gaps.rows, back.marks).toTry.some((r) => r.key === 'gift_guide'));
});
