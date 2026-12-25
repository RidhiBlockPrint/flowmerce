// Run with: node --test tests/cro-page-clicks.test.mjs   (from the frontend folder; no packages needed)
// CRO > Page clicks (owner, 14 Dec 2026; docs/plans/cro-page-clicks.md): the words the screen uses, its place in the sidebar,
// its requests, its type size, and the demo answering in the shape of /api/cro/page-clicks.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';
import { CHANGE_VERDICT, TABS, aboutMoney, changeLine, changeMeaning, changeUnit, othersText, phoneText, rangeText } from '../src/lib/cro.js';
import { NAV, tabLabel } from '../src/lib/routes.mjs';

const get = (p) => demoRequest('GET', p);
const screen = readFileSync(new URL('../src/components/croPageClicks.jsx', import.meta.url), 'utf8');
const cro = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
const changes = readFileSync(new URL('../src/components/croPageChanges.jsx', import.meta.url), 'utf8');

test('the words: rates, ranges and money', () => {
    assert.equal(rangeText(4.7, 8.8), '95% range: 4.7% to 8.8%');
    assert.equal(rangeText(0, 3.7), '95% range: 0.0% to 3.7%');
    assert.equal(aboutMoney(123486), 'about $1,235');
    assert.equal(aboutMoney(49), 'about $0');
    assert.equal(aboutMoney(0), null);
    assert.equal(aboutMoney(null), null);
});

test('what a product page is compared with', () => {
    assert.equal(othersText('Tablecloths'), 'Other tablecloths');
    assert.equal(othersText('Pillow covers'), 'Other pillow covers');
    assert.equal(othersText('all products'), 'Other products');
});

test('the Phone and computer card stays when only the collections came back', () => {
    assert.match(screen, /\{d\.products \|\| d\.listings \? <Kinds p=\{d\.products\} l=\{d\.listings\} was=\{was\}\/> : null\}/);
    assert.match(screen, /\(p\?\.kinds \?\? \[\]\)/);
});

test('phone against computer, in words', () => {
    const side = (rate) => ({ views: 1000, rate, lo: rate - 1, hi: rate + 1 });
    assert.equal(phoneText({ desktop: side(8.6), mobile: side(7.7), phone: 'lower' }), 'Phone lower: 7.7% vs 8.6% on computer');
    assert.equal(phoneText({ desktop: side(2.0), mobile: side(6.5), phone: 'higher' }), 'Phone higher: 6.5% vs 2.0% on computer');
    assert.equal(phoneText({ desktop: side(3.0), mobile: side(3.2), phone: 'same' }), 'Phone and computer alike: 3.2% and 3.0%');
    assert.equal(phoneText({ desktop: side(3.0), mobile: side(3.2), phone: 'too_few' }), null);
    assert.equal(phoneText(undefined), null);
});

test('Page clicks sits under "Where they drop" in the sidebar and opens its own screen', () => {
    const keys = TABS.map((t) => t.key);
    assert.equal(keys.indexOf('clicks'), keys.indexOf('interest') + 1);
    assert.equal(tabLabel('/cro', 'clicks'), 'Page clicks');
    const item = NAV.find((e) => e.id === 'cro').groups.find((g) => g.id === 'drop').items.find((i) => i.tab === 'clicks');
    assert.equal(item.label, 'Page clicks');
    assert.match(cro, /tab === 'clicks' \? <PageClicks key=\{qs\(rq\)\} rq=\{rq\}\/>/);
});

test('the screen makes two requests, the days compared with apart, and keeps its type 15 px or more', () => {
    assert.equal(screen.match(/useApi\(/g).length, 2);
    assert.match(screen, /useApi\(`\/cro\/page-clicks\$\{qs\(rq\)\}`\)/);
    assert.match(screen, /rq\.compare === 'none' \? null : `\/cro\/page-clicks\/before\$\{qs\(rq\)\}`/);
    for (const m of screen.matchAll(/fontSize: (\d+)/g)) assert.ok(Number(m[1]) >= 15, `fontSize ${m[1]}`);
    assert.doesNotMatch(screen, /className="[^"]*\b(xs|small)\b/);
    // the days compared with never hold the page back
    assert.match(screen, /<LoadGateContext\.Provider value=\{null\}><Clicks [^]*function Clicks\([^]*page-clicks\/before/);
    // notes go to Updates through Notice, never a box of their own
    assert.match(screen, /<Notice key=\{k\} tone="info"/);
});

test('the demo answers in the shape of /api/cro/page-clicks', async () => {
    resetDemo();
    for (const brand of ['ridhi', 'cpc']) {
        const d = await get(`/cro/page-clicks?brand=${brand}`);
        assert.equal(d.days, 28);
        assert.equal(d.min_views, 100);
        assert.match(d.from, /^\d{4}-\d\d-\d\d$/);
        assert.ok(d.from < d.to);
        assert.deepEqual(d.notes, {});
        const p = d.products;
        for (const x of p.fix) {
            assert.equal(x.verdict, 'below');
            assert.ok(x.hi < x.yardstick, `${x.title}: the whole range is below its kind`);
            assert.ok(x.lost_cents > 0 && Number.isInteger(x.lost_cents));
            for (const k of ['desktop', 'mobile']) assert.ok('rate' in x.devices[k] && 'lo' in x.devices[k]);
        }
        for (const x of p.best) assert.ok(x.lo > x.yardstick && x.verdict === 'above');
        assert.ok(p.kinds.every((k) => ['lower', 'higher', 'same', 'too_few'].includes(k.devices.phone)));
        const l = d.listings;
        for (const x of l.fix) assert.ok(x.hi < l.collection_per_100 && x.missed_opens > 0);
        assert.equal(l.home.kind, 'home');
        assert.equal(l.search.kind, 'search');
    }
});

// ---------------------------------------------------------------- phase 2: "Did the fix work?" (owner, 16 Dec 2026)
const fig = (verdict, extra = {}) => ({ verdict, before: { views: 1745, hits: 299, rate: 17.1 }, after: { views: 1530, hits: 452, rate: 29.5 },
    shop_change: 1.3, expected: 17.3, days_after: 21, ...extra });

test('a change in words', () => {
    assert.equal(changeUnit('product'), 'of 100 views add to cart');
    assert.equal(changeUnit('collection'), 'product pages opened per 100 views');
    assert.equal(changeUnit('home'), 'product pages opened per 100 views');
    assert.equal(changeLine({ kind: 'collection', figures: fig('better') }), 'Before: 17.1, since: 29.5 product pages opened per 100 views.');
    assert.equal(changeLine({ kind: 'product', figures: fig('better', { after: { views: 0, hits: 0, rate: null } }) }), 'Before: 17.1, since: — of 100 views add to cart.');
    assert.equal(changeLine({ kind: 'product', figures: null }), null);
    assert.match(changeMeaning({ figures: fig('better') }, 100), /^Clearly better than before, even allowing for the whole shop \(\+1\.3% in the same days\)\. Keep it\.$/);
    assert.match(changeMeaning({ figures: fig('worse', { shop_change: -4.25 }) }, 100), /Clearly worse .*\(-4\.3% in the same days\)\. Think about undoing it\./);
    assert.equal(changeMeaning({ figures: fig('not_sure', { shop_change: 0 }) }, 100),
        'Not clearly different yet. The whole shop moved 0.0%, so about 17.3 was expected. It gets clearer as days pass.');
    assert.equal(changeMeaning({ figures: fig('too_early', { days_after: 4, after: { views: 1234, hits: 9, rate: 0.7 } }) }, 100),
        '4 days and 1,234 views since the change. A verdict needs a full week and 100 views.');
    assert.match(changeMeaning({ figures: null }, 100), /GA4 did not answer/);
    assert.equal(changeMeaning({ figures: fig('too_few', { before: { views: 80, hits: 3, rate: 3.8 } }) }, 100),
        'Only 80 views in the 28 days before the change: too few to compare with. Week by week still shows how it goes.');
    assert.deepEqual(Object.keys(CHANGE_VERDICT).sort(), ['better', 'not_sure', 'too_early', 'too_few', 'worse']);
});

test('the changes come in the one Page clicks request; Week by week only when opened', () => {
    assert.equal(screen.match(/useApi\(/g).length, 2);   // the days shown and the days compared with
    assert.match(screen, /<ChangesMade changes=\{d\.changes\} brand=\{brand\} minViews=\{d\.min_views\}\/>/);
    assert.match(screen, /<PageActions brand=\{brand\} page=\{`\/products\/\$\{String\(x\.handle\)\.toLowerCase\(\)\}`\} onSaved=\{onSaved\}\/>/);
    assert.match(screen, /<PageActions brand=\{brand\} page=\{x\.page\} onSaved=\{onSaved\}\/>/);
    assert.equal(changes.match(/useApi\(/g).length, 1);
    assert.match(changes, /function WeekByWeek[^]*useApi\(`\/cro\/page-clicks\/weeks\$\{qs\(\{ brand, page \}\)\}`\)/);
    // Week by week is drawn only after a click
    assert.match(changes, /\{open === 'weeks' \? <WeekByWeek brand=\{brand\} page=\{page\}\/> : null\}/);
    assert.match(changes, /\{open \? <WeekByWeek brand=\{brand\} page=\{page\}\/> : null\}/);
    // the mark: one change-log line with the page, for people who may change CRO; nothing on the store
    assert.match(changes, /api\.post\(`\/cro\/change-log\$\{qs\(\{ brand \}\)\}`, \{ page, change: note\.trim\(\), entry_date: day, area: 'theme' \}\)/);
    assert.match(changes, /\{canChange \? <Button onClick=\{\(\) => toggle\('changed'\)\}/);
    assert.match(changes, /disabled=\{!day \|\| !note\.trim\(\)\}/);
    for (const m of changes.matchAll(/fontSize: (\d+)/g)) assert.ok(Number(m[1]) >= 15, `fontSize ${m[1]}`);
});

test('the demo answers the changes, the weeks and a save with a page', async () => {
    resetDemo();
    for (const brand of ['ridhi', 'cpc']) {
        const d = await get(`/cro/page-clicks?brand=${brand}`);
        assert.ok(d.changes.length >= 2);
        for (const c of d.changes) {
            assert.ok(['better', 'worse', 'not_sure', 'too_early'].includes(c.figures.verdict));
            for (const k of ['views', 'hits', 'rate']) assert.ok(k in c.figures.before && k in c.figures.after);
            assert.match(c.date, /^\d{4}-\d\d-\d\d$/);
        }
        assert.ok(d.products.fix.every((x) => /^[a-z0-9-]+$/.test(x.handle)));
        const w = await get(`/cro/page-clicks/weeks?brand=${brand}&page=/collections/all`);
        assert.equal(w.weeks.length, 13);
        assert.ok(w.weeks.every((x) => new Date(`${x.from}T00:00:00Z`).getUTCDay() === 1), 'weeks start on Monday');
        assert.ok(w.weeks.at(-1).to <= d.to);
    }
    await assert.rejects(get('/cro/page-clicks/weeks?brand=ridhi&page=/cart'), /not a product/);
    const saved = await demoRequest('POST', '/cro/change-log?brand=ridhi', { page: '/Collections/All', change: 'Sorted by best selling' });
    assert.equal(saved.change, '[/collections/all] Sorted by best selling');
});

test('rates in %, as Meta Ads shows them, with ranges and long notes behind info marks (owner, 17 Dec 2026)', () => {
    assert.doesNotMatch(screen, /of 100`|per 100`|ofHundred/);
    assert.match(screen, /label: 'Add to cart rate', value: pct\(p\.rate, 1\)/);
    assert.match(screen, /label: 'Collection click rate', value: pct\(l\.collection_per_100, 1\)/);
    assert.match(screen, /label: 'Lost sales'/);
    assert.match(screen, /<InfoMark text=\{rangeText\(x\.lo, x\.hi\)\}\/>/);
    assert.match(screen, /<h2 style=\{BIG\.h2\}>Page clicks <InfoMark /);
});

test('the demo answers for the picked days and gives the rates of the days before', async () => {
    resetDemo();
    const d = await get('/cro/page-clicks?brand=ridhi');
    assert.equal(d.days, 28);
    const week = await get(`/cro/page-clicks?brand=ridhi&from=${d.to}&to=${d.to}`);
    assert.deepEqual([week.from, week.to, week.days], [d.to, d.to, 1]);
    const was = await get('/cro/page-clicks/before?brand=ridhi');
    assert.ok(was.to < d.from);
    for (const x of [...d.products.fix, ...d.products.best]) assert.ok(was.products.pages[x.handle] > 0, x.handle);
    for (const x of d.listings.fix) assert.ok(was.listings.pages[x.page] > 0, x.page);
    for (const k of d.products.kinds) assert.ok(was.products.kinds[k.category] > 0, k.category);
    assert.equal((await get('/cro/page-clicks/before?brand=ridhi&compare=none')).from, null);
});

test('too few views reads as too little data, never as "nothing is wrong"', () => {
    assert.match(screen, /p\.judged \? 'No product page is clearly below its kind\.' : TOO_LITTLE/);
    assert.match(screen, /l\.collections_judged \? 'No collection is clearly below the others\.' : TOO_LITTLE/);
});
