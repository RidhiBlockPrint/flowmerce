'use client';
/*
 * Instagram > Lists (Advanced; owner, 17 Dec 2026; docs/plans/instagram-calendar.md): the team's own purposes,
 * pillars and formats, the lead times per format (days before the post each step is due) and the days off. Shared by
 * both brands; anyone with Full access to Instagram may change them (owner's decisions 5 and 6). One request on open
 * (GET /api/instagram/lists), one save (PUT) carrying the lists' version it was read at: a save from an older copy is
 * refused (it would archive an item someone added meanwhile) and the page reads the lists again. A list item taken
 * out is archived, so posts that use it keep their name.
 * New lead times change the dates of new posts and of open steps when their post next moves; nothing is re-dated now.
 * The weekly series (instagramWeekSeries.jsx; owner, 18 Dec 2026) are saved with the lists, sent only when changed, so a
 * Lists save works before their SQL file is run. So is who usually does each step (instagramPeople.jsx; owner,
 * 22 Dec 2026).
 * `more` is what follows on the page: the creators' lists while INSTAGRAM_CREATOR_WORK is on (instagramCreatorLists.jsx)
 * and the Tracked links while INSTAGRAM_SALES is on; given as a function, it receives the page's answer.
 */
import { useState } from 'react';
import { api, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { STAGE_ORDER, STEP_LABEL, keyFrom, seriesBrands } from '../lib/instagram';
import { StepPeople } from './instagramPeople';
import { WeekSeries } from './instagramWeekSeries';
import { IgError } from './instagramWork';
import { useToast } from './overlays';
import { Button, Card, LoadingBlock } from './ui';

// Filming places come with the lists only while INSTAGRAM_CONTENT_ENGINE is on (owner, 22 Dec 2026).
const KINDS = [['purpose', 'Purposes'], ['pillar', 'Pillars'], ['format', 'Formats'], ['place', 'Filming places']];
const WORK_STEPS = ['idea', 'script', 'shoot', 'editing', 'verification'];
const WEEK = [[1, 'Mon'], [2, 'Tue'], [3, 'Wed'], [4, 'Thu'], [5, 'Fri'], [6, 'Sat'], [7, 'Sun']];

export function ListsPage({ brand = 'all', more = null }) {
    const q = useApi('/instagram/lists');
    if (q.error) return <IgError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    return <ListsForm key={q.data.lists_version} brand={brand} page={q.data} onSaved={(d) => q.setData(d)} onReload={q.reload} more={more}/>;
}

function ListsForm({ brand, page, onSaved, onReload, more }) {
    const toast = useToast();
    const canChange = useChangeable('instagram');
    const [lists, setLists] = useState(page.lists);
    const [lead, setLead] = useState(page.lead_times);
    const [off, setOff] = useState(page.days_off);
    const [week, setWeek] = useState(page.week_series);
    const [who, setWho] = useState(page.step_people);
    const [saving, setSaving] = useState(false);
    const whoChanged = seriesBrands('all').some((b) => STAGE_ORDER.some((s) => who[b][s] !== page.step_people[b][s]));
    const weekChanged = JSON.stringify(week) !== JSON.stringify(page.week_series);
    const changed = weekChanged || whoChanged || JSON.stringify([lists, lead, off]) !== JSON.stringify([page.lists, page.lead_times, page.days_off]);
    const save = async () => {
        setSaving(true);
        try {
            const formats = new Set(lists.format.map((f) => f.key));
            const leadTimes = Object.fromEntries(Object.entries(lead).filter(([f]) => formats.has(f)));
            const body = { ...lists, lead_times: leadTimes, days_off: off, lists_version: page.lists_version };
            onSaved(await api.put('/instagram/lists', { ...body, ...(weekChanged ? { week_series: week } : {}), ...(whoChanged ? { step_people: who } : {}) }));
            toast.ok('Lists saved. New posts use them; open steps get new dates when their post moves.');
        } catch (e) {
            toast.error(new Error(`Instagram lists: ${e.message}`));
            if (e.status === 409) onReload();
        }
        finally { setSaving(false); }
    };
    const setItems = (kind, items) => setLists((l) => ({ ...l, [kind]: items }));
    const addFormat = (key) => setLead((l) => (l[key] ? l : { ...l, [key]: { ...l.reel } }));
    return (<div className="layout-grid">
      <Card className="span-12" title="Lists" sub="Shared by both brands. An item taken out is archived: posts that use it keep its name.">
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 16 }}>
          {KINDS.filter(([kind]) => lists[kind]).map(([kind, title]) => (<section key={kind} aria-label={title}>
            <h3 className="card-title" style={{ marginBottom: 8 }}>{title}</h3>
            <ItemList items={lists[kind]} readOnly={!canChange} onChange={(items) => { setItems(kind, items); if (kind === 'format') items.forEach((i) => addFormat(i.key)); }}/>
          </section>))}
        </div>
      </Card>
      <Card className="span-12" title="Lead times" sub="Days before the post date each step is due. The Post step is always on the post date.">
        <div className="table-wrap"><table className="t compact">
          <thead><tr><th>Format</th>{WORK_STEPS.map((s) => <th key={s}>{STEP_LABEL[s]}</th>)}</tr></thead>
          <tbody>{lists.format.map((f) => (<tr key={f.key}><td>{f.label}</td>{WORK_STEPS.map((s) => (<td key={s}>
            <input className="input sm" type="number" min={0} max={90} style={{ width: 64 }} aria-label={`${f.label} ${STEP_LABEL[s]} days before`}
              readOnly={!canChange} value={lead[f.key]?.[s] ?? lead.reel[s]}
              onChange={(e) => setLead((l) => ({ ...l, [f.key]: { ...(l[f.key] ?? l.reel), [s]: Math.max(0, Math.min(90, Number(e.target.value) || 0)) } }))}/>
          </td>))}</tr>))}</tbody>
        </table></div>
      </Card>
      <Card className="span-12" title="Days off" sub="A step due on a day off moves to the working day before. The post date never moves.">
        <div className="row-wrap" style={{ gap: 12 }}>{WEEK.map(([n, label]) => (<label key={n} className="row" style={{ gap: 6 }}>
          <input type="checkbox" checked={off.includes(n)} disabled={!canChange || (!off.includes(n) && off.length >= 6)}
            onChange={(e) => setOff((o) => (e.target.checked ? [...o, n].sort() : o.filter((x) => x !== n)))}/>{label}
        </label>))}</div>
      </Card>
      <WeekSeries brand={brand} week={week} suggested={page.suggested_week} lists={lists} readOnly={!canChange} onChange={setWeek}/>
      <StepPeople brand={brand} chosen={who} saved={page.step_people} people={page.people} readOnly={!canChange} onChange={setWho}/>
      {canChange ? (<div className="span-12 row" style={{ gap: 8 }}>
        <Button variant="primary" icon="check" loading={saving} disabled={saving || !changed} onClick={save}>Save lists</Button>
        {changed ? <span className="muted small">Not saved yet.</span> : null}
      </div>) : null}
      {typeof more === 'function' ? more(page) : more}
    </div>);
}

/** One list: rename, recolour, move up, take out, add. A new item's key is made from its name once. */
export function ItemList({ items, readOnly, onChange }) {
    const [name, setName] = useState('');
    const edit = (i, patch) => onChange(items.map((x, j) => (j === i ? { ...x, ...patch } : x)));
    const up = (i) => { const next = [...items]; [next[i - 1], next[i]] = [next[i], next[i - 1]]; onChange(next); };
    const key = keyFrom(name);
    const add = () => { onChange([...items, { key, label: name.trim(), colour: '#6b6b6b' }]); setName(''); };
    return (<div className="col" style={{ gap: 6 }}>
      {items.map((x, i) => (<div key={x.key} className="row" style={{ gap: 6 }}>
        <input type="color" aria-label={`Colour of ${x.label}`} value={x.colour ?? '#6b6b6b'} disabled={readOnly} onChange={(e) => edit(i, { colour: e.target.value })} style={{ width: 30, height: 30, padding: 0, border: 0 }}/>
        <input className="input sm" maxLength={60} aria-label={`Name of ${x.label}`} value={x.label} readOnly={readOnly} onChange={(e) => edit(i, { label: e.target.value })} style={{ flex: 1 }}/>
        {readOnly ? null : <>
          <Button size="sm" variant="ghost" iconOnly icon="arrowUp" aria-label={`Move ${x.label} up`} disabled={i === 0} onClick={() => up(i)}/>
          <Button size="sm" variant="ghost" iconOnly icon="close" aria-label={`Take out ${x.label}`} disabled={items.length === 1} onClick={() => onChange(items.filter((_, j) => j !== i))}/>
        </>}
      </div>))}
      {readOnly ? null : (<div className="row" style={{ gap: 6 }}>
        <input className="input sm" maxLength={60} placeholder="Add an item" aria-label="New item name" value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 1 }}/>
        <Button size="sm" icon="plus" disabled={!key || items.some((x) => x.key === key)} onClick={add}>Add</Button>
      </div>)}
    </div>);
}
