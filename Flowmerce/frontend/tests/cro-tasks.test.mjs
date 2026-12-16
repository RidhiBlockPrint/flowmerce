// Run with: node --test tests/   (from the frontend folder; no packages needed)
// CRO team tasks (managers, 10 Dec 2026): the helpers behind the Assign box and the Team tasks page.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { NOBODY, filterTasks, mondayOf, moneyAtStake, peopleFor, roleLabel, weekDays, weekRows } from '../src/lib/croTasks.js';

const task = (title, extra = {}) => ({ source_key: title, title, role: 'developer', person: 'Asha', status: 'todo', due_date: null, ...extra });

test('the week starts on Monday, also when the week crosses the month and year end', () => {
    assert.equal(mondayOf('2026-12-31'), '2026-12-28');   // a Thursday
    assert.equal(mondayOf('2027-01-03'), '2026-12-28');   // the Sunday of that week
    assert.equal(mondayOf('2026-12-28'), '2026-12-28');   // a Monday is its own week
    assert.deepEqual(weekDays('2026-12-28'), ['2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02', '2027-01-03']);
});

test('moving a week back or forward crosses the month end and the end of February', () => {
    assert.deepEqual(weekDays('2026-12-28', -1).slice(0, 1), ['2026-12-21']);
    assert.deepEqual(weekDays('2027-02-22', 1), ['2027-03-01', '2027-03-02', '2027-03-03', '2027-03-04', '2027-03-05', '2027-03-06', '2027-03-07']);
});

test('each task sits on its due day in its person\'s row, and the last day of the month is in the week', () => {
    const days = weekDays('2026-12-28');
    const rows = weekRows([task('a', { due_date: '2026-12-31' }), task('b', { due_date: '2027-01-01', person: 'Ravi' }), task('c', { due_date: '2027-01-04' })],
        [{ name: 'Asha', roles: ['developer'] }], days);
    assert.deepEqual(rows.map((r) => r.person), ['Asha', 'Ravi']);   // Ravi is not on the list but has a task this week
    assert.deepEqual(rows[0].days['2026-12-31'].map((t) => t.title), ['a']);
    assert.deepEqual(rows[1].days['2027-01-01'].map((t) => t.title), ['b']);
    assert.equal(Object.values(rows[0].days).flat().some((t) => t.title === 'c'), false, 'next week\'s task is not shown');
});

test('tasks given to nobody get their own row; people off the list without tasks do not', () => {
    const rows = weekRows([task('a', { person: null, due_date: '2026-12-29' })], [{ name: 'Old', active: false }], weekDays('2026-12-28'));
    assert.deepEqual(rows.map((r) => r.person), [NOBODY]);
});

test('the filters keep only matching tasks; person "" means not given to anyone', () => {
    const all = [task('a'), task('b', { role: 'pricing', status: 'done' }), task('c', { person: null })];
    assert.deepEqual(filterTasks(all, { role: 'pricing' }).map((t) => t.title), ['b']);
    assert.deepEqual(filterTasks(all, { status: 'todo' }).map((t) => t.title), ['a', 'c']);
    assert.deepEqual(filterTasks(all, { person: NOBODY }).map((t) => t.title), ['c']);
    assert.deepEqual(filterTasks(all, { person: 'any' }).map((t) => t.title), ['a', 'b', 'c']);
    assert.deepEqual(filterTasks(all, { person: 'Asha', role: 'developer' }).map((t) => t.title), ['a']);
});

test('the Assign box offers people who do the role first, and never inactive people', () => {
    const team = [{ name: 'Ravi', roles: ['pricing'] }, { name: 'Asha', roles: ['developer'] }, { name: 'Old', roles: ['developer'], active: false }];
    assert.deepEqual(peopleFor(team, 'developer').map((p) => p.name), ['Asha', 'Ravi']);
});

test('money at stake shows whole dollars from cents, and nothing when it was not estimated', () => {
    assert.equal(moneyAtStake(81235), '$812');
    assert.equal(moneyAtStake(0), '$0');
    assert.equal(moneyAtStake(null), null);
    assert.equal(roleLabel('graphic_designer'), 'Graphic designer');
    assert.equal(roleLabel('nope'), 'Other');
});

// The demo answers the same calls as the API (cro/service.py), so the demo preview can show the whole flow.
import { demoRequest } from '../src/demo/index.js';

test('demo: assigning a card twice gives one task, and Done writes one Change log line', async () => {
    const plan = await demoRequest('GET', '/cro/recommendations?brand=cpc');
    const card = plan.recommendations[0];
    assert.equal(plan.tasks_available, true);
    const first = await demoRequest('POST', '/cro/tasks?brand=cpc', { key: card.key, role: 'developer', person: 'Demo Asha', due_date: '2026-12-31' });
    const again = await demoRequest('POST', '/cro/tasks?brand=cpc', { key: card.key, role: 'pricing', person: 'Demo Meera' });
    assert.equal(first.created, true);
    assert.equal(again.created, false);
    const board = await demoRequest('GET', '/cro/tasks?brand=all');
    assert.equal(board.tasks.filter((t) => t.source_key === card.key).length, 1);
    assert.equal(board.tasks[0].role, 'pricing');
    const before = (await demoRequest('GET', '/cro/change-log?brand=cpc')).entries.length;
    await demoRequest('POST', '/cro/tasks/status?brand=cpc', { key: card.key, status: 'done' });
    await demoRequest('POST', '/cro/tasks/status?brand=cpc', { key: card.key, status: 'done' });
    const log = (await demoRequest('GET', '/cro/change-log?brand=cpc')).entries;
    assert.equal(log.length, before + 1);
    assert.match(log[0].change, /^Fixed: .*\(Pricing, Demo Meera\)$/);
});

test('Done can be pressed again only while its Change log line or check is missing', async () => {
    const { canPress, doneUnfinished, isFinished } = await import('../src/lib/croTasks.js');
    const done = task('a', { status: 'done', change_log_id: '41', experiment_id: 'exp-1' });
    assert.equal(canPress(done, 'done'), false, 'a finished Done does nothing');
    assert.equal(canPress(done, 'doing'), true);
    assert.equal(canPress({ ...done, change_log_id: null }, 'done'), true);
    assert.equal(canPress({ ...done, experiment_id: 'writing:2026-12-01T06:30:00' }, 'done'), true);
    assert.equal(canPress(task('b'), 'todo'), false, 'the status it already has does nothing');
    assert.equal(doneUnfinished({ ...done, status: 'doing', change_log_id: null }), false);
    assert.equal(isFinished('writing:2026-12-01T06:30:00'), false);
});

test('a Done tap-speed task needs no check, so Done is not offered again for it', async () => {
    const { canPress, doneUnfinished, judgedOnTapTrend } = await import('../src/lib/croTasks.js');
    const tapDone = task('a', { source_key: 'tap_check:meta_pixel', status: 'done', change_log_id: '41', experiment_id: null });
    assert.equal(judgedOnTapTrend(tapDone), true);
    assert.equal(doneUnfinished(tapDone), false);
    assert.equal(canPress(tapDone, 'done'), false);
    assert.equal(doneUnfinished({ ...tapDone, change_log_id: null }), true, 'its Change log line is still needed');
    assert.equal(judgedOnTapTrend(task('b', { source_key: 'landing_fix:/collections/quilts' })), false);
});
