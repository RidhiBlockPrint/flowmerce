// Run with: node --test tests/cro-attention-changes.test.mjs   (from the frontend folder; no packages needed)
// CRO Page attention, Got worse / Got better (manager's request of 17 Dec 2026; docs/plans/cro-attention-changes.md):
// the words lib/cro.js gives the week-on-week comparison, the filter's order, the demo answer's shape and the screen's
// 15px text.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { attentionFilters, attentionRows, changedText, compareLine, moveTone, pointsText, secondsMove, shortDay, verdictText } from '../src/lib/cro.js';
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
    assert.deepEqual(verdictText({ verdict: 'new' }), { text: 'New this week', tone: null });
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
    assert.equal(compareLine(on), 'This week Dec 10 – 16, 2026 against Dec 3 – 9, 2026. Not read yet: Dec 16, Dec 4. Red or green only when the change is too big to be chance.');
    const full = { ...on, this: wk('2026-12-10', '2026-12-16'), before: wk('2026-12-03', '2026-12-09') };
    assert.ok(!compareLine(full).includes('Not read yet'));
});

test('before the weeks can be compared the line says when they will be, or why not', () => {
    const late = { on: false, min_days: 5, this: wk('2026-12-10', '2026-12-16'), before: { ...wk('2026-12-03', '2026-12-09'), days: 3 }, starts: '2026-12-19' };
    assert.equal(compareLine(late), 'Week-on-week changes start on Dec 19, once Clarity has 5 days read in each week.');
    const gap = { ...late, starts: null, this: { ...late.this, days: 4 } };
    assert.equal(compareLine(gap), 'Week-on-week changes are off: each week needs 5 of 7 days read, and this week has 4, the week before 3.');
    assert.equal(compareLine(null), null);
});

test('a page the team changed shows its newest change day', () => {
    assert.equal(changedText({ '/a': ['2026-12-14', '2026-12-12'] }, '/a'), 'Changed Dec 14');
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
