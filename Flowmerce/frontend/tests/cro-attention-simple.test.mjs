// Run with: node --test tests/cro-attention-simple.test.mjs   (from the frontend folder; no packages needed)
// CRO Page attention for someone who knows nothing about it (owner, 25 Dec 2026; docs/plans/cro-attention-simple.md): the
// answer in one sentence, the three questions, which pages need a look and why, and the words in the table (lib/cro.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { attentionAnswer, attentionChecks, attentionName, attentionResult, attentionRows, attentionTiles, attentionTodo, likeIt } from '../src/lib/cro.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const none = { quick_backs: null, rage_clicks: null, dead_clicks: null };
const same = { quick_backs: 'same', rage_clicks: 'same', dead_clicks: 'same' };
const few = { quick_backs: 'too_few', rage_clicks: 'too_few', dead_clicks: 'too_few' };
const share = (went, of) => ({ went, of, rate: of ? went / of : null });
const figs = (visits, quick, dead = 0) => ({ visits, problems: { quick_backs: share(quick, visits), rage_clicks: share(0, visits), dead_clicks: share(dead, visits), script_errors: share(visits, visits) } });
/** A page: its figures, the pages like it, and what changed. */
const page = (path, now, { kind = 'list', beside = none, was = null, verdict = 'same', problems = same, fewer = false } = {}) => ({ path, kind, fewer_now: fewer,
    devices: { all: now, mobile: figs(5, 1) }, beside: { all: beside, mobile: none }, ...(was ? { before: { all: was, mobile: figs(0, 0) }, change: { all: { verdict, problems }, mobile: { verdict: 'too_few', problems: few } } } : {}) });
const like = (rate, clear) => ({ ...none, quick_backs: { went: rate * 1000, of: 1000, rate, clear } });
const rowsOf = (pages, device = 'all') => attentionRows(pages, device, 30);

test('the pages to check come with the most visits lost first, not the highest share', () => {
    const rows = rowsOf([
        page('/small', figs(38, 26), { beside: like(0.2, true) }),          // 68%, 18 visits more than the pages like it
        page('/search', figs(278, 99), { beside: like(0.2, true) }),        // 36%, 43 more
        page('/finder', figs(59, 14), { kind: 'other', was: figs(41, 0), verdict: 'worse', problems: { ...same, quick_backs: 'worse' } }),   // 14 more
        page('/fine', figs(900, 180), { beside: like(0.2, false) }),
    ]);
    assert.deepEqual(attentionChecks(rows).map((r) => r.path), ['/search', '/small', '/finder']);
    const [s, , f] = attentionChecks(rows);
    assert.deepEqual([s.look[0].similar, s.look[0].before], [0.2, null]);
    assert.deepEqual([f.look[0].similar, f.look[0].before], [null, 0]);   // a rate of 0 before is a reason, not a missing one
});

test('a page worse on both counts shows both, and its biggest problem first', () => {
    const [r] = rowsOf([page('/a', figs(100, 40, 30), { beside: { ...like(0.3, true), dead_clicks: { went: 0, of: 1000, rate: 0, clear: true } },
        was: figs(100, 20), verdict: 'worse', problems: { ...same, quick_backs: 'worse' } })]);
    assert.deepEqual(r.look.map((l) => [l.k, Math.round(l.extra)]), [['dead_clicks', 30], ['quick_backs', 20]]);
    assert.deepEqual([r.look[1].similar, r.look[1].before], [0.3, 0.2]);
});

test('the answer: how many pages, what is wrong, on which device', () => {
    const back = rowsOf([page('/a', figs(100, 60), { beside: like(0.2, true) })]);
    assert.deepEqual([attentionAnswer(back, 'all').title, attentionAnswer(back, 'all').tone], ['1 page needs a look: visitors click, then come straight back', 'crit']);
    const dead = page('/b', figs(100, 0, 20), { beside: { ...none, dead_clicks: { went: 0, of: 1000, rate: 0, clear: true } } });
    assert.equal(attentionAnswer(rowsOf([dead]), 'all').title, '1 page needs a look: visitors click there and nothing happens');
    assert.equal(attentionAnswer([...back, ...rowsOf([dead])], 'desktop').title, '2 pages need a look on computers');
});

test('nothing to fix is said only when pages were judged', () => {
    const calm = [page('/a', figs(100, 20), { beside: like(0.2, false) })];
    assert.deepEqual(attentionAnswer(rowsOf(calm), 'all'), { tone: 'ok', title: 'Nothing to fix: no page stands out', sub: '1 of 1 page had enough visits to judge. None is clearly worse than the pages like it.' });
    const compared = [page('/a', figs(100, 20), { beside: like(0.2, false), was: figs(100, 20) })];
    assert.equal(attentionAnswer(rowsOf(compared), 'all').sub, '1 of 1 page had enough visits to judge. None is clearly worse than the pages like it, or than before.');
    const home = [page('/', figs(100, 20), { kind: 'home', was: figs(100, 20) }), page('/x', figs(10, 2))];   // no pages like it
    assert.equal(attentionAnswer(rowsOf(home), 'all').sub, '1 of 2 pages had enough visits to judge. None is clearly worse than before.');
    const few = attentionAnswer(rowsOf([...home, page('/y', figs(9, 1))]), 'all');   // 1 of 3 judged
    assert.deepEqual([few.tone, few.title], [null, 'No page stands out, but most have too few visits']);
    assert.equal(attentionAnswer(rowsOf(home), 'all').tone, 'ok');   // half is enough
    const quiet = attentionAnswer(rowsOf(compared, 'mobile'), 'mobile');
    assert.deepEqual([quiet.tone, quiet.title], [null, 'Too few visits on phones to say']);
});

const tot = (quick, dead, rage, of) => ({ quick_backs: { went: quick, of }, dead_clicks: { went: dead, of }, rage_clicks: { went: rage, of }, script_errors: { went: 0, of } });
const tiles = (d, rows = []) => Object.fromEntries(attentionTiles({ min_visits: 30, ...d }, 'all', rows).map((t) => [t.key, [t.answer, t.line]]));

test('the three questions are answered in words, with the days before', () => {
    const rows = rowsOf([page('/pages/size-finder', figs(59, 14), { kind: 'other', was: figs(41, 0), verdict: 'worse', problems: { ...same, quick_backs: 'worse' } }),
        page('/', figs(500, 50), { kind: 'home', was: figs(500, 100), verdict: 'better', problems: { ...same, quick_backs: 'better' } })]);
    const d = { totals: { all: tot(759, 6, 0, 4762) }, totals_before: { all: tot(1028, 8, 0, 5888) }, compare: { on: true }, counts: { all: { worse: 1, better: 1 } } };
    assert.deepEqual(tiles(d, rows), { find: ['16% come straight back', 'Before: 17%'], click: ['Almost never', '6 of 4,762 page visits'],
        change: ['1 worse, 1 better', 'Worse: Size finder. Better: Homepage.'] });
    assert.deepEqual(tiles({ ...d, counts: { all: { worse: 0, better: 0 } } }, rows).change, ['No', 'No page is clearly better or worse than before.']);
});

test('without earlier days, with real button trouble, or with no visits, the questions do not guess', () => {
    const d = { totals: { all: tot(20, 1, 0, 100) }, totals_before: null, compare: { on: false }, counts: null };
    assert.deepEqual(tiles(d), { find: ['20% come straight back', '20 of 100 page visits'], click: ['Sometimes', '1 of 100 page visits'], change: ['Not compared', 'No earlier days to set these beside.'] });
    const named = rowsOf([page('/b', figs(100, 0, 20), { beside: { ...none, dead_clicks: { went: 0, of: 9000, rate: 0, clear: true } } })]);
    assert.deepEqual(tiles({ ...d, totals: { all: tot(0, 20, 3, 9100) } }, named).click, ['On 1 page', '20 of 9,100 page visits; 3 clicked one spot again and again']);
    // a quiet device: nothing is claimed from 29 visits, and no judged page is not "No"
    const quiet = tiles({ ...d, totals: { all: tot(6, 0, 0, 29) }, totals_before: { all: tot(1, 0, 0, 29) }, compare: { on: true }, counts: { all: { worse: 0, better: 0 } } });
    assert.deepEqual(quiet, { find: ['Too few visits to say', '6 of 29 page visits'], click: ['Too few visits to say', '0 of 29 page visits'], change: ['Too few visits to say', 'No page has enough visits on both sides.'] });
    assert.deepEqual(attentionTiles({ totals: null }, 'all', []), []);
});

test('more than two changed pages: the two biggest changes are named, the rest counted', () => {
    const w = (path, now) => page(path, figs(100, now), { was: figs(100, 10), verdict: 'worse', problems: { ...same, quick_backs: 'worse' } });
    const d = { totals: { all: tot(0, 0, 0, 400) }, totals_before: null, compare: { on: true }, counts: { all: { worse: 4, better: 0 } } };
    assert.deepEqual(tiles(d, rowsOf([w('/a', 30), w('/b', 60), w('/c', 40), w('/d', 50)])).change, ['4 worse', 'Worse: B, D and 2 more.']);
});

test('the table says each page in a word or two', () => {
    const say = (p) => attentionResult(rowsOf([p])[0]);
    assert.deepEqual(say(page('/a', figs(100, 60), { beside: like(0.2, true) })), { text: 'Needs a look', tone: 'crit' });
    assert.deepEqual(say(page('/a', figs(100, 60), { beside: like(0.2, true), was: figs(100, 90), verdict: 'better', problems: { ...same, quick_backs: 'better' } })).text, 'Needs a look');
    assert.deepEqual(say(page('/a', figs(100, 5), { was: figs(100, 40), verdict: 'better', problems: { ...same, quick_backs: 'better' } })), { text: 'Got better', tone: 'ok' });
    assert.equal(say(page('/a', figs(100, 20), { beside: like(0.2, false) })).text, 'Nothing unusual');
    assert.equal(say(page('/', figs(100, 20), { kind: 'home', was: figs(100, 20) })).text, 'Nothing unusual');
    // only its rage and dead clicks were compared: its coming back was not
    assert.equal(say(page('/', figs(100, 60), { kind: 'home', was: figs(100, 20), problems: { ...same, quick_backs: 'too_few' } })).text, 'Nothing to compare with');
    const base = figs(60, 20);
    base.problems.quick_backs = share(18, 26);   // 60 visits, but Clarity counted 26 for coming back
    assert.equal(say(page('/', base, { kind: 'home', was: figs(100, 20) })).text, 'Too few visits to say');
    assert.equal(say(page('/', figs(100, 20), { kind: 'home' })).text, 'Nothing to compare with');
    assert.equal(say(page('/', figs(100, 20), { kind: 'home', was: figs(0, 0), verdict: 'new', problems: few })).text, 'New page');
    assert.equal(say(page('/a', figs(29, 20))).text, 'Too few visits to say');
    assert.equal(say(page('/a', figs(5, 1), { was: figs(500, 1), fewer: true })).text, 'Fewer visits now');
});

test('names, the pages set beside and the advice fit the kind of page', () => {
    assert.deepEqual(['/search', '/', '/collections/round-tablecloths', '/collections/all'].map(attentionName), ['Search results', 'Homepage', 'Round tablecloths', 'All products (all)']);
    assert.deepEqual([likeIt('list', 'quick_backs'), likeIt('product', 'quick_backs'), likeIt('list', 'dead_clicks')], ['Other product lists', 'Other product pages', 'All other pages']);
    assert.match(attentionTodo('list', '/search', 'quick_backs'), /^Search your 5 most common words/);
    assert.match(attentionTodo('list', '/collections/a', 'quick_backs'), /open the first 5 products/);
    assert.match(attentionTodo('product', '/products/a', 'quick_backs'), /on a phone and try its links and photos/);
    assert.match(attentionTodo('list', '/search', 'quick_backs', 'desktop'), /on a computer\./);
    assert.match(attentionTodo('list', '/search', 'dead_clicks'), /^Open the click map/);
});

test('the demo shows two pages to check, on phones too, and its totals add up', async () => {
    resetDemo();
    const d = await demoRequest('GET', '/cro/page-attention?brand=ridhi');
    for (const device of ['all', 'mobile']) assert.equal(attentionChecks(attentionRows(d.pages, device, d.min_visits)).length, 2, device);
    assert.equal(d.totals.all.quick_backs.went, d.pages.reduce((n, p) => n + p.devices.all.problems.quick_backs.went, 0));
});
