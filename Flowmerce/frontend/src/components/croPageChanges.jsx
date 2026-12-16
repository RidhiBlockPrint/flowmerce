'use client';
/* CRO > Page clicks, phase 2: "Did the fix work?" (owner, 16 Dec 2026; docs/plans/cro-page-clicks.md).
 * - PageActions: under a weak page, "Week by week" (one request, only when opened) and "We changed this page" (saves one CRO
 *   change-log line that starts with the page, POST /api/cro/change-log with `page`; nothing is written to Shopify).
 * - ChangesMade: each page the team marked, before and after the change, against the whole shop's own change. It comes in
 *   the Page clicks answer (`changes`, modules/cro/page_changes.py), so the page still makes one request when it opens.
 * The words come from lib/cro.js (CHANGE_VERDICT, changeLine, changeMeaning, changeUnit); 15 px and larger. */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { CHANGE_VERDICT, changeLine, changeMeaning, changeUnit, storeTimezone, todayIn } from '../lib/cro';
import { fmtDate, fmtDay, fmtInt } from '../lib/format';
import { useToast } from './overlays';
import { Button, Card } from './ui';

const BIG = { h2: { fontSize: 21, fontWeight: 650, margin: 0 }, lead: { fontSize: 16, lineHeight: 1.5, margin: '6px 0 0', color: 'var(--ink-2)' },
    body: { fontSize: 15, lineHeight: 1.55 }, note: { fontSize: 15, lineHeight: 1.5, color: 'var(--muted)' } };
const BTN = { fontSize: 15, height: 38, padding: '0 14px' };
const LIST = { listStyle: 'none', margin: '14px 0 0', padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(max(min(100%, 300px), calc(50% - 5px)), 1fr))', gap: 10 };
const ITEM = { border: '1px solid var(--line)', borderRadius: 12, padding: '12px 14px' };
const TH = { fontSize: 15, textAlign: 'right', padding: '6px 8px', whiteSpace: 'nowrap', color: 'var(--ink-2)' };
const TD = { fontSize: 15, textAlign: 'right', padding: '6px 8px', whiteSpace: 'nowrap' };

/** "Week by week" and "We changed this page" under one page. */
export function PageActions({ brand, page, onSaved }) {
    const [open, setOpen] = useState(null);   // 'weeks' | 'changed' | null
    const canChange = useChangeable('cro');
    const toggle = (what) => setOpen((o) => (o === what ? null : what));
    return (<div style={{ marginTop: 10 }}>
      <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
        <Button onClick={() => toggle('weeks')} style={BTN}>{open === 'weeks' ? 'Hide weeks' : 'Week by week'}</Button>
        {canChange ? <Button onClick={() => toggle('changed')} style={BTN}>We changed this page</Button> : null}
      </div>
      {open === 'weeks' ? <WeekByWeek brand={brand} page={page}/> : null}
      {open === 'changed' ? <WeChanged brand={brand} page={page} onSaved={() => { setOpen(null); onSaved(); }} onCancel={() => setOpen(null)}/> : null}
    </div>);
}

/** The day the change went live (the store's own day) and what was changed; one change-log line. */
function WeChanged({ brand, page, onSaved, onCancel }) {
    const toast = useToast();
    const today = todayIn(storeTimezone(brand));
    const [day, setDay] = useState(today);
    const [note, setNote] = useState('');
    const [saving, setSaving] = useState(false);
    const save = async () => {
        setSaving(true);
        try {
            await api.post(`/cro/change-log${qs({ brand })}`, { page, change: note.trim(), entry_date: day, area: 'theme' });
            toast.ok('Saved. "Did our changes work?" follows this page from now on.');
            onSaved();
        } catch (e) {
            toast.error(e);
            setSaving(false);
        }
    };
    const field = { ...BIG.body, display: 'flex', flexDirection: 'column', gap: 6 };
    return (<div style={{ marginTop: 10, padding: '14px 16px', background: 'var(--surface-3)', borderRadius: 10, display: 'flex', flexDirection: 'column', gap: 12 }}>
      <label style={field}><b>When did it go live on the store?</b>
        <input className="input" type="date" value={day} max={today} onChange={(e) => setDay(e.target.value)} style={{ fontSize: 15, maxWidth: 220 }}/>
      </label>
      <label style={field}><b>What did we change?</b>
        <input className="input" value={note} maxLength={300} placeholder="For example: sorted by best selling, new first photo" onChange={(e) => setNote(e.target.value)} style={{ fontSize: 15 }}/>
      </label>
      <p style={{ ...BIG.note, margin: 0 }}>Saving adds a line to the CRO change log. Nothing changes on the store.</p>
      <div className="row" style={{ gap: 10, flexWrap: 'wrap' }}>
        <Button variant="primary" loading={saving} disabled={!day || !note.trim()} onClick={save} style={BTN}>Save</Button>
        <Button onClick={onCancel} disabled={saving} style={BTN}>Cancel</Button>
      </div>
    </div>);
}

/** One page's last 13 weeks against the whole shop: one request, made when opened. */
export function WeekByWeek({ brand, page }) {
    const q = useApi(`/cro/page-clicks/weeks${qs({ brand, page })}`);
    if (q.error) return <p style={{ ...BIG.body, margin: '10px 0 0', color: 'var(--bad, #b42318)' }}>{q.error.message}</p>;
    if (!q.data) return <p style={{ ...BIG.note, margin: '10px 0 0' }}>Reading GA4…</p>;
    const d = q.data;
    if (d.note) return <p style={{ ...BIG.note, margin: '10px 0 0' }}>{d.note}</p>;
    const r = (x) => (x === null || x === undefined ? '—' : x.toFixed(1));
    return (<div style={{ overflowX: 'auto', marginTop: 10 }}>
      <table style={{ borderCollapse: 'collapse', width: '100%' }}>
        <thead><tr style={{ borderBottom: '1px solid var(--line)' }}>
          <th style={{ ...TH, textAlign: 'left' }}>Week of</th><th style={TH}>Views</th><th style={TH}>Page</th><th style={TH}>Shop</th>
        </tr></thead>
        <tbody>{[...d.weeks].reverse().map((w) => (<tr key={w.from} style={{ borderBottom: '1px solid var(--line)' }}>
          <td style={{ ...TD, textAlign: 'left' }}>{fmtDay(w.from)}</td>
          <td style={TD}>{fmtInt(w.views)}</td>
          <td style={{ ...TD, fontWeight: 650 }}>{r(w.rate)}</td>
          <td style={TD}>{r(w.shop_rate)}</td>
        </tr>))}</tbody>
      </table>
      <p style={{ ...BIG.note, margin: '8px 0 0' }}>{d.kind === 'product' ? 'Add to cart clicks per 100 views' : 'Product pages opened per 100 views'}, weeks from Monday to Sunday, newest first; &ldquo;Shop&rdquo; is the same for the whole shop. US visitors, GA4.</p>
    </div>);
}

/** "Did our changes work?": each page marked as changed, before and after. */
export function ChangesMade({ changes, brand, minViews }) {
    if (!changes?.length) return null;
    return (<Card>
      <h2 style={BIG.h2}>Did our changes work?</h2>
      <p style={BIG.lead}>Each page we changed: the 28 days before the change against the days since, allowing for how the whole shop moved in the same days.</p>
      <ul style={LIST}>{changes.map((c) => {
        const v = CHANGE_VERDICT[c.figures?.verdict] ?? CHANGE_VERDICT.not_sure;
        return (<li key={c.id} style={ITEM}>
          <div style={{ fontSize: 15, fontWeight: 650, color: v.color }}>{c.figures ? v.label : 'Not read'}</div>
          <b style={{ fontSize: 17, overflowWrap: 'anywhere' }}>{c.title || c.page}</b>
          <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>Changed {fmtDate(c.date)}: {c.change}</p>
          {changeLine(c) ? <p style={{ ...BIG.body, margin: '6px 0 0' }}>{changeLine(c)}</p> : null}
          <p style={{ ...BIG.body, margin: '4px 0 0' }}>{changeMeaning(c, minViews)}</p>
          <ChangeWeeks brand={brand} page={c.page}/>
        </li>);
      })}</ul>
      <p style={{ ...BIG.note, margin: '12px 0 0' }}>A before and after is not a fair test: an ad, a sale or a new product in the same days also moves a page. &ldquo;Better&rdquo; and &ldquo;Worse&rdquo; need the two 95% ranges not to touch. Rates: {changeUnit('product')} on product pages, {changeUnit('collection')} on the others.</p>
    </Card>);
}

/** "Week by week" under a change. */
function ChangeWeeks({ brand, page }) {
    const [open, setOpen] = useState(false);
    return (<div style={{ marginTop: 10 }}>
      <Button onClick={() => setOpen((o) => !o)} style={BTN}>{open ? 'Hide weeks' : 'Week by week'}</Button>
      {open ? <WeekByWeek brand={brand} page={page}/> : null}
    </div>);
}
