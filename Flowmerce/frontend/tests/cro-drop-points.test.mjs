// Run with: node --test tests/cro-drop-points.test.mjs   (from the frontend folder; no packages needed)
// CRO Drop points (8 Dec 2026): the demo answer has the server's shape (modules/cro/drop_funnel.py), and the screen's
// wording helpers say "fewer" and "more" the right way round.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';
import { DROP_STATE, DROP_STEPS, industryText, lostText, ordersVsUsual, seenGaps, seenSources, stepInfo } from '../src/lib/cro.js';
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
        'Google: no blog figures yet',
        'Meta: not read (see Updates)',
    ]);
    // every page read: nothing stored is said plainly, and a source that answered with no showings says so
    assert.deepEqual(seenGaps({ seen: none, seenRead: { search: 'none_stored', ads: 'read' }, searchPages: 'all', device: 'all' }), [
        'Google: no figures yet',
        'Meta: 0 impressions',
    ]);
    // an answer from before seen_read existed never claims the source was read
    assert.deepEqual(seenGaps({ seen: none, searchPages: 'all', device: 'all' }), [
        'Google: no figures yet', 'Meta: no figures yet',
    ]);
});

test('a picked page: blog-only search says so on other pages, and a read source says none led here', () => {
    const read = { search: 'read', ads: 'read' };
    const none = { search: null, ads: null };
    assert.deepEqual(seenGaps({ seen: none, seenRead: read, searchPages: 'blogs', device: 'all', path: '/collections/quilts' }), [
        'Google: blog pages only', 'Meta: 0 impressions to this page',
    ]);
    assert.equal(seenGaps({ seen: none, seenRead: read, searchPages: 'blogs', device: 'all', path: '/blogs/news/a' })[0],
        'Google: 0 impressions to this page');
    assert.equal(seenGaps({ seen: none, seenRead: read, searchPages: 'all', device: 'all', path: '/collections/quilts' })[0],
        'Google: 0 impressions to this page');
    // not read wins over blog-only: the reason in Updates is the one that matters
    assert.equal(seenGaps({ seen: none, seenRead: { search: 'not_read', ads: 'read' }, searchPages: 'blogs', device: 'all', path: '/' })[0],
        'Google: not read (see Updates)');
});

test('Meta lines name ads with a saved link, the only ones counted, and blog-only search says so for the store', () => {
    const none = { search: null, ads: null };
    assert.deepEqual(seenGaps({ seen: none, seenRead: { search: 'read', ads: 'none_stored' }, searchPages: 'blogs', device: 'all' }), [
        'Google: 0 impressions on blogs', 'Meta: no linked ads these days',
    ]);
    assert.equal(seenGaps({ seen: none, seenRead: { search: 'read', ads: 'none_stored' }, searchPages: 'all', device: 'all', path: '/' })[1],
        'Meta: no linked ads these days');
});

test('a source with figures gets no line, and one device gets only the device note', () => {
    const fig = { rate: 1, before: 100, state: 'usual' };
    assert.deepEqual(seenGaps({ seen: { search: fig, ads: fig }, seenRead: { search: 'read', ads: 'read' }, searchPages: 'all', device: 'all' }), []);
    assert.deepEqual(seenGaps({ seen: { search: fig, ads: null }, seenRead: { search: 'read', ads: 'not_read' }, searchPages: 'all', device: 'all' }),
        ['Meta: not read (see Updates)']);
    assert.deepEqual(seenGaps({ seen: undefined, seenRead: undefined, searchPages: 'all', device: 'mobile' }),
        ['Impressions: pick All devices']);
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
    assert.equal(lostText(348, DROP_STEPS.added_to_cart.unit), '▼ Worse than normal: 348 carts lost');
    assert.equal(lostText(-1295, 'product views'), '▲ Better than normal: 1,295 extra product views');
    assert.equal(lostText(1, 'orders'), '▼ Worse than normal: 1 order lost');
    assert.equal(lostText(0, 'orders'), null);
    assert.equal(lostText(null, 'orders'), null);
    assert.equal(ordersVsUsual(8), '8 fewer');
    assert.equal(ordersVsUsual(-4), '4 more');
    assert.equal(ordersVsUsual(0), 'same');
    assert.equal(ordersVsUsual(null), '—');
});

test('Drop points has its own sidebar entry under CRO', () => {
    const cro = NAV.find((e) => e.id === 'cro');
    assert.equal(cro.groups.find((g) => g.id === 'drop').items[0].tab, 'drop-points');  // first of "Where they drop"
    assert.equal(tabLabel('/cro', 'drop-points'), 'Drop points');
});

test('an Industry line names what the published figure is a share of, with ours counted the same way', () => {
    assert.equal(industryText('added_to_cart', { industry: 5.9, ours: 8 }), 'Industry 5.9% of sessions add to cart · ours 8.0%');
    assert.equal(industryText('visits', { industry: 1, ours: 3 }), 'Industry 1.0% of sessions buy · ours 3.0%');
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
import { DROP_VERDICT, DROP_WITNESSES, MEASURE_LABEL, MIN_HISTORY_DAYS, VOTE_LABEL, WITNESS_ASKS, comparedWords, pageAnswer, stakeText, stepText, stepsAnswer, verdictLabel, visitsText, witnessNote } from '../src/lib/cro.js';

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

test('the step cards use Meta Ads names, with what each counts behind the info mark (owner, 17 Dec 2026)', async () => {
    assert.deepEqual(Object.values(DROP_STEPS).map((x) => x.label), ['Product view rate', 'Add to cart rate', 'Checkout rate', 'Purchase rate']);
    const { readFileSync } = await import('node:fs');
    const src = readFileSync(new URL('../src/components/croDropPoints.jsx', import.meta.url), 'utf8');
    // under each number the step in counts, then normal and the verdict; last year and the industry only in the info mark
    assert.match(src, /<span className="s">\{stepText\(s\)\}<\/span>\r?\n\s*<Against s=\{s\}/);
    assert.match(src, /<span>Sessions <InfoMark /);
    assert.match(src, /<span>Impressions <InfoMark text=\{info\}\/><\/span>/);
    assert.doesNotMatch(src, /last year \{pct|Industry: |showings, not people\.<\/span>/);
});

test('a card\'s info mark: what it counts, last year, then the industry and the best fifth when published', () => {
    assert.equal(stepInfo('Product viewers who added to cart', '12.0%', 'added_to_cart', { industry: 5.9, ours: 8, top_fifth: 10 }),
        'Product viewers who added to cart. Same days last year: 12.0%. Industry 5.9% of sessions add to cart · ours 8.0%. The best fifth of stores: 10.0%.');
    assert.equal(stepInfo('Carts that reached checkout', '58.0%', 'reached_checkout', { industry: 1, ours: 1 }),
        'Carts that reached checkout. Same days last year: 58.0%.');   // no published figure for this card
    // no last year: the sentence is left out, never "last year: —"
    assert.equal(stepInfo('Sessions that opened a product page', '—', 'viewed_product', null), 'Sessions that opened a product page.');
    assert.equal(stepInfo('Visits to the store, 1,669 a day', '— a day', 'visits', null), 'Visits to the store, 1,669 a day.');
    assert.equal(stepInfo('Checkouts that became orders', '70.0%', 'completed_checkout', { industry: 44, ours: 60 }),
        'Checkouts that became orders. Same days last year: 70.0%. Industry 44.0% of checkouts buy.');
});

test('Purchase rate\'s info mark names its own source, the checkout benchmark, not the one above the cards', () => {
    const url = 'https://www.littledata.io/benchmarks/checkout-completion-rate';
    assert.match(stepInfo('Checkouts that became orders', '70.0%', 'completed_checkout', { industry: 44, ours: 60, url }), /Source: Littledata checkout completion benchmark\.$/);
    assert.doesNotMatch(stepInfo('Product viewers who added to cart', '12.0%', 'added_to_cart', { industry: 5.9, ours: 8, url: 'https://www.littledata.io/benchmarks/home' }), /Source:/);
});

// ----- Read in 5 seconds (owner, 25 Dec 2026): the answer first, counts beside each %, and "normal" explained ---------
const step = (key, count, before, rate, usual_rate, state, lost = null) => ({ key, count, before, rate, usual_rate, state, lost });

test('each step says its number in counts, and the answer above names the biggest drop', () => {
    const steps = [step('viewed_product', 464, 765, 60.7, 63, 'usual'), step('added_to_cart', 1079, 4640, 17, 13.8, 'better', -15), step('reached_checkout', 34, 79, 43, 58.5, 'worse', 12), step('completed_checkout', 18, 34, 52.9, 67.1, 'usual')];
    assert.deepEqual(steps.map(stepText), ['464 of 765 visits opened a product', '1,079 of 4,640 product viewers added to cart', '34 of 79 carts reached checkout', '18 of 34 checkouts became orders']);
    assert.deepEqual(stepsAnswer({ steps, worst: 'reached_checkout' }), { bad: true, text: 'Biggest drop: only 34 of 79 carts reached checkout (43.0%). Normal is 58.5%.' });
    assert.deepEqual(stepsAnswer({ steps: steps.slice(0, 2), worst: null }), { bad: false, text: 'No step is clearly worse than normal.' });
    // a drop before the visit is said too, never "no step is worse" above a red Impressions line
    const seen = { search: { state: 'usual' }, ads: { state: 'worse' } };
    assert.deepEqual(stepsAnswer({ steps: steps.slice(0, 2), worst: null, seen }), { bad: true, text: 'Biggest drop: a smaller share of Meta ads showings led to a visit than normal.' });
    assert.match(stepsAnswer({ steps, worst: 'reached_checkout', seen }).text, /^Biggest drop: only 34 of 79/);
});

test('with nothing to judge, the answer never says all is well', () => {
    const all = (state) => stepsAnswer({ steps: [step('viewed_product', 1, 3, 33, null, state), step('added_to_cart', 0, 1, 0, null, state)], worst: null });
    assert.deepEqual(all('too_little'), { bad: false, text: 'Too little data to compare' });
    assert.deepEqual(all('no_usual'), { bad: false, text: 'No normal figures to compare with' });
});

test('visits a day against normal: fewer, more, the same, none, and no past figures', () => {
    assert.deepEqual(visitsText({ per_day: 765, usual_per_day: 2025 }), { normal: 'Normal: 2,025 a day', change: '▼ 62% fewer than normal' });
    assert.deepEqual(visitsText({ per_day: 3, usual_per_day: 1.5 }), { normal: 'Normal: 1.5 a day', change: '▲ 100% more than normal' });
    assert.equal(visitsText({ per_day: 100, usual_per_day: 100.2 }).change, 'Same as normal');
    assert.equal(visitsText({ per_day: null, usual_per_day: 40 }).change, '▼ 100% fewer than normal');
    assert.deepEqual(visitsText({ per_day: 50, usual_per_day: null }), { normal: 'No normal figures to compare with', change: null });
});

test('a difference too small to be sure of reads "No clear change", never "as usual"', () => {
    assert.equal(DROP_STATE.usual.label, 'No clear change');
    assert.equal(VOTE_LABEL.usual, 'No clear change');
    for (const words of [DROP_STATE, VOTE_LABEL, MEASURE_LABEL, WITNESS_ASKS]) assert.doesNotMatch(JSON.stringify(Object.values(words)), /\busual\b/i);
    const src = readFileSync(new URL('../src/components/croDropPoints.jsx', import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    assert.doesNotMatch(src, /[>"' ][Uu]sual [{a-z(]|vs usual|than usual/);
    assert.match(src, /<span className="s strong">\{say\(verdictLabel\(why\)\)\}<\/span>/);
    assert.match(src, /Sales that may be lost: about/);   // one tool alone may have voted worse
    const view = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    assert.match(view, /<b>\{d\.normal \? 'Normal' : 'Before'\}<\/b> = \{d\.normal \? 'our average over the 28 days before \('/);
});

test('the picked page gets its verdict as a sentence, and no data is not "no drop"', () => {
    const why = (verdict, ...votes) => ({ verdict, votes: { shopify: { vote: votes[0] }, ga4: { vote: votes[1] }, clarity: { vote: votes[2] } } });
    assert.equal(pageAnswer(why('drop_point', 'worse', 'worse', 'usual')), 'This page has a problem: at least 2 tools say it is worse than normal.');
    assert.equal(pageAnswer(why('watch', 'worse', 'usual', 'usual')), 'Keep an eye on it: 1 tool says it is worse than normal.');
    assert.equal(pageAnswer(why('disagree', 'worse', 'better', 'usual')), 'Not sure: 1 tool says worse than normal, another says better.');
    assert.equal(pageAnswer(why('no_drop', 'usual', 'too_little', 'too_little')), 'No tool shows a clear drop in buying on this page.');
    assert.equal(pageAnswer(why('no_drop', 'too_little', 'too_little', 'too_little')), 'Not enough data yet to judge this page.');
    assert.equal(verdictLabel(why('no_drop', 'too_little', 'too_little', 'too_little')), 'Not enough data yet');   // the list says the same
    assert.equal(verdictLabel(why('no_drop', 'usual', 'too_little', 'too_little')), 'No clear drop');
    assert.equal(verdictLabel(why('drop_point', 'worse', 'worse', 'usual')), 'Drop point');
    assert.deepEqual(Object.keys(WITNESS_ASKS), Object.keys(DROP_WITNESSES));
});

test('a tool that cannot judge says why: no past days, too few of them, or too few visits', () => {
    assert.equal(witnessNote({ days: 0, vote: 'too_little' }), 'No past figures for this page.');
    assert.equal(witnessNote({ days: 16, vote: 'too_little' }), 'Has 16 past days; it needs 21 to judge.');
    assert.equal(witnessNote({ days: 21, vote: 'too_little' }), 'Too little data to compare.');
    assert.equal(witnessNote({ days: 21, vote: 'usual' }), null);
    const rule = readFileSync(new URL('../../src/flowmerce/modules/cro/drop_points.py', import.meta.url), 'utf8');
    assert.match(rule, new RegExp(`^MIN_HISTORY_DAYS = ${MIN_HISTORY_DAYS} `, 'm'));   // the server's own limit
});

/* "Compare to" on Drop points (owner, 25 Dec 2026): other days than the 28 before are "before", never "normal". */
test('with other days picked every sentence says "before"', () => {
    const say = (text) => comparedWords(text, false);
    assert.equal(comparedWords('Worse than normal', true), 'Worse than normal');
    assert.equal(say(null), null);
    assert.equal(say(DROP_STATE.worse.label), 'Worse than before');
    assert.equal(say(DROP_STATE.no_usual.label), 'No figures to compare with');
    assert.equal(say('Normal: 3.1%'), 'Before: 3.1%');
    assert.equal(say(visitsText({ per_day: 50, usual_per_day: 100 }).change), '▼ 50% fewer than before');
    const funnel = { worst: 'reached_checkout', steps: [{ key: 'reached_checkout', count: 34, before: 79, rate: 43, usual_rate: 60, state: 'worse' }] };
    assert.equal(say(stepsAnswer(funnel).text), 'Biggest drop: only 34 of 79 carts reached checkout (43.0%). Before, it was 60.0%.');
    // no part of the tab writes the word past the function
    const src = readFileSync(new URL('../src/components/croDropPoints.jsx', import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    for (const m of src.matchAll(/\b[Nn]ormal\b/g)) {
        const line = src.slice(src.lastIndexOf('\n', m.index) + 1, src.indexOf('\n', m.index));
        assert.ok(/say\(|normal[ ,)?}]/.test(line), line);
    }
    for (const fn of ['stepsAnswer', 'lostText', 'verdictLabel', 'pageAnswer']) assert.doesNotMatch(src, new RegExp(`\\{${fn}\\(`), fn);
});

test('a tool compared with fewer days needs fewer of them', () => {
    assert.equal(witnessNote({ days: 1, need: 1, vote: 'usual' }), null);
    assert.equal(witnessNote({ days: 1, need: 6, vote: 'too_little' }), 'Has 1 past day; it needs 6 to judge.');
});

test('the demo compares with the picked days', async () => {
    const usual = await get('/cro/drop-points?brand=ridhi&compare=usual');
    assert.equal(usual.normal, true);
    const day = usual.window.to;
    const week = await get(`/cro/drop-points?brand=ridhi&from=${day}&to=${day}&compare=previous`);
    assert.equal(week.normal, false);
    assert.equal(week.periods.usual.from, week.periods.usual.to);
    assert.ok(week.periods.usual.to < day);
});

test("a page's card never shows the answer of other dates or another comparison", () => {
    const view = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    assert.match(view, /const answer = picked && !w\.loading && !w\.error && w\.data\?\.path === picked\.path \? w\.data : null;/);
});
