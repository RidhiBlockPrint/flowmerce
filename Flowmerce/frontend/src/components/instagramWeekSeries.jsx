'use client';
/*
 * Instagram: each brand's weekly series (owner, 18 Dec 2026: "Build both"; docs/plans/instagram-calendar.md, section
 * 9.3 item 1). CPC's sheets plan a fixed week (Monday The Cotton Edit, Friday The Friday Deal Drop, weekend Stories).
 *
 *   WeekSeries      on Lists: the top bar's brand's week (both brands on All), one row per series: day, name, format,
 *                   purpose, pillar and time on the store's clock. Saved with the lists (Save lists), so it carries the
 *                   lists' version like every Lists save. A brand without a week may start from a suggested one while the
 *                   content engine is on (owner, 22 Dec 2026); it is stored only by Save lists.
 *   FillMonthButton on the calendar, for one brand with a week: asks the server how many posts the month would get
 *                   (POST /api/instagram/calendar/fill, write false), shows that count, and adds them only on the
 *                   team's yes (write true). One Idea-stage post per series on each matching day after today; a day
 *                   that already has the series keeps its post, so pressing it twice adds nothing twice.
 * Saves and the fill fail loudly (toast); nothing is retried on its own.
 */
import { useState } from 'react';
import { api } from '../lib/api';
import { BRAND_NAME } from '../lib/instagramCreators';
import { WEEKDAY_NAMES, fillQuestion, monthName, newSeries, seriesBrands } from '../lib/instagram';
import { Dialog, useToast } from './overlays';
import { Button, Card } from './ui';

export function WeekSeries({ brand, week, suggested, lists, readOnly, onChange }) {
    return (<Card className="span-12" title="Weekly series" sub="Each brand's fixed week. Fill month on the calendar puts one post per series on each matching day.">
      <div className="col" style={{ gap: 16 }}>
        {seriesBrands(brand).map((b) => (<section key={b} aria-label={`${BRAND_NAME[b]} weekly series`}>
          {brand === 'all' ? <h3 className="card-title" style={{ marginBottom: 8 }}>{BRAND_NAME[b]}</h3> : null}
          <SeriesRows rows={week[b] ?? []} suggested={suggested ?? []} lists={lists} readOnly={readOnly} onChange={(rows) => onChange({ ...week, [b]: rows })}/>
        </section>))}
      </div>
    </Card>);
}

function SeriesRows({ rows, suggested, lists, readOnly, onChange }) {
    const edit = (i, patch) => onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
    return (<div className="col" style={{ gap: 6 }}>
      {rows.length ? (<div className="table-wrap"><table className="t compact">
        <thead><tr><th>Day</th><th>Series</th><th>Format</th><th>Purpose</th><th>Pillar</th><th>Time (store)</th>{readOnly ? null : <th/>}</tr></thead>
        <tbody>{rows.map((r, i) => (<tr key={i}>
          <td><select className="input sm" style={{ minWidth: 120 }} aria-label={`Day of series ${i + 1}`} value={r.weekday} disabled={readOnly} onChange={(e) => edit(i, { weekday: Number(e.target.value) })}>
            {WEEKDAY_NAMES.map(([n, label]) => <option key={n} value={n}>{label}</option>)}</select></td>
          <td><input className="input sm" maxLength={120} placeholder="The Cotton Edit" aria-label={`Name of series ${i + 1}`} value={r.name} readOnly={readOnly} onChange={(e) => edit(i, { name: e.target.value })}/></td>
          <td><KindSelect kind="format" lists={lists} value={r.format} index={i} readOnly={readOnly} onChange={(v) => edit(i, { format: v })}/></td>
          <td><KindSelect kind="purpose" lists={lists} value={r.purpose} index={i} readOnly={readOnly} onChange={(v) => edit(i, { purpose: v })}/></td>
          <td><KindSelect kind="pillar" lists={lists} value={r.pillar ?? ''} index={i} readOnly={readOnly} optional onChange={(v) => edit(i, { pillar: v || null })}/></td>
          <td><input className="input sm" type="time" aria-label={`Time of series ${i + 1}`} value={r.time} readOnly={readOnly} onChange={(e) => edit(i, { time: e.target.value })}/></td>
          {readOnly ? null : <td><Button size="sm" variant="ghost" iconOnly icon="close" aria-label={`Take out series ${r.name || i + 1}`} onClick={() => onChange(rows.filter((_, j) => j !== i))}/></td>}
        </tr>))}</tbody>
      </table></div>) : <span className="muted small">No weekly series yet.</span>}
      {readOnly || rows.length >= 21 ? null : (<div className="row-wrap" style={{ gap: 6 }}>
        {rows.length || !suggested.length ? null : <Button size="sm" icon="calendar" onClick={() => onChange(suggested.map((r) => ({ ...r })))}>Start with a suggested week</Button>}
        <Button size="sm" icon="plus" onClick={() => onChange([...rows, newSeries(lists)])}>Add a series</Button>
      </div>)}
    </div>);
}

function KindSelect({ kind, lists, value, index, readOnly, optional, onChange }) {
    return (<select className="input sm" style={{ minWidth: 130 }} aria-label={`${kind[0].toUpperCase()}${kind.slice(1)} of series ${index + 1}`} value={value} disabled={readOnly} onChange={(e) => onChange(e.target.value)}>
      {optional ? <option value="">None</option> : null}
      {(lists[kind] ?? []).map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
    </select>);
}

/** "Fill month": count first, add on yes. Shown only for one brand that has a weekly series. */
export function FillMonthButton({ brand, month, onFilled }) {
    const toast = useToast();
    const [asking, setAsking] = useState(null);
    const [busy, setBusy] = useState(false);
    const name = BRAND_NAME[brand];
    const run = async (write) => {
        setBusy(true);
        try {
            const out = await api.post('/instagram/calendar/fill', { brand, month, write });
            if (!write) { setAsking(out); return; }
            setAsking(null);
            toast.ok(`${out.added} ${out.added === 1 ? 'post' : 'posts'} added to ${monthName(month)} from the weekly series.`);
            onFilled();
        } catch (e) {
            toast.error(new Error(`Fill month (${name}, ${monthName(month)}): ${e.message}`));
        }
        finally { setBusy(false); }
    };
    return (<>
      <Button icon="calendar" loading={busy && !asking} disabled={busy} onClick={() => run(false)}>Fill month</Button>
      {asking ? (<Dialog title={`Fill ${monthName(month)} from the weekly series`} onClose={() => setAsking(null)}
        footer={<><Button variant="ghost" onClick={() => setAsking(null)}>Cancel</Button>
          {asking.added ? <Button variant="primary" icon="plus" loading={busy} disabled={busy} onClick={() => run(true)}>Add {asking.added} {asking.added === 1 ? 'post' : 'posts'}</Button> : null}</>}>
        <p>{fillQuestion(asking, name, monthName(month))}</p>
      </Dialog>) : null}
    </>);
}
