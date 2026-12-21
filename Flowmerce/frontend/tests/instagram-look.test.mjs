// Run with: node --test tests/instagram-look.test.mjs   (from the frontend folder; no packages needed)
// The Flowmerce look for Instagram (owner, 21 Dec 2026; docs/plans/instagram-look.md), phase A: the step dots' late
// mark, Today's three figures and the plan card's stripe and line, and the pages wired to the switch.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { FORMAT_ICON, stageDots } from '../src/lib/instagram.js';
import { LATE_FOLDED, lateShown, planLine, planState, todayFigures } from '../src/lib/instagramLook.js';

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
