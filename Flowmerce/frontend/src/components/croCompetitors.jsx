'use client';
/*
 * CRO > Competitors (owner, 10 Dec 2026; docs/plans/competitors.md), shown while CRO_COMPETITORS is on:
 *
 *   CompetitorsPage   one request on open (GET /api/cro/competitors): our store(s) and the competitors ticked "compare
 *                     speed", each with Google's Chrome UX Report figures (75th percentile LCP, INP, CLS) on phone and
 *                     desktop, and the phone loading time by week. The answer comes first. The top bar's brand decides
 *                     the rows: Ridhi or CPC shows that store and its competitors; All shows both stores and every one.
 *   CompetitorList    the Edit list drawer (GET /api/cro/competitors/list, loaded when opened): the 90 playbook brands
 *                     and any the team adds; website, group, direct or inspiration, which brand it competes with,
 *                     compare speed, stop tracking.
 * Honest limits are said on the page: CrUX counts Chrome visits only, small sites often have no figures, and nobody can
 * see a competitor's own visitor heatmaps. Saves fail loudly with the brand's name (toast); a missing table or key is a
 * notice under Updates.
 */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { VITALS, RATING, fmtVital } from '../lib/cro';
import { COMPETES, DEVICES, KINDS, adLibraryLink, comparedFor, filterList, missingText, speedAnswer } from '../lib/competitors';
import { useChangeable } from '../lib/app';
import { fmtDateTime } from '../lib/format';
import { LineChart } from './charts';
import { ExplainedError } from './cro';
import { Icon } from './Icon';
import { InfoMark } from './croOverview';
import { Notice } from './notices';
import { Dialog, Drawer, useToast } from './overlays';
import { Button, Card, Field, LoadingBlock, Pill } from './ui';

const COLORS = ['var(--series-ridhi)', 'var(--series-cpc)', 'var(--info)', 'var(--saffron)', 'var(--ok)', 'var(--warn)', 'var(--accent)', 'var(--muted)'];

export function CompetitorsPage({ brand }) {
    const q = useApi(`/cro/competitors${qs({ brand })}`);
    const [editing, setEditing] = useState(false);
    const canChange = useChangeable('cro');
    if (q.error) return <ExplainedError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={5}/>;
    const d = q.data;
    const answer = speedAnswer(d.sites);
    const competitors = d.sites.filter((s) => !s.ours);
    return (<div className="layout-grid">
      {!d.key_set ? <Notice tone="warn" title="Speed figures are not being read:">GOOGLE_SPEED_API_KEY is not set, so Google is not asked <InfoMark text="The owner creates a free Google Cloud key for PageSpeed Insights and the Chrome UX Report (the same key Site health uses)."/></Notice> : null}
      <Card className="span-12" title={<>{answer ?? 'No speed figures yet'} <InfoMark text={`Google's Chrome UX Report: what 3 in 4 real Chrome page loads experienced over 28 days, read once a week.${d.last_checked ? ` Last asked ${fmtDateTime(d.last_checked)}.` : ''}`}/></>}
        sub="3 in 4 Chrome page loads, last 28 days"
        actions={canChange ? <Button size="sm" icon="edit" onClick={() => setEditing(true)}>Edit list</Button> : null}>
        {competitors.length ? <SpeedTable sites={d.sites}/>
            : <div className="muted small">No competitor ticked &ldquo;compare speed&rdquo; yet ({d.listed} on the list){canChange ? <>: press &ldquo;Edit list&rdquo; and tick 3-5</> : null}</div>}
        <p className="muted xs" style={{ margin: '10px 0 0' }}>Every brand, ours included, is measured the same way, so Site health (Shopify, every browser) can differ. A competitor&rsquo;s own visitor heatmaps cannot be seen by anyone outside that company.</p>
      </Card>
      <TrendCard sites={d.sites}/>
      {editing ? <CompetitorList onClose={() => setEditing(false)} onSaved={q.reload}/> : null}
    </div>);
}

function SpeedTable({ sites }) {
    const cell = (v, metric) => {
        const r = v?.rating;
        return <span className={`cro-vd ${r === 'good' ? 'up' : r === 'poor' ? 'down' : r ? 'cro-warn' : 'muted'}`} title={RATING[r]?.label}><i/>{fmtVital(metric, v?.p75)}</span>;
    };
    return (<div className="table-wrap"><table className="t compact">
      <thead><tr><th>Brand</th>{DEVICES.map((dv) => VITALS.map((m) => <th key={`${dv.key}-${m.key}`} className="r" title={m.help}>{dv.label} {m.key.toUpperCase()}</th>))}</tr></thead>
      <tbody>{sites.map((s) => (<tr key={s.key}>
        <td style={{ maxWidth: 240 }}>
          <div className="ellipsis strong" title={s.website ?? s.name}>{s.name}{s.ours ? <> <Pill tone="info">Ours</Pill></> : null}</div>
          {s.status !== 'ok' ? <div className="muted xs">{missingText(s)}</div> : <div className="muted xs ellipsis">{s.website?.replace('https://', '')}</div>}
        </td>
        {DEVICES.map((dv) => VITALS.map((m) => <td key={`${dv.key}-${m.key}`} className="r">{cell(s.devices[dv.key][m.key], m.key)}</td>))}
      </tr>))}</tbody>
    </table></div>);
}

function TrendCard({ sites }) {
    const shown = sites.filter((s) => s.trend.length > 1);
    if (!shown.length) return null;
    const series = shown.map((s, i) => ({
        key: s.key, label: s.name, color: COLORS[i % COLORS.length],
        points: s.trend.map((t) => ({ x: t.period_end, y: t.lcp_ms === null ? null : t.lcp_ms / 1000 })),
    }));
    return (<Card className="span-12" title={<>Phone loading time by week (LCP) <InfoMark text="Each point is Google's 28-day window ending that day. Dashed line: Google's 2.5 s limit for good."/></>}>
      <LineChart ariaLabel="Phone loading time by week" height={220} yFormat={(v) => `${v.toFixed(1)} s`} extremes="low" refLine={{ y: 2.5, label: 'Good: 2.5 s' }} series={series}/>
    </Card>);
}

/* ------------------------------------------------------------------ the Edit list drawer */
export function CompetitorList({ onClose, onSaved }) {
    const q = useApi('/cro/competitors/list');
    const [text, setText] = useState('');
    const [group, setGroup] = useState('');
    const [open, setOpen] = useState(null);   // the brand being edited, or {} for a new one
    const changed = () => { q.reload(); onSaved(); };
    return (<Drawer title="Competitor list" onClose={onClose}>
      {q.error ? <ExplainedError error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={6}/> : (<div className="col" style={{ gap: 12 }}>
        <p className="muted small" style={{ margin: 0 }}>One list for CRO and Creative. Tick &ldquo;compare speed&rdquo; on 3-5 brands per store (now: Ridhi {comparedFor(q.data.competitors, 'ridhi')}, CPC {comparedFor(q.data.competitors, 'cpc')}); each needs its website.</p>
        <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <input className="input sm" style={{ flex: '1 1 160px' }} placeholder="Search brand or website" aria-label="Search the list" value={text} onChange={(e) => setText(e.target.value)}/>
          <select className="input sm" aria-label="Group" value={group} onChange={(e) => setGroup(e.target.value)}>
            <option value="">All groups</option>{Object.entries(q.data.groups).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <Button size="sm" icon="plus" onClick={() => setOpen({})}>Add brand</Button>
        </div>
        <ul className="col" style={{ gap: 6, listStyle: 'none', margin: 0, padding: 0 }}>
          {filterList(q.data.competitors, { text, group }).map((c) => (<li key={c.id} className="row" style={{ gap: 8, justifyContent: 'space-between', borderBottom: '1px solid var(--line)', paddingBottom: 6, opacity: c.active ? 1 : 0.6 }}>
            <span style={{ minWidth: 0 }}>
              <span className="strong">{c.name}</span>{c.kind === 'direct' ? <> <Pill tone="warn">Direct</Pill></> : null}{c.compare_speed ? <> <Pill tone="ok">Speed</Pill></> : null}{c.active ? null : <> <Pill>Not tracked</Pill></>}
              <span className="muted xs" style={{ display: 'block' }}>{q.data.groups[c.playbook_group]} · {COMPETES.find((x) => x.key === c.competes_with)?.label} · {c.website ? c.website.replace('https://', '') : 'no website'}</span>
            </span>
            <span className="row" style={{ gap: 4, flex: 'none' }}>
              <a className="btn ghost sm" href={adLibraryLink(c.name)} target="_blank" rel="noopener noreferrer" title="Meta Ad Library, US ads">Ads <Icon name="external" size="sm"/></a>
              <Button size="sm" variant="ghost" icon="edit" onClick={() => setOpen(c)} aria-label={`Edit ${c.name}`}>Edit</Button>
            </span>
          </li>))}
        </ul>
      </div>)}
      {open ? <CompetitorDialog row={open} groups={q.data?.groups ?? {}} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); changed(); }}/> : null}
    </Drawer>);
}

function CompetitorDialog({ row, groups, onClose, onSaved }) {
    const toast = useToast();
    const isNew = !row.id;
    const [f, setF] = useState({
        name: row.name ?? '', playbook_group: row.playbook_group ?? 'block_print', kind: row.kind ?? 'direct', competes_with: row.competes_with ?? 'both',
        website: row.website ?? '', specialty: row.specialty ?? '', compare_speed: row.compare_speed ?? false, active: row.active ?? true,
    });
    const [saving, setSaving] = useState(false);
    const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
    const save = async () => {
        setSaving(true);
        try {
            const res = isNew ? await api.post('/cro/competitors', f) : await api.patch(`/cro/competitors/${row.id}`, f);
            toast.ok(`${res.name} saved.`);
            onSaved();
        } catch (e) { toast.error(e); setSaving(false); }
    };
    return (<Dialog title={isNew ? 'Add a brand' : `Edit ${row.name}`} onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={saving} disabled={saving || !f.name.trim()} onClick={save}>Save</Button></>}>
      <div className="col" style={{ gap: 12 }}>
        <Field label="Brand name"><input className="input" value={f.name} maxLength={100} onChange={set('name')} data-autofocus/></Field>
        <Field label="Website" hint="Just the address, e.g. www.example.com. Needed to compare speed."><input className="input" value={f.website} maxLength={200} onChange={set('website')} placeholder="www.example.com"/></Field>
        <Field label="Group"><select className="input" value={f.playbook_group} onChange={set('playbook_group')}>{Object.entries(groups).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label="Kind"><select className="input" value={f.kind} onChange={set('kind')}>{KINDS.map((k) => <option key={k.key} value={k.key}>{k.label}</option>)}</select></Field>
        <Field label="Competes with"><select className="input" value={f.competes_with} onChange={set('competes_with')}>{COMPETES.map((k) => <option key={k.key} value={k.key}>{k.label}</option>)}</select></Field>
        <Field label="What to learn from it" counter={{ n: f.specialty.length, max: 200 }}><input className="input" value={f.specialty} maxLength={200} onChange={set('specialty')}/></Field>
        <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={f.compare_speed} onChange={set('compare_speed')}/>Compare its speed on CRO &gt; Competitors</label>
        <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={f.active} onChange={set('active')}/>Keep tracking (untick to stop; logged ads keep its name)</label>
      </div>
    </Dialog>);
}
