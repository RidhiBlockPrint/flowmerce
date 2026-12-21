'use client';
/*
 * Instagram > Today (owner, 17 Dec 2026; docs/plans/instagram-calendar.md): what is late, due today and due in the
 * next 7 days, for one person or everyone, so nobody has to open the calendar to know what to work on. India's date
 * decides "today" and "late" (the team works there). One request on open (GET /api/instagram/today); the person chosen
 * is kept in this browser. Each row opens its post; the step's own page is one click from the post's step list.
 * Late work is read apart from this week's, most recent first, so old steps never push today's out; past 200 late
 * steps the Late card says how many there are in all.
 * Also the organic-first check: this month's share of posts with AI-made media per brand (owner: none, or 5-10% at most).
 * While INSTAGRAM_CREATOR_WORK is on, a Creators card (same request) lists gift-round reminders and creator re-checks,
 * late first; each opens its round or creator over Collaborations or Creators.
 * While INSTAGRAM_NEW_LOOK is on (owner, 21 Dec 2026; docs/plans/instagram-look.md, 2.2) the page opens with Today's
 * plan card (three figures counted from this same answer), and Late shows its 5 most recent until "Show all late".
 * Every list here shows 15 rows a page, with Previous / Next (owner, 21 Dec 2026).
 */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDay } from '../lib/format';
import { IG_ROWS, aiLine } from '../lib/instagram';
import { handleText } from '../lib/instagramCreators';
import { LATE_FOLDED, lateShown, todayFigures } from '../lib/instagramLook';
import { TodayPlan, useNewLook } from './instagramLook';
import { useSearchParams } from '../lib/nav';
import { IgError, StepRow, useReloadAfterPost } from './instagramWork';
import { BrandTag, Card, Empty, LoadingBlock, Paged, Pill } from './ui';

const PERSON_KEY = 'flowmerce.instagram.person';
const GROUPS = [
    ['late', 'Late', 'crit'],
    ['today', 'Due today', 'warn'],
    ['week', 'Next 7 days', 'neutral'],
];
const AI_TONE = { amber: 'warn', red: 'crit' };

export function TodayPage({ brand }) {
    const [person, setPerson] = useState(() => (typeof localStorage === 'undefined' ? '' : localStorage.getItem(PERSON_KEY) ?? ''));
    const q = useApi(`/instagram/today${qs({ brand, person: person || undefined })}`);
    useReloadAfterPost(q);
    const newLook = useNewLook();
    const choose = (id) => { setPerson(id); try { localStorage.setItem(PERSON_KEY, id); } catch { /* private mode: not kept */ } };
    if (q.error) return <IgError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    const pick = <PersonPick people={d.people} person={person} onChoose={choose}/>;
    if (newLook) return <LookToday d={d} pick={pick} onSaved={q.reload}/>;
    const count = GROUPS.reduce((n, [k]) => n + d.groups[k].length, 0);
    return (<div className="layout-grid">
      <div className="span-12 row-wrap" style={{ gap: 12 }}>
        {pick}
        <AiLines ai={d.ai}/>
      </div>
      {count ? GROUPS.filter(([k]) => d.groups[k].length).map(([k, label, tone]) => (
        <Card key={k} className="span-12" title={<>{label} <Pill tone={tone}>{k === 'late' ? d.late_total : d.groups[k].length}</Pill></>}
          sub={k === 'late' && d.late_total > d.groups.late.length ? `The ${d.groups.late.length} most recent of ${d.late_total} late steps. Older ones: Calendar, All work, Late only.` : null}>
          <Paged rows={d.groups[k]} size={IG_ROWS}>{(rows) => (<ul className="col" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 0 }}>
            {rows.map((it) => <StepRow key={`${it.post_id}:${it.step}`} item={it} page={d} onSaved={q.reload}/>)}
          </ul>)}</Paged>
        </Card>))
        : <div className="span-12"><Empty icon="checkCircle" title="Nothing due this week">{person ? 'Nothing is late or due in the next 7 days for this person.' : 'No step is late or due in the next 7 days.'}</Empty></div>}
      {d.creators ? <CreatorReminders groups={d.creators}/> : null}
    </div>);
}

/** The new look: Today's plan card, then Late (most recent first, folded to 5), Due today and Next 7 days. With nothing
 * due the plan card says "All clear" and no empty card is drawn under it. */
function LookToday({ d, pick, onSaved }) {
    const [allLate, setAllLate] = useState(false);
    const figures = todayFigures(d);
    const shown = (k) => (k === 'late' ? lateShown(d.groups.late, allLate) : d.groups[k]);
    const groups = GROUPS.filter(([k]) => d.groups[k].length);
    return (<div className="layout-grid">
      <TodayPlan figures={figures} today={d.today} controls={pick} foot={<div className="ig-plan-foot"><AiLines ai={d.ai}/></div>}/>
      {groups.length ? groups.map(([k, label, tone]) => (
        <Card key={k} className="span-12" title={<>{label} <Pill tone={tone}>{k === 'late' ? d.late_total : d.groups[k].length}</Pill></>}
          sub={lateSub(k, d, allLate)}
          actions={k === 'late' && d.groups.late.length > LATE_FOLDED ? (
            <button type="button" className="btn ghost sm" onClick={() => setAllLate(!allLate)}>{allLate ? 'Show the 5 most recent' : `Show all ${d.groups.late.length} late`}</button>) : null}>
          <Paged rows={shown(k)} size={IG_ROWS} resetKey={k === 'late' ? String(allLate) : ''}>{(rows) => (<ul className="ig-rows">
            {rows.map((it) => <StepRow key={`${it.post_id}:${it.step}`} item={it} page={d} onSaved={onSaved}/>)}
          </ul>)}</Paged>
        </Card>)) : null}
      {d.creators ? <CreatorReminders groups={d.creators}/> : null}
    </div>);
}

/** Late's line: how many it shows of how many, and where the older ones are. Nothing for the other groups. */
function lateSub(k, d, allLate) {
    if (k !== 'late') return null;
    const shown = allLate ? d.groups.late.length : Math.min(LATE_FOLDED, d.groups.late.length);
    if (shown >= d.late_total) return null;
    return `The ${shown} most recent of ${d.late_total} late steps.${d.late_total > d.groups.late.length ? ' Older ones: Calendar, All work, Late only.' : ''}`;
}

function PersonPick({ people, person, onChoose }) {
    return (<label className="row" style={{ gap: 6 }}>Whose work
      <select className="input sm" value={person} onChange={(e) => onChoose(e.target.value)}>
        <option value="">Everyone</option>
        {people.filter((p) => p.active || p.id === person).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
    </label>);
}

/** This month's share of posts with AI-made media, per brand (owner: none, or 5-10% at most). */
function AiLines({ ai }) {
    return Object.entries(ai).map(([b, line]) => (<span key={b} className="small">
      <b>{b === 'cpc' ? 'CPC' : 'Ridhi'}:</b> {aiLine(line)} {line.level ? <Pill tone={AI_TONE[line.level]}>{line.level === 'red' ? 'Above 10%' : 'Above 5%'}</Pill> : null}
    </span>));
}

/** Gift-round reminders and re-checks (part 2), each opening its round or creator. */
function CreatorReminders({ groups }) {
    const [, setSp] = useSearchParams();
    const items = GROUPS.flatMap(([k, label, tone]) => groups[k].map((it) => ({ ...it, group: label, tone })));
    const open = (it) => {
        const next = new URLSearchParams(window.location.search);
        next.set('tab', it.collab_id ? 'collabs' : 'creators');
        next.set(it.collab_id ? 'collab' : 'creator', it.collab_id ?? it.creator_id);
        setSp(next);
    };
    return (<Card className="span-12" title={<>Creators <Pill>{items.length}</Pill></>} sub="Follow-ups, gift checks, content reminders and re-checks.">
      {items.length ? (<Paged rows={items} size={IG_ROWS}>{(rows) => (<ul className="col" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 0 }}>{rows.map((it) => (
        <li key={`${it.collab_id ?? it.creator_id}:${it.kind}`} className="row-wrap" style={{ gap: 8, padding: '8px 0', borderTop: '1px solid var(--line-2)' }}>
          <Pill tone={it.tone}>{it.group}</Pill>
          {it.brand === 'both' ? <Pill>Both</Pill> : <BrandTag id={it.brand}/>}
          <span>{it.label} <button type="button" className="link-btn" onClick={() => open(it)}>{handleText(it.handle)}</button></span>
          <span className="muted small">{fmtDay(it.due_on)}</span>
        </li>))}</ul>)}</Paged>)
        : <span className="muted small">Nothing about creators is late or due in the next 7 days.</span>}
    </Card>);
}
