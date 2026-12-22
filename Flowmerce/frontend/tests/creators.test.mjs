// Creative > My creatives (owner, 14 Dec 2026): the hold graph's lines, how a figure compares with the team, the
// Made by filter and the labels. Plain helpers from src/lib/creators.js; no network. The page shows no money, and
// the source of the page is checked for that too.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { clockText, compared, defaultMaker, holdLines, makerChoices, noTeamText, pctText, pointLabel } from '../src/lib/creators.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');
const SPREAD = { low: 1, mid: 2, high: 3 };

test('a figure is better than most at or above the high quarter, lower at or below the low quarter', () => {
    assert.equal(compared(3, SPREAD), 'above');
    assert.equal(compared(2.99, SPREAD), 'usual');
    assert.equal(compared(1.01, SPREAD), 'usual');
    assert.equal(compared(1, SPREAD), 'below');
    assert.equal(compared(0, SPREAD), 'below', '0 is a figure, not a missing one');
});

test('without a figure or a team usual there is no comparison', () => {
    assert.equal(compared(null, SPREAD), null);
    assert.equal(compared(undefined, SPREAD), null);
    assert.equal(compared(2, null), null);
});

test('times read as m:ss and percents keep their digits', () => {
    assert.equal(clockText(0), '0:00');
    assert.equal(clockText(7.4), '0:07');
    assert.equal(clockText(59.6), '1:00');
    assert.equal(clockText(65), '1:05');
    assert.equal(clockText(null), '—');
    assert.equal(pctText(12.345), '12.3%');
    assert.equal(pctText(0), '0.0%');
    assert.equal(pctText(1.5, 2), '1.50%');
    assert.equal(pctText(null), '—');
});

test('a hold point is labelled by its second when the length is known, else by its share of the video', () => {
    assert.equal(pointLabel({ at: 0.5, second: 10 }), '0:10');
    assert.equal(pointLabel({ at: 0.25, second: null }), '25%');
    assert.equal(pointLabel({ at: 0.95 }), '95%');
});

const HOLD = [{ at: 0, second: 0, share: 100 }, { at: 0.25, second: 5, share: 40 }, { at: 0.5, second: 10, share: 20 },
    { at: 0.75, second: 15, share: 10 }, { at: 0.95, second: 19, share: 5 }];

test('the hold line starts top-left at 100% and ends at the right edge at 95% of the video', () => {
    const g = holdLines(HOLD, [], { width: 200, height: 100, pad: 10 });
    assert.ok(g.own.startsWith('M10.0 10.0'), g.own);      // 100% at the top of the box
    assert.ok(g.own.endsWith('L190.0 86.0'), g.own);       // 5%: 10 + (1 - 0.05) × 80 down
    assert.equal(g.own.split('L').length, 5);
    assert.deepEqual(g.ticks.map((t) => t.label), ['0:00', '0:05', '0:10', '0:15', '0:19']);
    assert.deepEqual(g.grid.map((l) => [l.label, l.y]), [['100%', 10], ['50%', 50], ['0%', 90]]);
});

test('the team line is drawn on the same scale, and left out with fewer than two points', () => {
    const team = [{ at: 0, share: 100 }, { at: 0.95, share: 50 }];
    const g = holdLines(HOLD, team, { width: 200, height: 100, pad: 10 });
    assert.equal(g.team, 'M10.0 10.0 L190.0 50.0');
    assert.equal(holdLines(HOLD, [{ at: 0, share: 100 }]).team, '');
    assert.equal(holdLines(HOLD, []).team, '');
    assert.equal(holdLines([], []).own, '');
});

test('a share outside 0-100 stays inside the box', () => {
    const g = holdLines([{ at: 0, share: 130 }, { at: 0.95, share: -5 }], [], { width: 200, height: 100, pad: 10 });
    assert.equal(g.own, 'M10.0 10.0 L190.0 90.0');
});

test('a signed-in person opens on their own ads; this computer and the demo on everyone', () => {
    assert.equal(defaultMaker(true), 'me');
    assert.equal(defaultMaker(false), '');
});

test('the Made by filter lists My ads only when signed in, then everyone, the team and Not set with counts', () => {
    const makers = [{ id: 'p1', name: 'Asha', ads: 3 }, { id: 'none', name: 'Not set', ads: 7 }];
    assert.deepEqual(makerChoices(makers, true), [['me', 'My ads'], ['', 'Everyone'], ['p1', 'Asha · 3'], ['none', 'Not set · 7']]);
    assert.deepEqual(makerChoices(makers, false), [['', 'Everyone'], ['p1', 'Asha · 3'], ['none', 'Not set · 7']]);
    assert.deepEqual(makerChoices(undefined, false), [['', 'Everyone']]);
});

test('My creatives shows no money: no money figures, currency or money formatting in its screen code', () => {
    // Owner, 14 Dec 2026: "i dont want to show any kind of money related analytics". The server sends none
    // (backend tests check its answer); this pins the screen too.
    for (const file of ['../src/components/creativeCreators.jsx', '../src/lib/creators.js']) {
        const src = read(file).replace(/^\s*(\/\/|\/\*|\*).*$/gm, '');   // comments may say "no money"
        assert.doesNotMatch(src, /spend|roas|revenue|purchase_?value|\bcpa\b|currency|fmtMoney|budget|\bcost\b|[$₹€£]\{?\d/i, file);
    }
});

test('Ad tags asks for Made by inside its one batched request, and only while CREATIVE_CREATORS is on', () => {
    // The Light pages rule: the tab stays one request; the server 404s /creative/makers while switched off.
    const tags = read('../src/components/creativeTags.jsx').replace(/\r\n/g, '\n');
    assert.match(tags, /const makersOn = !\(me\.pagesOff \?\? \[\]\)\.includes\('creativeCreators'\);/);
    const batch = tags.slice(tags.indexOf('useBatch({', tags.indexOf('export function AdTagsTab')));
    assert.ok(batch.slice(0, batch.indexOf('\n    });')).includes('makers: makersOn ? `/creative/makers${qs({ brand })}` : null,'));
    assert.match(tags, /const showMakers = makersOn && \(people\.length > 0 \|\| Object\.values\(madeBy\)\.some\(Boolean\)\);/);
    assert.match(tags, /\{showMakers \? <th>Made by<\/th> : null\}/);
});

test('with no team list, the note says why: nobody added yet, or no sign-in on this computer', () => {
    assert.match(noTeamText(true), /^Nobody is in Settings → Team yet/);
    assert.match(noTeamText(false), /not set up on this computer/);
});

test('every Creative page explains the hook rate as watching the first quarter', () => {
    const src = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');
    const pages = src('../src/components/creativeCreators.jsx') + src('../src/components/creativeVideo.jsx');
    assert.doesNotMatch(pages, /3-second hook|watched 3 seconds|at least 3 seconds/);
    assert.equal((pages.match(/first quarter/g) ?? []).length >= 2, true);
});
