/**
 * CRO team tasks (managers' request, 10 Dec 2026; docs/plans/cro-team-tasks.md): the pure helpers the Assign box and
 * the Team tasks page share, so they can be tested without a browser. The tasks themselves, whether one is late and
 * the store's own "today" come from the Python API (/api/cro/tasks); nothing here reads the clock.
 */

export const ROLES = [
    { key: 'developer', label: 'Developer' },
    { key: 'graphic_designer', label: 'Graphic designer' },
    { key: 'listing', label: 'Listing' },
    { key: 'pricing', label: 'Pricing' },
    { key: 'other', label: 'Other' },
];
export const TASK_STATUS = [{ key: 'todo', label: 'To do' }, { key: 'doing', label: 'Doing' }, { key: 'done', label: 'Done' }];
export const TASK_TONE = { todo: 'neutral', doing: 'info', done: 'ok' };
// While a request writes a Done task's Change log line or check, its column holds this claim (cro/tasks.py).
const CLAIM_PREFIX = 'writing:';
/** Whether a task's change_log_id or experiment_id holds a real id (not empty, not a claim). */
export const isFinished = (id) => !!id && !String(id).startsWith(CLAIM_PREFIX);
/** A task from Site health's "Why taps are slow on phones" (cro/tap_checks.py KEY_PREFIX, owner 16 Dec 2026): Done starts
 * no before/after check; the fix is judged on the phone tap trend. */
export const judgedOnTapTrend = (task) => String(task.source_key ?? '').startsWith('tap_check:');
/** A Done task whose Change log line or check is not there yet: pressing Done again retries them (reviewer, 10 Dec 2026). */
export const doneUnfinished = (task) => task.status === 'done'
    && (!isFinished(task.change_log_id) || (!isFinished(task.experiment_id) && !judgedOnTapTrend(task)));
/** Whether pressing a status button does anything: another status, or Done again to finish a Done task. */
export const canPress = (task, status) => task.status !== status || (status === 'done' && doneUnfinished(task));
export const NOBODY = '';   // the person filter / row for tasks not given to anyone yet

export const roleLabel = (key) => ROLES.find((r) => r.key === key)?.label ?? 'Other';
export const statusLabel = (key) => TASK_STATUS.find((s) => s.key === key)?.label ?? key;

/** Money at stake from whole cents, as whole dollars ("$812"), or null when the card had no estimate. */
export const moneyAtStake = (cents) => (cents === null || cents === undefined ? null : `$${Math.round(cents / 100).toLocaleString('en-US')}`);

/** The tasks a filter keeps: each of role, person and status is either '' / undefined (any) or one value. */
export function filterTasks(tasks, { role, person, status } = {}) {
    return tasks.filter((t) => (!role || t.role === role) && (person === undefined || person === null || person === 'any' || (t.person ?? NOBODY) === person)
        && (!status || t.status === status));
}

const toDate = (iso) => new Date(`${iso}T12:00:00Z`);
const toIso = (d) => d.toISOString().slice(0, 10);

/** The Monday of the week a day (YYYY-MM-DD) falls in. */
export function mondayOf(iso) {
    const d = toDate(iso);
    d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
    return toIso(d);
}

/** The seven days (YYYY-MM-DD) of the week starting on `monday`, moved by `weeks` weeks. */
export function weekDays(monday, weeks = 0) {
    const d = toDate(monday);
    d.setUTCDate(d.getUTCDate() + weeks * 7);
    return Array.from({ length: 7 }, (_, i) => {
        const day = new Date(d);
        day.setUTCDate(d.getUTCDate() + i);
        return toIso(day);
    });
}

/**
 * The week calendar: one row per person (the active team first, in list order, then anyone else a task names, then
 * "Not given to anyone" when a task has no person), each with that person's tasks due on each day of `days`. Rows are
 * kept only when the person is on the team list or has a task due that week.
 */
export function weekRows(tasks, people, days) {
    const inWeek = tasks.filter((t) => t.due_date && days.includes(t.due_date));
    const names = [...people.filter((p) => p.active !== false).map((p) => p.name)];
    for (const t of inWeek) if (t.person && !names.includes(t.person)) names.push(t.person);
    if (inWeek.some((t) => !t.person)) names.push(NOBODY);
    return names.map((name) => ({
        person: name,
        days: Object.fromEntries(days.map((d) => [d, inWeek.filter((t) => (t.person ?? NOBODY) === name && t.due_date === d)])),
    }));
}

/** The people the Assign box offers for a role: those who do that role first, then the rest of the active team. */
export function peopleFor(people, role) {
    const active = people.filter((p) => p.active !== false);
    return [...active.filter((p) => p.roles?.includes(role)), ...active.filter((p) => !p.roles?.includes(role))];
}
