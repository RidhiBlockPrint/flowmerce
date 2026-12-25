// Run with: node --test tests/cro-attention-changes.test.mjs   (from the frontend folder; no packages needed)
// CRO Page attention, Got worse / Got better (manager's request of 17 Dec 2026; docs/plans/cro-attention-changes.md):
// the words lib/cro.js gives the week-on-week comparison, the filter's order, the demo answer's shape and the screen's
// 15px text.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { attentionFilters, attentionRows, attentionWhy, changedText, compareLine, moveTone, pointsText, secondsMove, shortDay, verdictText } from '../src/lib/cro.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const SCREEN = readFileSync(new URL('../src/components/croAttention.jsx', import.meta.url), 'utf8');

test('the filter names each choice with its pages on the device picked', () => {
    const counts = { all: { worse: 2, better: 1 }, mobile: { worse: 0, better: 3 } };
    assert.deepEqual(attentionFilters(counts, 'mobile', 19).map((f) => f.label), ['All pages (19)', 'Got worse (0)', 'Got better (3)']);
    assert.deepEqual(attentionFilters(counts, 'all', 19).map((f) => f.key), ['all', 'worse', 'better']);
    assert.deepEqual(attentionFilters(null, 'tablet', 0).map((f) => f.label), ['All pages (0)', 'Got worse (0)', 'Got better (0)']);
});

test('the Result column: a pill only for worse and better', () => {
    assert.deepEqual(verdictText({ verdict: 'worse' }), { text: 'Got worse', tone: 'crit' });
    assert.deepEqual(verdictText({ verdict: 'better' }), { text: 'Got better', tone: 'ok' });
    assert.deepEqual(verdictText({ verdict: 'same' }), { text: 'No clear change', tone: null });
    assert.deepEqual(verdictText({ verdict: 'too_few' }), { text: 'Too few to judge', tone: null });
    assert.deepEqual(verdictText({ verdict: 'new' }), { text: 'New in these dates', tone: null });
    assert.deepEqual(verdictText({ verdict: 'same' }, true), { text: 'Fewer visits now', tone: null });
    assert.deepEqual(verdictText({ verdict: 'too_few' }, true), { text: 'Fewer visits now', tone: null });
    assert.deepEqual(verdictText({ verdict: 'worse' }, true), { text: 'Got worse', tone: 'crit' });   // a judged change wins
    assert.deepEqual(verdictText(null), { text: 'No clear change', tone: null });
});

test('a share moves in whole points, one point without an s', () => {
    assert.equal(pointsText(0.09, 0.04), '▲ 5 pts');
    assert.equal(pointsText(0.04, 0.09), '▼ 5 pts');
    assert.equal(pointsText(0.05, 0.04), '▲ 1 pt');
    assert.equal(pointsText(0.104, 0.1), 'same');   // under half a point
    assert.equal(pointsText(0, 0), 'same');
    assert.equal(pointsText(0.2, null), null);
    assert.equal(pointsText(undefined, 0.2), null);
});

test('time moves in whole seconds', () => {
    assert.equal(secondsMove(61.2, 56), '▲ 5 s');
    assert.equal(secondsMove(40, 52.4), '▼ 12 s');
    assert.equal(secondsMove(60.2, 60), 'same');
    assert.equal(secondsMove(null, 60), null);
});

test('a move is red only when judged worse and green only when judged better', () => {
    assert.equal(moveTone('worse'), 'var(--crit)');
    assert.equal(moveTone('better'), 'var(--ok)');
    for (const v of ['same', 'too_few', undefined]) assert.equal(moveTone(v), 'var(--ink-2)');
});

const wk = (from, to, missing = []) => ({ from, to, days: 7 - missing.length, missing });

test('the line names both weeks and every day not read yet', () => {
    assert.equal(shortDay('2026-12-16'), 'Dec 16');
    assert.equal(shortDay('2027-01-01'), 'Jan 1');
    const on = { on: true, min_days: 5, this: wk('2026-12-10', '2026-12-16', ['2026-12-16']), before: wk('2026-12-03', '2026-12-09', ['2026-12-04']), starts: null };
    assert.equal(compareLine(on), 'Dec 10 – 16, 2026 against Dec 3 – 9, 2026. No Clarity figures for: Dec 16, Dec 4. Red or green only when the change is too big to be chance.');
    const full = { ...on, this: wk('2026-12-10', '2026-12-16'), before: wk('2026-12-03', '2026-12-09') };
    assert.ok(!compareLine(full).includes('No Clarity figures'));
});

test('before the weeks can be compared the line says when they will be, or why not', () => {
    const late = { on: false, min_days: 5, this: wk('2026-12-10', '2026-12-16'), before: { ...wk('2026-12-03', '2026-12-09'), days: 3 }, starts: '2026-12-19' };
    assert.equal(compareLine(late), 'Changes start on Dec 19, once Clarity has 5 days read in each week.');
    const gap = { ...late, starts: null, this: { ...late.this, days: 4 }, before: { ...late.before, from: '2026-12-07', to: '2026-12-13' } };
    assert.equal(compareLine(gap), 'Dec 10 – 16, 2026 against Dec 7 – 13, 2026. Changes are not shown: each side needs 5 days of Clarity figures, and has 4 and 3.');
    const old = { ...late, starts: null, before: wk('2025-12-10', '2025-12-16') };   // last year: Clarity had nothing yet
    assert.equal(compareLine(old), 'Dec 10 – 16, 2026 against Dec 10 – 16, 2025. Changes are not shown: Clarity has figures only from Dec 7, 2026.');
    assert.equal(compareLine({ ...late, before: null, starts: null }), null);   // "No comparison"
    assert.equal(compareLine(null), null);
});

test('a page the team changed shows its newest change day', () => {
    assert.equal(changedText({ '/a': [{ date: '2026-12-14', change: 'x' }, { date: '2026-12-12', change: 'y' }] }, '/a'), 'Changed Dec 14');
    assert.equal(changedText({ '/a': [] }, '/a'), null);
    assert.equal(changedText({}, '/b'), null);
    assert.equal(changedText(undefined, '/a'), null);
});

const SAME = { rage_clicks: 'same', dead_clicks: 'same', quick_backs: 'same' };
const f = (visits, quick, rage = 0) => ({ visits, problems: { quick_backs: { rate: quick }, rage_clicks: { rate: rage }, dead_clicks: { rate: 0 }, script_errors: { rate: 0 } } });
const pg = (path, now, was, verdict, problems = SAME, mobile = null) => ({ path, devices: { all: now, mobile: now }, before: { all: was, mobile: was },
    change: { all: { verdict, problems }, mobile: mobile ?? { verdict: 'same', problems: SAME } } });

test('Got worse lists only pages that got worse, the biggest worsening first', () => {
    const pages = [
        pg('/small', f(100, 0.12), f(100, 0.10), 'worse', { ...SAME, quick_backs: 'worse' }),
        pg('/big', f(100, 0.30), f(100, 0.10), 'worse', { ...SAME, quick_backs: 'worse' }),
        // its rage clicks rose most, but only the quick backs were judged worse
        pg('/judged', f(100, 0.16, 0.5), f(100, 0.10, 0.1), 'worse', { ...SAME, quick_backs: 'worse' }),
        pg('/up', f(100, 0.05), f(100, 0.20), 'better', { ...SAME, quick_backs: 'better' }),
        pg('/calm', f(100, 0.50), f(100, 0.50), 'same'),
    ];
    assert.deepEqual(attentionRows(pages, 'all', 30, 'worse').map((r) => r.path), ['/big', '/judged', '/small']);
    assert.deepEqual(attentionRows(pages, 'all', 30, 'better').map((r) => r.path), ['/up']);
    assert.deepEqual(attentionRows(pages, 'all', 30).map((r) => r.path), ['/calm', '/judged', '/big', '/small', '/up']);   // all pages: worst figure first
});

test('Got better puts the biggest improvement first, and each device keeps its own verdict', () => {
    const pages = [
        pg('/a', f(100, 0.18), f(100, 0.20), 'better', { ...SAME, quick_backs: 'better' }, { verdict: 'worse', problems: { ...SAME, quick_backs: 'worse' } }),
        pg('/b', f(100, 0.05), f(100, 0.20), 'better', { ...SAME, quick_backs: 'better' }),
    ];
    assert.deepEqual(attentionRows(pages, 'all', 30, 'better').map((r) => r.path), ['/b', '/a']);
    assert.deepEqual(attentionRows(pages, 'mobile', 30, 'worse').map((r) => r.path), ['/a']);
    assert.deepEqual(attentionRows(pages, 'mobile', 30, 'better').map((r) => r.path), []);
});

test('the demo compares two weeks: counts match the verdicts on every device', async () => {
    resetDemo();
    const d = await demoRequest('GET', '/cro/page-attention?brand=ridhi');
    assert.equal(d.compare.on, true);
    for (const device of ['all', 'mobile', 'desktop', 'tablet']) {
        for (const v of ['worse', 'better'])
            assert.equal(d.counts[device][v], d.pages.filter((p) => p.change[device].verdict === v).length, `${device} ${v}`);
        for (const p of d.pages) assert.ok(p.before[device], `${p.path} ${device}`);
    }
    assert.ok(Object.keys(d.changed).every((path) => d.pages.some((p) => p.path === path)));
    assert.equal(d.compare.this.to, d.to);
});

test('the screen asks once, shows the filter only when comparing, and writes 15px', () => {
    assert.equal(SCREEN.match(/useApi\(/g).length, 1);
    assert.match(SCREEN, /\{on \? <Seg label="Change"/);
    assert.match(SCREEN, /\{on \? <th style=\{TEXT\}>Result<\/th> : null\}/);
    assert.match(SCREEN, /const TEXT = \{ fontSize: 15 \};/);
    assert.match(SCREEN, /<table className="t compact sticky-first" style=\{TEXT\}>/);
    assert.ok(!/className="muted|muted xs/.test(SCREEN), 'no small grey text');
    assert.ok(!/fontSize: 1[0-4]\b/.test(SCREEN), 'nothing under 15px');
});

// ----------------------------------------------------------------- why a page got worse or better (owner, 17 Dec 2026)
const whyRow = (verdict, problems, now, was) => ({ f: f(100, ...now), before: f(100, ...was), change: { verdict, problems: { ...SAME, ...problems } } });

test('why it got worse: the figure, the team\'s change as the likely cause, and what to do', () => {
    const w = attentionWhy(whyRow('worse', { quick_backs: 'worse' }, [0.42], [0.24]), [{ date: '2026-12-12', change: 'New banner' }], 'all');
    assert.equal(w.title, 'Why it got worse');
    assert.deepEqual(w.lines, [
        ['What changed', 'Quick backs went from 24% to 42%: more visitors leave this page at once and come back, so it did not show what they came for.'],
        ['Likely cause', 'The team changed this page on Dec 12 ("New banner"). Check that change first.'],
        ['What to do', 'If the change caused it, undo it. Watch the recordings of this page and see what visitors see in the first seconds. The photo, price and title at the top must match the ad or link that brought them.'],
    ]);
});

test('without a marked change the cause says where else to look', () => {
    const w = attentionWhy(whyRow('worse', { rage_clicks: 'worse' }, [0.1, 0.09], [0.1, 0.02]), [], 'mobile');
    assert.equal(w.title, 'Why it got worse on phones');
    assert.deepEqual(w.lines[1], ['Cause', 'No change was marked for this page in these dates. Check whether new ads or a sale sent different visitors here.']);
    assert.match(w.lines[2][1], /^Watch the recordings and find the spot clicked again and again/);
    assert.ok(!w.lines[2][1].includes('undo'));
    assert.deepEqual(attentionWhy(whyRow('worse', { rage_clicks: 'worse' }, [0.1, 0.09], [0.1, 0.02]), undefined, 'all').lines[1][0], 'Cause');
});

test('only the figures judged to have moved are named, the biggest move first, and its advice comes first', () => {
    // quick backs moved 6 points, rage clicks 30: both judged worse; dead clicks moved but were not judged
    const row = whyRow('worse', { quick_backs: 'worse', rage_clicks: 'worse' }, [0.16, 0.5], [0.1, 0.2]);
    row.f.problems.dead_clicks = { rate: 0.4 };
    row.before.problems.dead_clicks = { rate: 0.1 };
    const w = attentionWhy(row, [], 'all');
    assert.match(w.lines[0][1], /^Rage clicks went from 20% to 50%: .*\. Quick backs went from 10% to 16%: /);
    assert.ok(!w.lines[0][1].includes('Dead clicks'));
    assert.match(w.lines[2][1], /^Watch the recordings and find the spot/);
});

test('why it got better says to keep the change, or to mark what changed', () => {
    const two = [{ date: '2026-12-14', change: 'Faster photos' }, { date: '2026-12-10', change: '' }];
    const row = whyRow('better', { dead_clicks: 'better' }, [0.1], [0.1]);
    row.f.problems.dead_clicks = { rate: 0.02 };
    row.before.problems.dead_clicks = { rate: 0.09 };
    const w = attentionWhy(row, two, 'desktop');
    assert.equal(w.title, 'Why it got better on computers');
    assert.equal(w.lines[0][1], 'Dead clicks went from 9% to 2%: fewer visitors click on photos or words that are not links.');
    assert.deepEqual(w.lines[1], ['Likely cause', 'The team changed this page on Dec 14 ("Faster photos") and on Dec 10. Those changes likely helped.']);
    assert.deepEqual(w.lines[2], ['What to do', 'Keep the change, and try the same on similar pages.']);
    const none = attentionWhy(whyRow('better', { quick_backs: 'better' }, [0.1], [0.3]), [], 'all');
    assert.match(none.lines[1][1], /mark it with "We changed this page" on Page clicks/);
    assert.equal(none.lines[2][1], 'Keep the page as it is.');
});

test('pages that did not get worse or better have no why', () => {
    for (const verdict of ['same', 'too_few', 'new']) assert.equal(attentionWhy(whyRow(verdict, {}, [0.1], [0.1]), [], 'all'), null);
    assert.equal(attentionWhy({ ...whyRow('worse', { quick_backs: 'worse' }, [0.4], [0.1]), before: null }, [], 'all'), null);
    assert.equal(attentionWhy({ f: f(100, 0.4), before: null, change: null }, [], 'all'), null);
});

test('the screen puts the why under the page, across the whole row', () => {
    assert.match(SCREEN, /const why = attentionWhy\(row, d\.changed\?\.\[path\], device, d\.compare\);/);
    assert.ok(!/<tr style=/.test(SCREEN), 'a row style makes the sticky page name see-through (globals.css tr[style])');
    assert.match(SCREEN, /colSpan=\{ATTENTION_PROBLEMS\.length \+ 4 \+ \(on \? 1 : 0\) \+ \(d\.clarity \? 1 : 0\)\}/);
});

test('the demo explains its worse page with the change the team marked', async () => {
    resetDemo();
    const d = await demoRequest('GET', '/cro/page-attention?brand=ridhi');
    const sale = attentionRows(d.pages, 'all', 30, 'worse')[0];
    assert.match(attentionWhy(sale, d.changed[sale.path], 'all').lines[1][1], /^The team changed this page on /);
});

test('only a change inside the two weeks read is offered as the cause', () => {
    const weeks = { this: { from: '2026-12-10', to: '2026-12-16' }, before: { from: '2026-12-03', to: '2026-12-09' } };
    const row = whyRow('worse', { quick_backs: 'worse' }, [0.42], [0.24]);
    const at = (date) => attentionWhy(row, [{ date, change: 'x' }], 'all', weeks).lines[1][0];
    assert.equal(at('2026-12-17'), 'Cause');          // made after the last day read
    assert.equal(at('2026-12-03'), 'Cause');          // the first day of the week before: both weeks alike
    assert.equal(at('2026-12-04'), 'Likely cause');
    assert.equal(at('2026-12-16'), 'Likely cause');
    assert.equal(attentionWhy(row, [{ date: '2026-12-17', change: 'x' }], 'all').lines[1][0], 'Likely cause');   // without the weeks
});

test('a small real move keeps one decimal, so it never reads "from 1% to 1%"', () => {
    const row = whyRow('worse', { rage_clicks: 'worse' }, [0.1, 0.014], [0.1, 0.006]);
    assert.match(attentionWhy(row, [], 'all').lines[0][1], /^Rage clicks went from 0\.6% to 1\.4%: /);
});

test('the demo answers for the picked days, and without a comparison judges nothing', async () => {
    const { from, to } = await demoRequest('GET', '/cro/page-attention?brand=ridhi');
    const one = await demoRequest('GET', `/cro/page-attention?brand=ridhi&from=${to}&to=${to}&compare=none`);
    assert.deepEqual([one.from, one.to, one.days, one.counts, one.compare.on, one.compare.before], [to, to, 1, null, false, null]);
    assert.ok(one.pages.every((p) => !p.change && !p.before));
    assert.ok(from < to);
});
