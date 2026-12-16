// Run with: node --test tests/cro-drop-points.test.mjs   (from the frontend folder; no packages needed)
// CRO Drop points (8 Dec 2026): the demo answer has the server's shape (modules/cro/drop_funnel.py), and the screen's
// wording helpers say "fewer" and "more" the right way round.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';
import { DROP_STATE, DROP_STEPS, industryText, lostText, ordersVsUsual, seenGaps, seenSources } from '../src/lib/cro.js';
import { NAV, tabLabel } from '../src/lib/routes.mjs';

const get = (p) => demoRequest('GET', p);
const STEPS = ['viewed_product', 'added_to_cart', 'reached_checkout', 'completed_checkout'];

test('the store funnel has a card per step, each judged against our usual', async () => {
    resetDemo();
    const r = await get('/cro/drop-points?brand=ridhi');
    assert.deepEqual(r.store.steps.map((s) => s.key), STEPS);
    for (const s of r.store.steps) assert.ok(s.state in DROP_STATE, s.state);
    assert.ok(r.periods.usual.to < r.window.from && r.periods.last_year.to < r.periods.usual.from);
    assert.ok(r.store.seen.ads && r.store.seen.search);
});

test('pages come worst first: most orders lost against their usual, pages without a usual last', async () => {
    resetDemo();
    const last = (await get('/cro/drop-points?brand=ridhi')).window.to;
    const r = await get(`/cro/drop-points?brand=ridhi&from=${last.slice(0, 8)}01&to=${last}`);
    const lost = r.pages.map((p) => p.orders_lost).filter((v) => v !== null);
    assert.deepEqual(lost, [...lost].sort((a, b) => b - a));
    const quilts = r.pages[0];
    assert.equal(quilts.path, '/collections/quilts');   // the demo's made-up drop
    assert.equal(quilts.worst, 'added_to_cart');
    assert.ok(quilts.steps.find((s) => s.key === 'added_to_cart').lost > 0);
    assert.ok(r.pages.every((p) => p.visits.count >= r.min_visits));
});

test('one device has no Seen step: impressions are not split by device', async () => {
    resetDemo();
    const r = await get('/cro/drop-points?brand=ridhi&device=mobile');
    assert.equal(r.store.seen, undefined);
    assert.ok(r.pages.every((p) => p.seen === undefined));
    await assert.rejects(get('/cro/drop-points?brand=ridhi&device=phone'));
});

test('Next and Previous move by the page size the server gives', async () => {
    resetDemo();
    const r = await get('/cro/drop-points?brand=ridhi&offset=15');
    assert.equal(r.page_size, 15);
    assert.deepEqual([r.offset, r.pages.length], [15, 0]);
});

test('a source that could not be read is listed for the Updates drawer', async () => {
    resetDemo();
    const r = await get('/cro/drop-points?brand=cpc');
    assert.ok(r.missing.search);
    assert.equal(r.store.seen.search, null);
});

test('the Seen card says Google search covers blog pages only while only blog pages are read', () => {
    for (const searchPages of ['blogs', undefined]) {
        const search = seenSources(searchPages).find((s) => s.key === 'search');
        assert.match(search.label, /blog pages/i);
    }
    assert.deepEqual(seenSources('blogs').map((s) => s.key).sort(), ['ads', 'search']);
});

test('a Seen source without figures says why, never "no impressions" for figures it did not read', () => {
    const none = { search: null, ads: null };
    // the store, blog pages only, nothing stored here and Meta not set up: what the live check of 10 Dec 2026 showed
    assert.deepEqual(seenGaps({ seen: none, seenRead: { search: 'none_stored', ads: 'not_read' }, searchPages: 'blogs', device: 'all' }), [
        'Google search: only blog pages are read, and none are stored for these days.',
        'Meta ads: not read (the reason is in Updates).',
    ]);
    // every page read: nothing stored is said plainly, and a source that answered with no showings says so
    assert.deepEqual(seenGaps({ seen: none, seenRead: { search: 'none_stored', ads: 'read' }, searchPages: 'all', device: 'all' }), [
        'Google search: no figures stored for these days.',
        'Meta ads: no showings from ads with a saved link for these days.',
    ]);
    // an answer from before seen_read existed never claims the source was read
    assert.deepEqual(seenGaps({ seen: none, searchPages: 'all', device: 'all' }), [
        'Google search: no figures stored for these days.', 'Meta ads: no figures stored for these days.',
    ]);
});

test('a picked page: blog-only search says so on other pages, and a read source says none led here', () => {
    const read = { search: 'read', ads: 'read' };
    const none = { search: null, ads: null };
    assert.deepEqual(seenGaps({ seen: none, seenRead: read, searchPages: 'blogs', device: 'all', path: '/collections/quilts' }), [
        'Google search: only blog pages are read.', 'Meta ads: no showings from ads with a saved link led to this page.',
    ]);
    assert.equal(seenGaps({ seen: none, seenRead: read, searchPages: 'blogs', device: 'all', path: '/blogs/news/a' })[0],
        'Google search: no showings led to this page.');
    assert.equal(seenGaps({ seen: none, seenRead: read, searchPages: 'all', device: 'all', path: '/collections/quilts' })[0],
        'Google search: no showings led to this page.');
    // not read wins over blog-only: the reason in Updates is the one that matters
    assert.equal(seenGaps({ seen: none, seenRead: { search: 'not_read', ads: 'read' }, searchPages: 'blogs', device: 'all', path: '/' })[0],
        'Google search: not read (the reason is in Updates).');
});

test('Meta lines name ads with a saved link, the only ones counted, and blog-only search says so for the store', () => {
    const none = { search: null, ads: null };
    assert.deepEqual(seenGaps({ seen: none, seenRead: { search: 'read', ads: 'none_stored' }, searchPages: 'blogs', device: 'all' }), [
        'Google search: no showings on blog pages for these days.', 'Meta ads: no ad with a saved link to the store for these days.',
    ]);
    assert.equal(seenGaps({ seen: none, seenRead: { search: 'read', ads: 'none_stored' }, searchPages: 'all', device: 'all', path: '/' })[1],
        'Meta ads: no ad with a saved link to the store for these days.');
});

test('a source with figures gets no line, and one device gets only the device note', () => {
    const fig = { rate: 1, before: 100, state: 'usual' };
    assert.deepEqual(seenGaps({ seen: { search: fig, ads: fig }, seenRead: { search: 'read', ads: 'read' }, searchPages: 'all', device: 'all' }), []);
    assert.deepEqual(seenGaps({ seen: { search: fig, ads: null }, seenRead: { search: 'read', ads: 'not_read' }, searchPages: 'all', device: 'all' }),
        ['Meta ads: not read (the reason is in Updates).']);
    assert.deepEqual(seenGaps({ seen: undefined, seenRead: undefined, searchPages: 'all', device: 'mobile' }),
        ['Impressions are not split by device: pick All devices.']);
});

test('the demo answer says which Seen source was read, and only on all devices', async () => {
    resetDemo();
    assert.deepEqual((await get('/cro/drop-points?brand=cpc')).seen_read, { search: 'not_read', ads: 'read' });
    assert.equal((await get('/cro/drop-points?brand=ridhi&device=mobile')).seen_read, undefined);
});

test('the Seen card says plain Google search once every page is read', () => {
    const search = seenSources('all').find((s) => s.key === 'search');
    assert.equal(search.label, 'Google search');
    assert.equal(seenSources('all').find((s) => s.key === 'ads').label, 'Meta ads');
});

test('lost visits read the right way round', () => {
    assert.equal(lostText(348, DROP_STEPS.added_to_cart.unit), '348 fewer carts than usual');
    assert.equal(lostText(-1295, 'product views'), '1,295 more product views than usual');
    assert.equal(lostText(0, 'orders'), null);
    assert.equal(lostText(null, 'orders'), null);
    assert.equal(ordersVsUsual(8), '8 fewer');
    assert.equal(ordersVsUsual(-4), '4 more');
    assert.equal(ordersVsUsual(0), 'as usual');
    assert.equal(ordersVsUsual(null), '—');
});

test('Drop points has its own sidebar entry under CRO', () => {
    const cro = NAV.find((e) => e.id === 'cro');
    assert.equal(cro.groups.find((g) => g.id === 'drop').items[0].tab, 'drop-points');  // first of "Where they drop"
    assert.equal(tabLabel('/cro', 'drop-points'), 'Drop points');
});

test('an Industry line names what the published figure is a share of, with ours counted the same way', () => {
    assert.equal(industryText('added_to_cart', { industry: 5.9, ours: 8 }), 'Industry 5.9% of visits add to cart · ours 8.0%');
    assert.equal(industryText('visits', { industry: 1, ours: 3 }), 'Industry 1.0% of visits buy · ours 3.0%');
});

test('Bought leaves out ours, which is already the big number on its card', () => {
    assert.equal(industryText('completed_checkout', { industry: 44, ours: 60 }), 'Industry 44.0% of checkouts buy');
});

test('cards without a published figure get no Industry line', () => {
    assert.equal(industryText('reached_checkout', { industry: 1, ours: 1 }), null);
    assert.equal(industryText('added_to_cart', undefined), null);
});

test('the demo store gets three Industry lines on all devices and one on mobile, never on a page', async () => {
    resetDemo();
    const all = await get('/cro/drop-points?brand=ridhi');
    assert.deepEqual(Object.keys(all.store.industry).sort(), ['added_to_cart', 'completed_checkout', 'visits']);
    assert.match(all.industry_source.label, /Littledata/);
    assert.ok(all.pages.every((p) => !p.industry));
    const mobile = await get('/cro/drop-points?brand=ridhi&device=mobile');
    assert.deepEqual(Object.keys(mobile.store.industry), ['visits']);
    assert.equal(mobile.store.industry.visits.industry, 1.1);
    const tablet = await get('/cro/drop-points?brand=ridhi&device=tablet');
    assert.deepEqual(tablet.store.industry, {});
});

// ----- Phase 4 (9 Dec 2026): the Why of each page -------------------------------------------------------------------
import { DROP_VERDICT, DROP_WITNESSES, MEASURE_LABEL, measureText, stakeText } from '../src/lib/cro.js';

test('every page in the list carries its Why: verdict, three votes and money at stake', async () => {
    resetDemo();
    const r = await get('/cro/drop-points?brand=ridhi');
    for (const p of r.pages) {
        assert.ok(p.why.verdict in DROP_VERDICT, p.why.verdict);
        assert.deepEqual(Object.keys(p.why.votes), Object.keys(DROP_WITNESSES));
        assert.equal(p.why.money_cents === null, p.orders_lost === null);
    }
    const quilts = r.pages[0].why;
    assert.equal(quilts.verdict, 'drop_point');   // Shopify and GA4 both say worse; Clarity has too few days
    assert.equal(quilts.votes.clarity.vote, 'too_little');
    assert.ok(quilts.money_cents > 0 && quilts.cause);
});

test('a page nobody calls worse has no cause', async () => {
    resetDemo();
    const r = await get('/cro/drop-points?brand=ridhi');
    const calm = r.pages.find((p) => p.why.verdict === 'no_drop');
    assert.ok(calm);
    assert.equal(calm.why.cause, null);
});

test('the Updates notice says Clarity cannot vote yet', async () => {
    resetDemo();
    const r = await get('/cro/drop-points?brand=ridhi');
    assert.match(r.missing.clarity_votes, /2 of the 21 days/);
});

test('the page speed arrives with the one-page Why, and a slow phone page names its cause', async () => {
    resetDemo();
    const w = await get('/cro/drop-points/why?brand=ridhi&device=mobile&path=/collections/quilts');
    assert.equal(w.path, '/collections/quilts');
    assert.equal(w.why.speed, 'poor');
    assert.equal(w.why.cause.key, 'slow_on_phones');
    const all = await get('/cro/drop-points/why?brand=ridhi&path=/collections/quilts');
    assert.equal(all.why.cause.key, 'unclear');   // slow speed alone does not blame phones when all devices are shown
    await assert.rejects(get('/cro/drop-points/why?brand=ridhi&path=/nowhere'));
});

test('money at stake and the figures read plainly', () => {
    assert.equal(stakeText(null), '—');
    assert.equal(stakeText(0), 'none');
    assert.equal(stakeText(123400), '$1,234');
    assert.equal(measureText({ now: 0.5, usual: 5 }), '0.5% now · usual 5.0%');
    for (const k of ['orders', 'carts', 'engaged', 'rage_clicks', 'dead_clicks', 'quick_backs', 'script_errors']) assert.ok(MEASURE_LABEL[k], k);
});

test('the one-page Why names its own page, so a card never shows the previous page\'s answer', async () => {
    resetDemo();
    const a = await get('/cro/drop-points/why?brand=ridhi&path=/collections/quilts');
    const b = await get('/cro/drop-points/why?brand=ridhi&path=/collections/sale');
    assert.equal(a.path, '/collections/quilts');
    assert.equal(b.path, '/collections/sale');
    assert.notEqual(a.why.verdict, b.why.verdict);
});
