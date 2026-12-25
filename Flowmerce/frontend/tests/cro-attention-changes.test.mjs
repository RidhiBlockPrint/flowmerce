// Run with: node --test tests/cro-attention-changes.test.mjs   (from the frontend folder; no packages needed)
// CRO Page attention, Got worse / Got better (manager's request of 17 Dec 2026; docs/plans/cro-attention-changes.md):
// the words lib/cro.js gives the week-on-week comparison, the filter's order, the demo answer's shape and the screen's
// 15px text.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { attentionCause, attentionFilters, attentionRows, changedText, compareLine, shortDay } from '../src/lib/cro.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const SCREEN = readFileSync(new URL('../src/components/croAttention.jsx', import.meta.url), 'utf8');

test('the filter names each choice with its pages on the device picked', () => {
    const counts = { all: { worse: 2, better: 1 }, mobile: { worse: 0, better: 3 } };
    assert.deepEqual(attentionFilters(counts, 'mobile', 19).map((f) => f.label), ['All pages (19)', 'Got worse (0)', 'Got better (3)']);
    assert.deepEqual(attentionFilters(counts, 'all', 19).map((f) => f.key), ['all', 'worse', 'better']);
    assert.deepEqual(attentionFilters(null, 'tablet', 0).map((f) => f.label), ['All pages (0)', 'Got worse (0)', 'Got better (0)']);
});

const wk = (from, to, missing = []) => ({ from, to, days: 7 - missing.length, missing });

test('the line names both weeks and every day not read yet', () => {
    assert.equal(shortDay('2026-12-16'), 'Dec 16');
    assert.equal(shortDay('2027-01-01'), 'Jan 1');
    const on = { on: true, min_days: 5, this: wk('2026-12-10', '2026-12-16', ['2026-12-16']), before: wk('2026-12-03', '2026-12-09', ['2026-12-04']), starts: null };
    assert.equal(compareLine(on), 'Dec 10 – 16, 2026 against Dec 3 – 9, 2026. No Clarity figures for: Dec 16, Dec 4. A page is called better or worse only when the change is too big to be chance.');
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
    assert.deepEqual(attentionRows(pages, 'all', 30).map((r) => r.path), ['/big', '/calm', '/judged', '/small', '/up']);   // all pages: busiest first, then by path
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

test('the screen asks once, shows the filter only when comparing, and writes 15px or more', () => {
    assert.equal(SCREEN.match(/useApi\(/g).length, 1);
    assert.match(SCREEN, /\{on \? <Choice label="Change"/);
    assert.match(SCREEN, /const TEXT = \{ fontSize: 15, lineHeight: 1\.55 \};/);
    assert.ok(!/className="muted|muted xs|<Seg /.test(SCREEN), 'no small grey text, no 12px switch');
    assert.ok(!/fontSize: 1[0-4]\b/.test(SCREEN), 'nothing under 15px');
});

// ----------------------------------------------------------------- why a page got worse or better (owner, 17 Dec 2026)
test('the cause of a worse page is the team\'s own change, or where else to look', () => {
    assert.deepEqual(attentionCause('worse', [{ date: '2026-12-12', change: 'New banner' }]),
        { label: 'Likely cause', marked: true, text: 'The team changed this page on Dec 12 ("New banner"). Check that change first.' });
    for (const none of [[], undefined])
        assert.deepEqual(attentionCause('worse', none), { label: 'Cause', marked: false, text: 'No change was marked for this page in these dates. Check whether new ads or a sale sent different visitors here.' });
});

test('a better page says which change likely helped, or asks to mark it', () => {
    const two = [{ date: '2026-12-14', change: 'Faster photos' }, { date: '2026-12-10', change: '' }];
    assert.equal(attentionCause('better', two).text, 'The team changed this page on Dec 14 ("Faster photos") and on Dec 10. Those changes likely helped.');
    assert.match(attentionCause('better', []).text, /mark it with "We changed this page" on Page clicks/);
});

test('the demo explains its worse page with the change the team marked', async () => {
    resetDemo();
    const d = await demoRequest('GET', '/cro/page-attention?brand=ridhi');
    const sale = attentionRows(d.pages, 'all', 30, 'worse')[0];
    assert.match(attentionCause('worse', d.changed[sale.path], d.compare).text, /^The team changed this page on /);
});

test('only a change inside the two weeks read is offered as the cause', () => {
    const weeks = { this: { from: '2026-12-10', to: '2026-12-16' }, before: { from: '2026-12-03', to: '2026-12-09' } };
    const at = (date) => attentionCause('worse', [{ date, change: 'x' }], weeks).label;
    assert.equal(at('2026-12-17'), 'Cause');          // made after the last day read
    assert.equal(at('2026-12-03'), 'Cause');          // the first day of the week before: both weeks alike
    assert.equal(at('2026-12-04'), 'Likely cause');
    assert.equal(at('2026-12-16'), 'Likely cause');
    assert.equal(attentionCause('worse', [{ date: '2026-12-17', change: 'x' }]).label, 'Likely cause');   // without the weeks
});

test('the demo answers for the picked days, and without a comparison judges nothing', async () => {
    const { from, to } = await demoRequest('GET', '/cro/page-attention?brand=ridhi');
    const one = await demoRequest('GET', `/cro/page-attention?brand=ridhi&from=${to}&to=${to}&compare=none`);
    assert.deepEqual([one.from, one.to, one.days, one.counts, one.compare.on, one.compare.before], [to, to, 1, null, false, null]);
    assert.ok(one.pages.every((p) => !p.change && !p.before));
    assert.ok(from < to);
});
