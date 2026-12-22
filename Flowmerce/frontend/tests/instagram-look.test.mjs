// Run with: node --test tests/instagram-look.test.mjs   (from the frontend folder; no packages needed)
// The Flowmerce look for Instagram (owner, 21 Dec 2026; docs/plans/instagram-look.md). Phase A: the step dots' late
// mark, Today's three figures and the plan card's stripe and line. Phase B: the Calendar's folded past weeks, the Feed
// preview's tiles and pillar counts, the filter chips. Phase C: the post preview's caption cut, frame shape and story
// pages. Phase D: engagement colours, the followers bar, initials and the Collaborations rates. And the pages wired to
// the switch.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { FORMAT_ICON, dayEntries, filterPosts, monthCountsLine, monthFormats, stageDots } from '../src/lib/instagram.js';
import { moneyLines, moneyText } from '../src/lib/instagramCreators.js';
import {
    CAPTION_SHOWN, ENGAGEMENT_GOOD, ENGAGEMENT_USUAL, LATE_FOLDED, backToBack, captionShown, collabRates, creatorInitials, engagementTone, feedTiles,
    filterChips, foldLine, followersBar, frameShape, lateShown, monthRows, perText, pillarColour, pillarCounts, planLine, planState, storyPageAt,
    todayFigures,
} from '../src/lib/instagramLook.js';

const ORDER = ['idea', 'script', 'shoot', 'editing', 'verification', 'post'];
const TODAY = '2026-12-21';
/** A post's six steps; `states` and `due` set some by step name; the rest are To do, due on the 25th. */
const post = (states = {}, due = {}) => ({
    steps: ORDER.map((step) => ({ step, state: states[step] ?? 'todo', due_on: due[step] ?? '2026-12-25' })),
});
const marks = (p, today) => stageDots(p, today).map((d) => d.mark);
const source = (file) => readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');

/** A Today answer: `groups` lists of [step, post_id]; `late_total` as the server counts it. */
const todayAnswer = ({ late = [], today = [], week = [] }, lateTotal = late.length) => {
    const items = (rows) => rows.map(([step, post_id]) => ({ step, post_id, state: 'todo' }));
    return { groups: { late: items(late), today: items(today), week: items(week) }, late_total: lateTotal };
};

test('the current step past its due day is late', () => {
    assert.deepEqual(marks(post({ idea: 'done' }, { script: '2026-12-20' }), TODAY), ['done', 'late', 'later', 'later', 'later', 'later']);
});

test('the late mark is on the post\'s current step, even when the row is for a later step', () => {
    // A Shoot row whose post still has Script open and overdue: Script is the late dot, Shoot is to come.
    const p = post({ idea: 'done' }, { script: '2026-12-10', shoot: '2026-12-21' });
    assert.deepEqual(marks(p, TODAY).slice(1, 3), ['late', 'later']);
});

test('a step due today is not late; India\'s date at midnight decides', () => {
    assert.equal(marks(post({}, { idea: TODAY }), TODAY)[0], 'current');
    assert.equal(marks(post({}, { idea: TODAY }), '2026-12-22')[0], 'late', 'the next day it is late');
});

test('without a date there is no late mark (the post panel calls it that way)', () => {
    assert.equal(marks(post({}, { idea: '2026-01-01' }))[0], 'current');
});

test('done, skipped and to come keep their marks; a posted post has no current dot', () => {
    assert.deepEqual(marks(post({ idea: 'done', script: 'skipped' }), TODAY), ['done', 'skipped', 'current', 'later', 'later', 'later']);
    const all = Object.fromEntries(ORDER.map((s) => [s, 'done']));
    assert.ok(!marks(post(all, { idea: '2026-01-01' }), TODAY).some((m) => m === 'current' || m === 'late'));
});

test('a post whose steps did not come back has no dots', () => {
    assert.deepEqual(stageDots({}, TODAY), []);
    assert.deepEqual(stageDots({ steps: [] }, TODAY), []);
});

test('Late is every late step the server counted, not only the ones it sent', () => {
    assert.equal(todayFigures(todayAnswer({ late: [['script', 'a']] }, 37)).late, 37);
});

test('Due today counts the steps due today', () => {
    assert.equal(todayFigures(todayAnswer({ today: [['script', 'a'], ['shoot', 'b']] })).dueToday, 2);
});

test('Posts this week counts only Post steps due today or this week, each post once', () => {
    const d = todayAnswer({
        late: [['post', 'old']], // a late Post step is in Late, not this week
        today: [['post', 'a'], ['script', 'b']],
        week: [['post', 'c'], ['post', 'a'], ['editing', 'd']],
    });
    assert.equal(todayFigures(d).postsThisWeek, 2);
});

test('nothing due gives zeros, a green stripe and an all-clear line', () => {
    const f = todayFigures(todayAnswer({}));
    assert.deepEqual(f, { late: 0, dueToday: 0, postsThisWeek: 0 });
    assert.equal(planState(f), 'green');
    assert.match(planLine(f), /All clear/);
    assert.deepEqual(todayFigures({}), { late: 0, dueToday: 0, postsThisWeek: 0 }, 'a missing answer counts as nothing');
});

test('the stripe is red while anything is late, amber while something is due today', () => {
    assert.equal(planState({ late: 1, dueToday: 4, postsThisWeek: 0 }), 'red');
    assert.equal(planState({ late: 0, dueToday: 1, postsThisWeek: 0 }), 'amber');
    assert.equal(planState({ late: 0, dueToday: 0, postsThisWeek: 3 }), 'green');
});

test('the plan line counts in words, one or many', () => {
    assert.equal(planLine({ late: 1, dueToday: 0 }), '1 step late: start with the most recent.');
    assert.equal(planLine({ late: 0, dueToday: 3 }), 'Nothing late. 3 steps due today.');
});

test('Late folds to its 5 most recent due days, though the server sends them oldest first', () => {
    assert.equal(LATE_FOLDED, 5);
    const late = ['2026-11-02', '2026-12-01', '2026-12-10', '2026-12-14', '2026-12-15', '2026-12-18', '2026-12-20']
        .map((due_on, i) => ({ due_on, post_id: `p${i}` }));
    assert.deepEqual(lateShown(late, false).map((s) => s.due_on), ['2026-12-20', '2026-12-18', '2026-12-15', '2026-12-14', '2026-12-10']);
    assert.deepEqual(lateShown(late, true).map((s) => s.due_on), [...late].reverse().map((s) => s.due_on), 'all late, most recent first');
    assert.deepEqual(late[0].due_on, '2026-11-02', 'the page\'s own list is not reordered');
    assert.deepEqual(lateShown([], false), []);
    assert.deepEqual(lateShown(undefined, true), []);
    assert.match(source('components/instagramToday.jsx'), /lateShown\(d\.groups\.late, allLate\)/);
});

test('late steps due the same day keep the server\'s order', () => {
    const late = [{ due_on: '2026-12-20', post_id: 'a' }, { due_on: '2026-12-20', post_id: 'b' }];
    assert.deepEqual(lateShown(late, false).map((s) => s.post_id), ['a', 'b']);
});

test('each format has one icon, kept in one place, and Story has its own', () => {
    assert.deepEqual(Object.keys(FORMAT_ICON).sort(), ['carousel', 'image', 'reel', 'story']);
    assert.match(source('components/Icon.jsx'), /\n\s+story: '/);
    for (const file of ['components/instagramCalendar.jsx', 'components/instagramWork.jsx', 'components/instagramLook.jsx']) {
        assert.doesNotMatch(source(file), /const FORMAT_ICON\s*=/, `${file} keeps no copy of the format icons`);
    }
});

test('the rows and Today follow the switch, and the old look stays for when it is off', () => {
    const work = source('components/instagramWork.jsx');
    assert.match(work, /const Row = newLook \? LookRow : PlainRow;/);
    assert.match(work, /<StepDots post=\{item\} today=\{page\.today\}\/>/);
    assert.match(source('components/instagramToday.jsx'), /if \(newLook\) return <LookToday /);
    assert.match(source('components/instagramLook.jsx'), /includes\('instagramNewLook'\)/);
});
/* ---------------------------------------------------------------- phase B: the Calendar */
const DEC = '2026-12';
/** The month grid's 42 days for December 2026 (Mon 30 Nov to Sun 10 Jan), as calendar.jsx's monthDays gives them. */
const DEC_DAYS = Array.from({ length: 42 }, (_, i) => new Date(Date.UTC(2026, 10, 30 + i)).toISOString().slice(0, 10));
/** A calendar post going out on `day`; `open` lists [step, due_on] still to do, the other steps are done. */
const calPost = (id, day, open = [], extra = {}) => ({
    id, publish_day: day, archived: false, format: 'reel', pillar: '', ...extra,
    steps: ORDER.map((step) => { const due = open.find(([s]) => s === step)?.[1]; return { step, state: due ? 'todo' : 'done', due_on: due ?? day }; }),
});
/** The grid's rows for December as the page builds them: `mode` Posts or All work, `today` India's date. */
const rowsFor = (posts, { today = TODAY, mode = 'posts', filters = {} } = {}) => {
    const shown = filterPosts(posts, filters);
    return monthRows(DEC_DAYS, { month: DEC, today, posts: shown, byDay: dayEntries(shown, mode, filters) });
};
const shape = (rows) => rows.map((r) => (r.fold ? `fold ${r.from}..${r.to} (${r.posts})` : r.days[0]));
const dayMonth = (iso) => `${Number(iso.slice(8))} ${{ '11': 'Nov', '12': 'Dec', '01': 'Jan' }[iso.slice(5, 7)]}`;

test('past weeks with nothing open fold into one line; this week and later stay', () => {
    const rows = rowsFor([calPost('a', '2026-12-03'), calPost('b', '2026-12-10')]);
    assert.deepEqual(shape(rows), ['fold 2026-12-01..2026-12-20 (2)', '2026-12-21', '2026-12-28', '2027-01-04']);
    assert.equal(rows[0].days.length, 21, 'the folded line holds all three weeks, so "Show these weeks" brings them back');
});

test('in All work a past week with a late step stays open; in Posts the step shows on its post, so the week folds', () => {
    const posts = [calPost('a', '2026-12-03'), calPost('late', '2026-12-28', [['script', '2026-12-15']])];
    assert.deepEqual(shape(rowsFor(posts, { mode: 'work' })), ['fold 2026-12-01..2026-12-13 (1)', '2026-12-14', '2026-12-21', '2026-12-28', '2027-01-04']);
    assert.equal(shape(rowsFor(posts))[0], 'fold 2026-12-01..2026-12-20 (1)', 'Posts: no blank week of empty days');
});

test('a past week whose post still has a step to do does not fold, and splits the folds around it', () => {
    const posts = [calPost('open', '2026-12-09', [['post', '2026-12-30']])];
    assert.deepEqual(shape(rowsFor(posts)),
        ['fold 2026-12-01..2026-12-06 (0)', '2026-12-07', 'fold 2026-12-14..2026-12-20 (0)', '2026-12-21', '2026-12-28', '2027-01-04']);
});

test('a week of finished posts folds in Posts and in All work alike', () => {
    const posts = [calPost('a', '2026-12-09'), calPost('b', '2026-12-11')];
    assert.equal(shape(rowsFor(posts))[0], 'fold 2026-12-01..2026-12-20 (2)');
    assert.equal(shape(rowsFor(posts, { mode: 'work' }))[0], 'fold 2026-12-01..2026-12-20 (2)');
});

test('nothing folds in another month, nor on a Monday before the week has passed', () => {
    const plain = DEC_DAYS.filter((_, i) => i % 7 === 0);
    assert.deepEqual(shape(rowsFor([], { today: '2027-01-02' })), plain, 'December seen from January');
    assert.deepEqual(shape(rowsFor([], { today: '2026-11-30' })), plain, 'today is the first day shown');
    assert.equal(shape(rowsFor([], { today: '2026-12-07' }))[0], 'fold 2026-12-01..2026-12-06 (0)', 'Sunday 6 Dec has passed on Monday 7 Dec');
    assert.deepEqual(shape(rowsFor([], { today: '2026-12-23' })).slice(1, 3), ['2026-12-21', '2026-12-28'], 'mid-week, this week stays open');
});

test('the folded line says the days and the posts in plain words', () => {
    assert.equal(foldLine({ from: '2026-12-01', to: '2026-12-13', posts: 4, allDone: true }, dayMonth), '1\u201313 Dec: 4 posts, all done');
    assert.equal(foldLine({ from: '2026-12-01', to: '2026-12-06', posts: 1, allDone: true }, dayMonth), '1\u20136 Dec: 1 post, all done');
    assert.equal(foldLine({ from: '2026-12-01', to: '2026-12-06', posts: 2, allDone: false }, dayMonth), '1\u20136 Dec: 2 posts, nothing due these days');
    assert.equal(foldLine({ from: '2026-12-14', to: '2026-12-20', posts: 0 }, dayMonth), '14\u201320 Dec: no posts');
    assert.equal(foldLine({ from: '2026-12-01', to: '2026-12-01', posts: 0 }, dayMonth), '1 Dec: no posts');
});

test('the feed leaves out Stories, archived posts and other months, newest first like a profile', () => {
    const posts = [
        calPost('old', '2026-12-03'), calPost('story', '2026-12-20', [], { format: 'story' }),
        calPost('gone', '2026-12-18', [], { archived: true }), calPost('jan', '2027-01-02'),
        calPost('late-day', '2026-12-20', [], { publish_at: '2026-12-20T18:00:00Z' }), calPost('early-day', '2026-12-20', [], { publish_at: '2026-12-20T09:00:00Z' }),
    ];
    assert.deepEqual(feedTiles(posts, DEC).map((p) => p.id), ['late-day', 'early-day', 'old']);
    assert.deepEqual(feedTiles([], DEC), []);
    assert.deepEqual(feedTiles(undefined, DEC), []);
});

test('a tile takes its pillar\'s colour from Lists; no pillar or no colour is neutral', () => {
    const lists = { pillar: [{ key: 'styling', label: 'Styling', colour: '#c0563b' }, { key: 'bts', label: 'Behind the scenes', colour: '' }] };
    assert.equal(pillarColour(lists, 'styling'), '#c0563b');
    assert.equal(pillarColour(lists, 'bts'), '');
    assert.equal(pillarColour(lists, ''), '');
    assert.equal(pillarColour(lists, 'gone'), '');
    assert.equal(pillarColour(undefined, 'styling'), '');
});

test('the feed counts each pillar in the team\'s order, a missing pillar as 0', () => {
    const lists = { pillar: [{ key: 'styling', label: 'Styling', colour: '#c0563b' }, { key: 'bts', label: 'BTS' }, { key: 'old', label: 'Old', archived: true }] };
    const tiles = [{ pillar: 'styling' }, { pillar: 'styling' }, { pillar: '' }];
    assert.deepEqual(pillarCounts(tiles, lists).map((p) => [p.key, p.count, p.colour]), [['styling', 2, '#c0563b'], ['bts', 0, ''], [':none', 1, '']]);
});

test('two feed posts in a row with the same format count once each time', () => {
    const tiles = ['reel', 'reel', 'image', 'reel', 'carousel', 'carousel', 'carousel'].map((format) => ({ format }));
    assert.equal(backToBack(tiles), 3);
    assert.equal(backToBack([{ format: 'reel' }]), 0);
    assert.equal(backToBack([]), 0);
});

test('chosen filters show as chips with their names; none chosen gives none', () => {
    const choices = { pillar: [{ key: 'styling', label: 'Styling' }], person: [{ key: 'u1', label: 'Asha Rao' }] };
    assert.deepEqual(filterChips({ pillar: 'styling', person: 'u1', step: '', late: true }, choices),
        [{ kind: 'pillar', label: 'Pillar: Styling' }, { kind: 'person', label: 'Person: Asha Rao' }]);
    assert.deepEqual(filterChips({ format: 'gone' }, {}), [{ kind: 'format', label: 'Format: gone' }], 'a choice no longer listed still clears');
    assert.deepEqual(filterChips({}, choices), []);
});

test('the Calendar\'s new look waits for both switches and keeps the old toolbar and grid otherwise', () => {
    const cal = source('components/instagramCalendar.jsx');
    assert.match(cal, /const look = useNewLook\(\) && stageCards;/);
    assert.match(cal, /allowed: look \? \['month', 'list', 'feed'\] : \['month', 'list'\]/, 'Feed only with the new look');
    assert.match(cal, /\{look \? <LookFilters /);
    assert.match(cal, /cards\?\.look && !unfolded \? monthRows\(/);
    assert.match(cal, /\{cards\.look \? <StepDots post=\{post\} today=\{cards\.today\}\/> : null\}/);
    assert.match(cal, /\{look \? <FormatFigures .*: <span className="small"><b>Formats:<\/b> \{monthCountsLine\(/);
});
test('in All work, a folded week whose post still has work elsewhere is never called all done', () => {
    // Asha's Script is done; someone else's Post step on the same post is still to do and late.
    const p = calPost('p', '2026-12-02', [['post', '2026-12-02']]);
    p.steps.find((s) => s.step === 'script').owner_id = 'asha';
    p.steps.find((s) => s.step === 'post').owner_id = 'ravi';
    const fold = rowsFor([p], { mode: 'work', filters: { person: 'asha' } })[0];
    assert.equal(fold.fold, true);
    assert.equal(foldLine(fold, dayMonth), '1\u201320 Dec: 1 post, nothing due these days');
    // A step due before the grid's first day (25 Nov) is not on the grid, so the week folds, but its post is not done.
    const early = calPost('e', '2026-12-03', [['script', '2026-11-25']]);
    assert.equal(foldLine(rowsFor([early], { mode: 'work' })[0], dayMonth), '1\u201320 Dec: 1 post, nothing due these days');
    assert.equal(foldLine(rowsFor([calPost('d', '2026-12-03')], { mode: 'work' })[0], dayMonth), '1\u201320 Dec: 1 post, all done');
});

test('the month\'s format figures keep a format no longer on Lists and the feed total, as the Formats line does', () => {
    const lists = { format: [{ key: 'reel', label: 'Reel' }, { key: 'carousel', label: 'Carousel' }, { key: 'story', label: 'Story' }] };
    const counts = { formats: { reel: 2, gif: 1, story: 4 }, feed: 3, story_days: 2 };
    assert.deepEqual(monthFormats(counts, lists), { formats: [{ key: 'reel', label: 'Reel', count: 2 }, { key: 'carousel', label: 'Carousel', count: 0 }, { key: 'gif', label: 'gif', count: 1 }], feed: 3, storyDays: 2 });
    assert.equal(monthCountsLine(counts, lists), 'Feed posts 3 (Reel 2 \u00b7 Carousel 0 \u00b7 gif 1) \u00b7 Story days 2');
    assert.deepEqual(monthFormats(undefined, lists).formats.map((f) => f.count), [0, 0]);
    assert.match(source('components/instagramCalendar.jsx'), /const m = monthFormats\(counts, lists\);/);
});

test('the pillar counts add up to the feed: no pillar and pillars no longer listed get rows of their own', () => {
    const lists = { pillar: [{ key: 'styling', label: 'Styling', colour: '#c0563b' }, { key: 'old', label: 'Old', archived: true }] };
    const tiles = [{ pillar: 'styling' }, { pillar: '' }, { pillar: '' }, { pillar: 'old' }, { pillar: 'gone' }];
    const rows = pillarCounts(tiles, lists);
    assert.deepEqual(rows.map((r) => [r.label, r.count]), [['Styling', 1], ['No pillar', 2], ['Other pillars', 2]]);
    assert.equal(rows.reduce((n, r) => n + r.count, 0), tiles.length);
    assert.deepEqual(pillarCounts([{ pillar: 'styling' }], lists).map((r) => r.label), ['Styling'], 'no empty extra rows');
});

test('Feed hides the Posts / All work switch, which does nothing there', () => {
    assert.match(source('components/instagramCalendar.jsx'), /\{view === 'feed' \? null : <Seg label="Show" /);
});

/* ---------------------------------------------------------------- phase C: the post preview */
test('a caption of exactly 125 characters is shown whole', () => {
    const caption = `${'a'.repeat(60)} ${'b'.repeat(64)}`;
    assert.equal(caption.length, CAPTION_SHOWN);
    assert.deepEqual(captionShown(caption), { text: caption, cut: false });
});

test('a longer caption is cut at the last whole word inside 125 characters', () => {
    assert.deepEqual(captionShown(`${'a'.repeat(120)} bcdefgh`), { text: 'a'.repeat(120), cut: true });
});

test('a word ending exactly on the 125th character is kept', () => {
    const first = `${'a'.repeat(100)} ${'b'.repeat(24)}`;
    assert.equal(first.length, CAPTION_SHOWN);
    assert.deepEqual(captionShown(`${first} tail`), { text: first, cut: true });
});

test('two spaces at the cut leave no space before "more"', () => {
    assert.deepEqual(captionShown(`${'a'.repeat(100)}  ${'b'.repeat(30)}`), { text: 'a'.repeat(100), cut: true });
});

test('a line break counts as a gap between words', () => {
    assert.deepEqual(captionShown(`${'a'.repeat(120)}\n${'b'.repeat(10)}`), { text: 'a'.repeat(120), cut: true });
});

test('one word longer than 125 characters is cut where it reaches the limit', () => {
    assert.deepEqual(captionShown('z'.repeat(200)), { text: 'z'.repeat(CAPTION_SHOWN), cut: true });
});

test('no caption, or only spaces, shows nothing and is not cut', () => {
    assert.deepEqual(captionShown(''), { text: '', cut: false });
    assert.deepEqual(captionShown(undefined), { text: '', cut: false });
    assert.deepEqual(captionShown('   \n '), { text: '', cut: false });
});

test('Stories and Reels are drawn 9:16; pictures, carousels and any other format 4:5', () => {
    assert.deepEqual(['story', 'reel', 'carousel', 'image', 'gif', undefined].map(frameShape), ['tall', 'tall', 'feed', 'feed', 'feed', 'feed']);
});

test('the story page stays on a frame that exists when frames are removed', () => {
    assert.equal(storyPageAt(0, 3), 0);
    assert.equal(storyPageAt(2, 3), 2);
    assert.equal(storyPageAt(4, 3), 2, 'the last frame, not an empty page');
    assert.equal(storyPageAt(-1, 3), 0);
});

test('the full post shows the preview only with the new look, drawn from the same draft as the fields', () => {
    const stage = source('components/instagramPostStage.jsx');
    assert.match(stage, /const look = useNewLook\(\);/);
    assert.match(stage, /\{look \? <div className="ig-full-main">\{fields\}<div className="ig-phone-col"><PostPreview page=\{page\} draft=\{asSeen\(form\.draft, page\.script\)\}\/><\/div><\/div> : fields\}/);
    assert.equal(stage.match(/<PostPreview /g).length, 1, 'on the full post only, not the panel');
});

test('the preview reads and saves nothing, and shows Story frames as they would be saved', () => {
    const preview = source('components/instagramPreview.jsx');
    assert.doesNotMatch(preview, /useApi|api\.(get|post|patch|put|del)/);
    assert.match(preview, /<StoryPages frames=\{storyFramesToSend\(draft\.story_frames\)\}\/>/);
    assert.match(preview, /pillarColour\(page\.lists, draft\.pillar\)/);
});

/* ---------------------------------------------------------------- phase D: Creators and Collaborations */
test('engagement is good from 2.5%, usual from 1.2%, low under it, as the owner chose', () => {
    assert.equal(ENGAGEMENT_GOOD, 0.025);
    assert.equal(ENGAGEMENT_USUAL, 0.012);
    assert.deepEqual([0.04, 0.025, 0.0249, 0.012, 0.0119, 0].map(engagementTone), ['good', 'good', 'usual', 'usual', 'low', 'low']);
});

test('no engagement figure gets no colour', () => {
    assert.deepEqual([null, undefined, Number.NaN, Infinity, '0.03'].map(engagementTone), ['', '', '', '', '']);
});

test('the followers bar grows on a log scale from 1,000 to 1,000,000 followers', () => {
    assert.equal(followersBar(0), 0);
    assert.equal(followersBar(null), 0);
    assert.equal(followersBar(undefined), 0);
    assert.equal(followersBar(500), 0.04, 'any followers show a sliver');
    assert.equal(followersBar(1000), 0.04);
    assert.ok(Math.abs(followersBar(31623) - 0.5) < 0.001, 'halfway in the log scale');
    assert.equal(followersBar(1000000), 1);
    assert.equal(followersBar(5000000), 1, 'never longer than full');
});

test('a creator\'s initials come from the name, else the handle', () => {
    assert.equal(creatorInitials({ display_name: 'Anna Lee', handle: 'linen.home' }), 'AL');
    assert.equal(creatorInitials({ display_name: '', handle: 'linen.home' }), 'LH');
    assert.equal(creatorInitials({ handle: 'cozy_corner_co' }), 'CC');
    assert.equal(creatorInitials({ handle: 'cozy' }), 'CO');
    assert.equal(creatorInitials({ handle: '_' }), '?');
    assert.equal(creatorInitials({}), '?');
    assert.equal(creatorInitials({ display_name: 'Anna \u{1F338}Lee' }), 'AL', 'an emoji is never half a letter');
    assert.equal(creatorInitials({ display_name: '\u{1F338} \u{2728}', handle: 'zoe' }), 'ZO', 'a name of emoji only falls back to the handle');
});

test('a rate of two counts rounds once to one decimal and never shows NaN or Infinity', () => {
    assert.equal(perText(2, 3), '0.7');
    assert.equal(perText(4, 2), '2');
    assert.equal(perText(1, 8), '0.1');
    assert.equal(perText(0, 5), '0');
    assert.equal(perText(3, 0), '\u2014');
    assert.equal(perText(0, 0), '\u2014');
    assert.equal(perText(undefined, 4), '\u2014');
});

test('Collaborations shows posts per gift, and code orders per post only when sales could be read', () => {
    const f = { gifts: 10, posts: 4, code_orders: 6 };
    assert.deepEqual(collabRates(f, true), { postsPerGift: '0.4', ordersPerPost: '1.5' });
    assert.deepEqual(collabRates(f, false), { postsPerGift: '0.4', ordersPerPost: '\u2014' });
    assert.deepEqual(collabRates({ gifts: 0, posts: 0, code_orders: 0 }, true), { postsPerGift: '\u2014', ordersPerPost: '\u2014' });
});

test('Creators and Collaborations follow the switch and keep the old rows and figures otherwise', () => {
    const creators = source('components/instagramCreators.jsx');
    assert.match(creators, /const look = useNewLook\(\);/);
    assert.match(creators, /const Row = look \? LookCreatorRow : PlainCreatorRow;/);
    assert.match(creators, /<CreatorRing creator=\{c\} gifted=\{c\.gifted_rounds\}\/>/);
    assert.match(creators, /<td colSpan=\{2\} className="num">\{notRead\}<\/td>/, 'one quiet Not read yet for both numbers');
    const collabs = source('components/instagramCollabs.jsx');
    assert.match(collabs, /\{look \? <LookFigures f=\{f\} salesOn=\{r\.sales_available\}\/> : \(<>/);
    assert.match(collabs, /\{look \? <EngagementRate rate=\{c\.engagement\}\/> : rateText\(c\.engagement\)\}/);
    assert.match(collabs, /lines=\{salesOn \? moneyLines\(f\.net\) : undefined\}/, 'each currency on its own line, none hidden');
});

test('the ring is warm only once a gift was sent; no count gives a plain ring', () => {
    const look = source('components/instagramLook.jsx');
    assert.match(look, /const warm = gifted > 0;/);
});

test('a sales figure in two currencies gives one line per currency, the same figures as the joined text', () => {
    const net = { USD: 123456, GBP: 5000 };
    const lines = moneyLines(net);
    assert.equal(lines.length, 2);
    assert.equal(lines.join(' \u00b7 '), moneyText(net));
    assert.deepEqual(moneyLines({}), ['\u2014']);
    assert.deepEqual(moneyLines({ USD: 0 }), ['\u2014']);
});
