'use client';
/*
 * CRO team tasks (managers' request, 10 Dec 2026; docs/plans/cro-team-tasks.md), shown while CRO_TEAM_TASKS is on:
 *
 *   AssignDialog    "Assign" on an Action plan card: role, person, due date. Flowmerce never changes the Shopify store,
 *                   so a fix is given to someone (POST /api/cro/tasks); assigning again changes the same task.
 *   TaskStatusSeg   To do / Doing / Done for one task (POST /api/cro/tasks/status). Done writes the Change log line
 *                   and starts the before/after check once; a part that could not start comes back as a warning.
 *   TeamTasksPage   CRO > Team tasks: one request on open (GET /api/cro/tasks, tasks and team list together), a week
 *                   calendar with one row per person, the list of tasks (15 a page) and the team list. Filters for role,
 *                   person and status; the brand is the top bar's (on All both brands show, each tagged).
 * Saves fail loudly with the card's name (toast); missing tables are a notice under Updates and the page stays usable.
 */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useApp, useChangeable } from '../lib/app';
import { fmtDay } from '../lib/format';
import { NOBODY, ROLES, TASK_STATUS, TASK_TONE, canPress, doneUnfinished, filterTasks, isFinished, judgedOnTapTrend, mondayOf, moneyAtStake, peopleFor, roleLabel, statusLabel, weekDays, weekRows } from '../lib/croTasks';
import { CroEmpty, ExplainedError } from './cro';
import { Icon } from './Icon';
import { InfoMark } from './croOverview';
import { Notice } from './notices';
import { Dialog, useToast } from './overlays';
import { BrandTag, Button, Card, Field, LoadingBlock, Paged, Pill } from './ui';

const ANY = 'any';
const WEEKDAY = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

/** Give one Action plan card to someone. `card` is the recommendation (with its `task` once given). */
export function AssignDialog({ brand, card, people, onSaved, onClose }) {
    const toast = useToast();
    const task = card.task;
    const [role, setRole] = useState(task?.role ?? 'developer');
    const [person, setPerson] = useState(task?.person ?? '');
    const [due, setDue] = useState(task?.due_date ?? '');
    const [saving, setSaving] = useState(false);
    const offered = peopleFor(people ?? [], role);
    const save = async () => {
        setSaving(true);
        try {
            const res = await api.post(`/cro/tasks${qs({ brand })}`, { key: card.key, role, person, due_date: due });
            toast.ok(`${res.created ? 'Assigned' : 'Changed'}: ${res.title.slice(0, 60)} → ${res.person || res.role_label}${res.due_date ? `, due ${fmtDay(res.due_date)}` : ''}.`);
            onSaved(res);
        } catch (e) { toast.error(e); setSaving(false); }
    };
    return (<Dialog title={task ? 'Change who does this' : 'Assign this fix'} sub={card.title} onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" icon="users" loading={saving} disabled={saving} onClick={save}>{task ? 'Save' : 'Assign'}</Button></>}>
      <div className="col" style={{ gap: 12 }}>
        <p className="muted small" style={{ margin: 0 }}>The team makes the change on the store; Flowmerce only keeps the task, writes the Change log when it is Done and measures the result.</p>
        <Field label="Role"><select className="input" value={role} onChange={(e) => setRole(e.target.value)} data-autofocus>{ROLES.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}</select></Field>
        <Field label="Person" hint={people?.length ? null : 'Add the team on CRO > Team tasks to choose a person.'}>
          <select className="input" value={person} onChange={(e) => setPerson(e.target.value)}>
            <option value="">Nobody yet</option>
            {offered.map((p) => <option key={p.name} value={p.name}>{p.name}{p.roles?.includes(role) ? '' : ` (${p.roles?.map(roleLabel).join(', ') || 'no role'})`}</option>)}
            {person && !offered.some((p) => p.name === person) ? <option value={person}>{person}</option> : null}
          </select>
        </Field>
        <Field label="Due date"><input className="input" type="date" value={due} onChange={(e) => setDue(e.target.value)}/></Field>
      </div>
    </Dialog>);
}

/** Change a task's status with the toasts every screen shows; `onSaved` gets the stored task. */
export function useTaskStatus(brand, onSaved) {
    const toast = useToast();
    const [saving, setSaving] = useState(null);
    const set = async (task, status) => {
        setSaving(task.source_key);
        try {
            const res = await api.post(`/cro/tasks/status${qs({ brand: task.brand ?? brand })}`, { key: task.source_key, status });
            if (res.warnings?.length) res.warnings.forEach((w) => toast.error(new Error(w)));
            else if (status === 'done') toast.ok(`Done: ${res.title.slice(0, 60)}. Written to the Change log; its result is measured from ${fmtDay(res.done_on)}.`);
            else toast.ok(`${res.title.slice(0, 60)}: ${statusLabel(status)}.`);
            onSaved(res);
        } catch (e) { toast.error(e); }
        finally { setSaving(null); }
    };
    return { saving, set };
}

export function TaskStatusSeg({ task, saving, onStatus }) {
    return (<span className={`seg sm${saving ? ' busy' : ''}`} role="group" aria-label={`Status of ${task.title}`}>
      {TASK_STATUS.map((s) => <button key={s.key} type="button" aria-pressed={task.status === s.key} disabled={saving || !onStatus}
        title={s.key === 'done' && doneUnfinished(task) ? 'Press Done again to finish its Change log line and check' : undefined}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); if (canPress(task, s.key)) onStatus(s.key); }}>{s.label}</button>)}
    </span>);
}

/** Who, when and the status of a task, as chips for a card's folded line or a list row. */
export function TaskChips({ task, brands }) {
    return (<>
      {brands ? <BrandTag id={task.brand} brands={brands}/> : null}
      <span className="lane-chip plain" title="Role and person"><Icon name="users" size="sm"/>{task.person ? `${task.person} · ` : ''}{task.role_label ?? roleLabel(task.role)}</span>
      {task.due_date ? <span className={`lane-chip ${task.overdue ? 'lane-due' : 'plain'}`} title="Due date">{task.overdue ? 'Overdue · ' : 'Due '}{fmtDay(task.due_date)}</span> : null}
      <Pill tone={TASK_TONE[task.status]}>{statusLabel(task.status)}</Pill>
    </>);
}

/* ------------------------------------------------------------------ the page */
export function TeamTasksPage({ brand }) {
    const q = useApi(`/cro/tasks${qs({ brand })}`);
    const { me } = useApp();
    const [role, setRole] = useState('');
    const [person, setPerson] = useState(ANY);
    const [status, setStatus] = useState('');
    const [weeks, setWeeks] = useState(0);
    const change = useTaskStatus(brand, () => q.reload());
    const canChange = useChangeable('cro');
    if (q.error) return <ExplainedError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={5}/>;
    const d = q.data;
    const today = d.today[brand] ?? d.today.ridhi ?? Object.values(d.today)[0];
    const shown = filterTasks(d.tasks, { role, person, status });
    const days = weekDays(mondayOf(today), weeks);
    const rows = weekRows(shown, person === ANY ? d.people : d.people.filter((p) => p.name === person), days);
    const names = [...new Set([...d.people.filter((p) => p.active !== false).map((p) => p.name), ...d.tasks.map((t) => t.person).filter(Boolean)])];
    const late = d.tasks.filter((t) => t.overdue);
    return (<div className="layout-grid tt-page">
      {d.error ? <Notice tone="warn" title="Team tasks are not ready">{d.error}</Notice> : null}
      {late.length ? <Notice tone="warn" title={`${late.length} task${late.length > 1 ? 's' : ''} overdue:`}>{late.slice(0, 3).map((t) => `${t.title.slice(0, 60)} (${t.person || t.role_label})`).join('; ')}</Notice> : null}
      <div className="span-12 tt-filters" role="group" aria-label="Filter the tasks">
        <label className="tt-filter"><span>Role</span><select className="input sm" value={role} onChange={(e) => setRole(e.target.value)}><option value="">All roles</option>{ROLES.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}</select></label>
        <label className="tt-filter"><span>Person</span><select className="input sm" value={person} onChange={(e) => setPerson(e.target.value)}><option value={ANY}>Everyone</option>{names.map((n) => <option key={n} value={n}>{n}</option>)}<option value={NOBODY}>Not given to anyone</option></select></label>
        <label className="tt-filter"><span>Status</span><select className="input sm" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Any status</option>{TASK_STATUS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</select></label>
        <span className="muted small tt-count">{shown.length} of {d.tasks.length} tasks · Done ones from the last 30 days</span>
      </div>
      <Card className="span-12" title={<>Who does what this week <InfoMark text="Each task sits on its due day. Tasks without a due date are in the list below."/></>}
        actions={<div className="row" style={{ gap: 6 }}>
          <Button size="sm" variant="ghost" iconOnly icon="chevronLeft" aria-label="Week before" onClick={() => setWeeks(weeks - 1)}/>
          <Button size="sm" variant={weeks === 0 ? 'secondary' : 'ghost'} onClick={() => setWeeks(0)}>This week</Button>
          <Button size="sm" variant="ghost" iconOnly icon="chevronRight" aria-label="Week after" onClick={() => setWeeks(weeks + 1)}/>
        </div>}>
        <WeekGrid rows={rows} days={days} today={today}/>
      </Card>
      <Card className="span-12" title="All tasks" sub="Open by due date, then Done · click one for the fix">
        {shown.length ? (<Paged rows={shown} size={15} resetKey={`${role}|${person}|${status}`}>
          {(page) => <div className="col" style={{ gap: 8 }}>{page.map((t) => <TaskRow key={`${t.brand}:${t.source_key}`} task={t} brands={brand === 'all' ? me.brands : null}
            saving={change.saving === t.source_key} onStatus={canChange ? (s) => change.set(t, s) : null}/>)}</div>}
        </Paged>) : <CroEmpty icon="checkCircle" title={d.tasks.length ? 'No task matches these filters' : 'No tasks yet'}>{canChange ? <>Give a fix to someone with &ldquo;Assign&rdquo; on an Action plan card.</> : 'Fixes given to someone on the Action plan show here.'}</CroEmpty>}
      </Card>
      <TeamCard brand={brand === 'all' ? 'ridhi' : brand} people={d.people} disabled={!d.available} canChange={canChange} onSaved={q.reload}/>
    </div>);
}

/** The week calendar: a row per person, a column per day; on a phone each row lists only the days with tasks. */
function WeekGrid({ rows, days, today }) {
    if (!rows.length) return <div className="muted small">Nobody on the team list and no task due this week.</div>;
    return (<div className="tt-week" role="table" aria-label="Tasks by person and due day">
      <div className="tt-week-row tt-week-head" role="row">
        <span role="columnheader" className="tt-person">Person</span>
        {days.map((d, i) => <span key={d} role="columnheader" className={d === today ? 'tt-today' : ''}>{WEEKDAY[i]} {fmtDay(d)}</span>)}
      </div>
      {rows.map((r) => (<div key={r.person || 'nobody'} className="tt-week-row" role="row">
        <span role="rowheader" className="tt-person strong">{r.person || 'Not given to anyone'}</span>
        {days.map((d, i) => (<span key={d} role="cell" className={`tt-cell${d === today ? ' tt-today' : ''}${r.days[d].length ? '' : ' tt-empty'}`}>
          <span className="tt-day-label">{WEEKDAY[i]} {fmtDay(d)}</span>
          {r.days[d].map((t) => <span key={`${t.brand}:${t.source_key}`} className={`tt-chip ${t.status}${t.overdue ? ' late' : ''}`} title={`${t.title} · ${t.role_label} · ${statusLabel(t.status)}`}>{t.title}</span>)}
        </span>))}
      </div>))}
    </div>);
}

function TaskRow({ task, brands, saving, onStatus }) {
    const money = moneyAtStake(task.money_at_stake_cents);
    return (<details className={`act2 tt-row${task.status === 'done' ? ' dim' : ''}`}>
      <summary className="act2-head tt-row-head">
        <span className="act2-titles">
          <span className={`act2-title${task.status === 'done' ? ' done' : ''}`}>{task.title}</span>
          <span className="act2-meta"><TaskChips task={task} brands={brands}/></span>
        </span>
        <span className="act2-money"><b className="num">{money ? `≈ ${money}` : '—'}</b><span>{money ? 'at stake / 28 days' : 'not estimated'}</span></span>
        <TaskStatusSeg task={task} saving={saving} onStatus={onStatus}/>
      </summary>
      <div className="act2-body">
        {task.page_path ? <p className="small" style={{ margin: '0 0 6px' }}><b>Page:</b> {task.page_path}</p> : null}
        {task.evidence ? <p className="small" style={{ margin: '0 0 6px' }}><b>Evidence:</b> {task.evidence}</p> : null}
        {task.suggested_fix ? (<div><div className="act-label"><Icon name="checkCircle" size="sm"/>Suggested fix</div>
          <ol className="act-steps">{task.suggested_fix.split('\n').map((x) => <li key={x}>{x}</li>)}</ol></div>) : null}
        {task.status === 'done' ? <p className="muted small" style={{ margin: '6px 0 0' }}>Done {fmtDay(task.done_on)}. {isFinished(task.change_log_id) ? 'In the Change log.' : 'Not in the Change log yet: press Done again.'} {judgedOnTapTrend(task) ? 'Judge it on Site health\'s phone tap trend in about 4 weeks.' : isFinished(task.experiment_id) ? 'Its result is measured under Action plan > "Did our fixes work?".' : 'Its check has not started: press Done again.'}</p> : null}
      </div>
    </details>);
}

/** The team list the Assign box offers: first names and the roles each person does (no emails or phones). */
function TeamCard({ brand, people, disabled, canChange, onSaved }) {
    const toast = useToast();
    const [edit, setEdit] = useState(null);   // null = reading; otherwise the rows being edited
    const [saving, setSaving] = useState(false);
    const active = people.filter((p) => p.active !== false);
    const start = () => setEdit(active.length ? active.map((p) => ({ name: p.name, roles: p.roles ?? [] })) : [{ name: '', roles: [] }]);
    const change = (i, patch) => setEdit(edit.map((p, j) => (j === i ? { ...p, ...patch } : p)));
    const toggle = (i, role) => change(i, { roles: edit[i].roles.includes(role) ? edit[i].roles.filter((r) => r !== role) : [...edit[i].roles, role] });
    const save = async () => {
        setSaving(true);
        try {
            await api.put(`/cro/team${qs({ brand })}`, { people: edit.filter((p) => p.name.trim()).map((p) => ({ name: p.name.trim(), roles: p.roles })) });
            toast.ok('Team list saved.');
            setEdit(null);
            onSaved();
        } catch (e) { toast.error(e); }
        finally { setSaving(false); }
    };
    return (<Card className="span-12" title={<>Team <InfoMark text="Who can be given a task, and the roles each person does. First names only; both brands share this list."/></>} sub="Who can be given a task"
      actions={edit ? <><Button size="sm" variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button size="sm" variant="primary" loading={saving} disabled={saving} onClick={save}>Save team</Button></>
          : canChange ? <Button size="sm" icon="edit" disabled={disabled} onClick={start}>Edit team</Button> : null}>
      {!edit ? (active.length ? <div className="tt-team">{active.map((p) => <span key={p.name} className="lane-chip plain"><Icon name="users" size="sm"/><b>{p.name}</b>&nbsp;· {p.roles?.length ? p.roles.map(roleLabel).join(', ') : 'no role yet'}</span>)}</div>
          : <div className="muted small">Nobody on the list yet.{canChange ? <> Press &ldquo;Edit team&rdquo; to add the people who make the fixes.</> : null}</div>)
          : (<div className="col" style={{ gap: 10 }}>
            {edit.map((p, i) => (<div key={i} className="tt-team-row">
              <input className="input sm" value={p.name} maxLength={100} placeholder="First name" aria-label={`Name of person ${i + 1}`} onChange={(e) => change(i, { name: e.target.value })}/>
              <span className="row" style={{ gap: 10, flexWrap: 'wrap' }}>{ROLES.map((r) => <label key={r.key} className="small row" style={{ gap: 4 }}><input type="checkbox" checked={p.roles.includes(r.key)} onChange={() => toggle(i, r.key)}/>{r.label}</label>)}</span>
              <Button size="sm" variant="ghost" iconOnly icon="close" aria-label={`Remove ${p.name || `person ${i + 1}`}`} onClick={() => setEdit(edit.filter((_, j) => j !== i))}/>
            </div>))}
            <div><Button size="sm" icon="plus" onClick={() => setEdit([...edit, { name: '', roles: [] }])}>Add person</Button></div>
            <div className="muted xs">Someone taken off the list keeps the tasks already given to them.</div>
          </div>)}
    </Card>);
}
