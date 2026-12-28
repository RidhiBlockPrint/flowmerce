'use client';
/* Shipping building blocks, made from Flowmerce's own components. The server decides every category and number; this
   file only shows them, and shows "unavailable" (never zero) when the server says the data is not there. */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useApp, useChangeable } from '../lib/app';
import { fmtDate, fmtDateTime, fmtInt, timeAgo } from '../lib/format';
import { CAT, OUTCOME, SOURCE_TITLE, TEAM_LABEL, amazonStockText, carrierWord, criticalReasons, dayText, fmtMoney, giftWhere, indiaStockText, missingParts, OUTCOMES, OUTCOME_REF, PRODUCTION_ASK, PRODUCTION_OUTCOMES, parcelStatus, SCANS_SHOWN, newestFirst } from '../lib/shipping';
import { Button, Card, Empty, ErrorState, Kv, LoadingBlock, Pill } from './ui';
import { Drawer, useToast } from './overlays';
import { Icon } from './Icon';
import { Notice } from './notices';

export function CatPill({ cat, resolved }) {
    const c = CAT[cat] ?? { label: cat, tone: 'neutral' };
    // resolved by the order itself (its other parcels delivered it): shown as plain Delivered
    return <Pill tone={c.tone}>{resolved && resolved.by !== 'order' ? `Resolved: ${resolved.label}` : c.label}</Pill>;
}

function SetupNeeded({ source }) {
    return (<Empty icon="plug" title="Supabase not configured">
      Shipping reads Supabase, and no connection is set up, so no figures are shown. {source.reason} Set <span className="mono">SUPABASE_URL</span> and <span className="mono">SUPABASE_SERVICE_ROLE_KEY</span> in the <span className="mono">.env</span> file, then restart Flowmerce (see docs/operations/shipping-supabase-setup.md).
    </Empty>);
}

/** Banner for the freshness of the saved data: a failed or stale sync is said out loud, with its reason. */
export function FreshnessBanner({ freshness }) {
    if (!freshness || freshness.state === 'fresh')
        return null;
    const tone = freshness.state === 'failed' ? 'crit' : freshness.state === 'no_runs' ? 'info' : 'warn';
    const text = freshness.message || 'Freshness could not be confirmed.';
    return (<Notice tone={tone} title="Shipping data:">{text}{freshness.lastChecked ? <> Last shipment check: {fmtDateTime(freshness.lastChecked)}.</> : null}</Notice>);
}

/**
 * Wraps a Shipping API query. Renders the right message for every state of the source (not set up, brand not
 * configured, paused, unavailable, partial) and calls `children(data)` only when there is real data to show.
 */
export function SourceGate({ query, children }) {
    const { data, error, reload } = query;
    const { brandOf } = useApp();
    if (error)
        return <ErrorState error={error} onRetry={reload}/>;
    if (!data)
        return <LoadingBlock rows={6}/>;
    const s = data.source;
    if (s.state === 'not_configured')
        return <SetupNeeded source={s}/>;
    if (s.state === 'brand_not_configured' || s.state === 'paused')
        return <Empty icon="truck" title={s.state === 'paused' ? 'Shipping is paused' : 'Shipping is not set up for this brand'}>{s.reason}</Empty>;
    if (SOURCE_TITLE[s.state]) {
        return (<div className="callout crit" role="alert"><Icon name="alert"/>
        <div style={{ flex: 1 }}><b>{SOURCE_TITLE[s.state]}: Shipping data is unavailable.</b> {String(s.reason).replace(/[.s]+$/, "")}. No figures are shown instead of zeros. Test the connection under Settings &gt; Integrations.</div>
        <Button size="sm" icon="refresh" onClick={reload}>Retry</Button></div>);
    }
    const missing = missingParts(s);
    return (<div className="col" style={{ gap: 16 }}>
      {data.notConfigured?.length ? <Notice tone="info">Showing {brandOf(data.brand)?.short ?? data.brand} only. Shipping is not set up for {data.notConfigured.map((b) => brandOf(b)?.short ?? b).join(', ')}, so nothing is added together.</Notice> : null}
      {s.state === 'partial' ? (<Notice tone="warn" title="Some shipping details are unavailable:">{missing.map((m) => m.label).join(', ')}. Figures that depend on them are marked unavailable, not zero.
          <ul className="small" style={{ margin: '6px 0 0', paddingLeft: 18 }}>{missing.map((m) => <li key={m.key}>{m.label}: {m.reason || 'not readable'}</li>)}</ul></Notice>) : null}
      <FreshnessBanner freshness={s.freshness}/>
      {children(data)}
    </div>);
}

export function Tile({ label, value, tone, foot, onClick, na }) {
    const style = tone ? { color: `var(--${tone})` } : undefined;
    const props = onClick ? { role: 'button', tabIndex: 0, onClick, onKeyDown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick(); } }, style: { cursor: 'pointer' } } : {};
    return (<div className="kpi" {...props}>
      <div className="kpi-label">{label}</div>
      <div className={`kpi-value ${na ? 'na' : ''}`} style={style}>{na ? 'Unavailable' : typeof value === 'number' ? fmtInt(value) : value}</div>
      <div className="kpi-foot">{foot}</div>
    </div>);
}

export const TONE_VAR = { neutral: 'ink', good: 'ok', muted: 'muted', warn: 'warn', orange: 'warn', bad: 'crit', info: 'info' };

/** Opens the order's page in Shopify admin in a new tab. Shows nothing when the server has no Shopify link for it. */
export function ShopifyOrderLink({ url, label }) {
    if (!url)
        return null;
    return (<a className={`btn ghost xs${label ? '' : ' icon-only'}`} href={url} target="_blank" rel="noreferrer" title="Open this order in Shopify admin"
      aria-label={label ? undefined : 'Open this order in Shopify admin'}><Icon name="external" size="sm"/>{label ?? null}</a>);
}

export function ShipmentsTable({ rows, onOpen, empty, delivered = false }) {
    if (!rows.length)
        return <Empty icon="truck" title="No shipments match">{empty ?? 'Nothing matches these filters.'}</Empty>;
    // `ship-list`: on a phone each row is drawn as a card (globals.css); the cell order below is what places them.
    return (<div className="table-wrap">
      <table className="t compact ship-list">
        <thead><tr><th>Order</th><th>Status</th><th className="hide-sm">Carrier</th><th className="hide-sm">Tracking</th><th>{delivered ? 'Delivered' : 'Since update'}</th><th className="hide-md">Last scan</th><th className="hide-md">Dispatched</th></tr></thead>
        <tbody>
          {rows.map((r) => { const own = r.resolved ? { cat: r.cat, note: '' } : parcelStatus(r); return (<tr key={r.key}>
              <td className="nowrap"><Button size="xs" variant="ghost" onClick={() => onOpen(r.order, r.brand)} title="Open this order">{r.order}</Button><ShopifyOrderLink url={r.shopifyUrl}/>{r.packages > 1 ? <span className="faint xs"> · {r.packages} parcels</span> : null}</td>
              <td><div className="row-wrap" style={{ gap: 4 }}>
                  <CatPill cat={own.cat} resolved={r.resolved}/>
                  {criticalReasons(r).map((i) => <Pill key={i.type} tone="warn" title={i.detail}>{i.label}</Pill>)}
                  {r.exception ? <Pill tone="crit">{r.exception.replace(/_/g, ' ')}</Pill> : null}
                  {r.flagged ? <Pill tone="info">Flagged</Pill> : null}
                  {r.archived ? <Pill tone="neutral" title="Archived in Shopify: it is no longer in Shopify's open orders, so follow it here">Archived in Shopify</Pill> : null}
                  {r.waitingAmazon ? <Pill tone="info" title="Sent with Amazon shipping (AFTN number). No carrier page tracks it: the real tracking appears once Amazon's record for the order arrives (14 days at most, then it is a hand check)">Waiting for Amazon tracking</Pill> : null}
                  {r.partial ? <Pill tone="warn" title="Another parcel of this order was delivered; this one is still on its way, so the order is not counted as delivered yet">Partly delivered ({r.partial.delivered} of {r.partial.of} parcels)</Pill> : null}
                </div>{own.note ? <div className="faint xs">{own.note}</div> : null}</td>
              <td className="hide-sm small">{r.carrier || <span className="faint">Unknown</span>}</td>
              <td className="hide-sm small mono">{r.missingTracking ? <span className="faint">Missing</span> : r.trackUrl ? <a href={r.trackUrl} target="_blank" rel="noreferrer">{r.tracking}</a> : r.tracking}</td>
              {delivered ? <td className="small nowrap">{r.deliveredAt ? fmtDateTime(r.deliveredAt) : <span className="faint">Date not given</span>}</td>
                : <td className="small nowrap" title="Days since the last carrier scan (since dispatch while there is no scan yet)">{dayText(r.days)}</td>}
              <td className="hide-md small" title={r.lastScanAt ? fmtDateTime(r.lastScanAt) : ''}>{r.lastScanAt ? <>{timeAgo(r.lastScanAt)}<div className="faint xs ellipsis" style={{ maxWidth: 200 }}>{r.lastScan}</div></> : <span className="faint">No scan data</span>}</td>
              <td className="hide-md small nowrap">{r.dispatchedAt ? fmtDateTime(r.dispatchedAt) : <span className="faint">Not yet</span>}</td>
            </tr>); })}
        </tbody>
      </table>
    </div>);
}

/** The team's own marks on an order (checked, flagged for escalation) and notes. Saved in Flowmerce, recorded in the audit log. */
function OrderActions({ order, detail, setData, brand, onChanged }) {
    const a = detail.annotation;
    const unsent = Boolean(detail.journey?.stage || a?.production);   // not dispatched yet, or the team already said what happened
    const [text, setText] = useState('');
    const [busy, setBusy] = useState('');
    const [pending, setPending] = useState('');
    const [refFor, setRefFor] = useState('');      // Reshipped / Claim filed: waiting for its reference number
    const [ref, setRef] = useState('');
    const toast = useToast();
    const run = async (action, body = {}, ok) => {
        setBusy(action);
        try {
            setData(await api.post(`/shipping/shipments/${encodeURIComponent(order)}/note${brand ? `?brand=${brand}` : ''}`, { action, ...body }));
            if (action === 'note')
                setText('');
            if (['outcome', 'clear_outcome', 'production', 'clear_production'].includes(action))
                onChanged?.();   // the order moved between lists: the page behind the drawer shows it at once
            if (ok)
                toast.ok(ok);
            return true;
        }
        catch (e) {
            toast.error(e);
            return false;   // the caller keeps what was typed
        }
        finally {
            setBusy('');
        }
    };
    if (!a)
        return <div className="muted small">This order has no Shopify order, so no team action can be saved on it.</div>;
    return (<Card title="Team actions" sub="Saved in Flowmerce for the whole team. Nothing is sent to Shopify or the carrier.">
      <div className="row-wrap">
        {a.reviewedAt ? <Button size="sm" icon="checkCircle" loading={busy === 'uncheck'} onClick={() => run('uncheck')}>Checked {timeAgo(a.reviewedAt)} (undo)</Button>
            : <Button size="sm" icon="checkCircle" loading={busy === 'check'} onClick={() => run('check', {}, 'Marked as checked')}>Mark as checked</Button>}
        {a.flagged ? <Button size="sm" icon="alert" loading={busy === 'unflag'} onClick={() => run('unflag')}>Remove escalation flag</Button>
            : <Button size="sm" icon="alert" variant="primary" loading={busy === 'flag'} onClick={() => run('flag', {}, 'Flagged for escalation. It is now on the escalation list.')}>Flag for escalation</Button>}
      </div>
      {a.reviewedBy ? <div className="muted xs mt-8">Checked by {a.reviewedBy}.</div> : null}
      {unsent ? <ProductionOutcome a={a} busy={busy} run={run}/> : null}
      {detail.packages.length ? <div className="mt-12">
        {a.outcome ? (<OutcomeLine annotation={a}>
            <Button size="sm" loading={busy === 'clear_outcome'} onClick={() => run('clear_outcome', {}, 'Outcome removed. The order is back in the active figures.')}>Undo</Button>
          </OutcomeLine>) : (<>
            <div className="small">Outcome Shopify does not show (removes the order from Critical and the delay figures):</div>
            <div className="row-wrap mt-4">{OUTCOMES.map(([k, l]) => (<Button key={k} size="sm" variant={refFor === k ? 'primary' : undefined}
                loading={busy === 'outcome' && pending === k}
                onClick={() => { setPending(k); if (OUTCOME_REF[k]) { setRefFor(k); setRef(''); } else run('outcome', { text: k }, `Marked ${l.toLowerCase()}. It is now under Resolved.`); }}>{l}</Button>))}</div>
            {refFor ? (<div className="row mt-8">
                <input className="input sm" style={{ flex: 1 }} value={ref} onChange={(e) => setRef(e.target.value)} maxLength={60} autoFocus
                  placeholder={`${OUTCOME_REF[refFor]} (optional)`} aria-label={OUTCOME_REF[refFor]}/>
                <Button size="sm" variant="primary" loading={busy === 'outcome'}
                  onClick={() => run('outcome', { text: refFor, ref }, `Marked ${refFor === 'reshipped' ? 'reshipped' : 'claim filed'}. It is now under Resolved.`).then(() => setRefFor(''))}>Save</Button>
                <Button size="sm" variant="ghost" onClick={() => setRefFor('')}>Cancel</Button>
              </div>) : null}
          </>)}
      </div> : null}
      <div className="row mt-8"><input className="input sm" style={{ flex: 1 }} value={text} onChange={(e) => setText(e.target.value)} placeholder="Add a note" aria-label="Add a note" maxLength={500}
          onKeyDown={(e) => { if (e.key === 'Enter' && text.trim())
              run('note', { text }); }}/>
        <Button size="sm" loading={busy === 'note'} disabled={!text.trim()} onClick={() => run('note', { text })}>Add note</Button></div>
      <TeamNotes notes={a.notes}/>
    </Card>);
}

/** What the team recorded on the order, for a person with Shipping at "view": the same facts, no buttons (owner,
 *  11 Dec 2026). The server refuses their changes anyway (backend seo/section_access.py). */
function TeamRecord({ annotation: a }) {
    if (!a)
        return null;
    return (<Card title="Team actions" sub="What the team recorded. You can look at Shipping but not change it.">
      <div className="row-wrap">
        <Pill tone={a.reviewedAt ? 'ok' : 'neutral'}>{a.reviewedAt ? `Checked ${timeAgo(a.reviewedAt)}` : 'Not checked yet'}</Pill>
        {a.flagged ? <Pill tone="warn">Flagged for escalation</Pill> : null}
      </div>
      {a.reviewedBy ? <div className="muted xs mt-8">Checked by {a.reviewedBy}.</div> : null}
      {a.production ? <div className="row-wrap mt-12"><Pill tone={a.production.closes ? 'neutral' : 'warn'}>{a.production.label}{a.production.ref ? ` · ${a.production.ref}` : ''}</Pill>
          <span className="muted xs">by {a.production.by || 'the team'} · {timeAgo(a.production.at)}.</span></div> : null}
      {a.outcome ? <div className="mt-12"><OutcomeLine annotation={a}/></div> : null}
      <TeamNotes notes={a.notes}/>
    </Card>);
}

function OutcomeLine({ annotation: a, children }) {
    return (<div className="row-wrap">
      <Pill tone="neutral">Resolved: {a.outcomeLabel}{a.outcomeRef ? ` · ${OUTCOME_REF[a.outcome] ?? 'Ref'} ${a.outcomeRef}` : ''}</Pill>
      <span className="muted xs">by {a.outcomeBy || 'the team'} · {timeAgo(a.outcomeAt)}. Out of Critical and the delay figures.</span>
      {children}
    </div>);
}

function TeamNotes({ notes }) {
    return notes.length ? (<div className="alert-list mt-8">{notes.map((n) => (<div key={n.at + n.text} className="alert-item"><span className="sev info"/><span className="small">{n.text}<span className="muted xs" style={{ display: 'block' }}>{n.by} · {timeAgo(n.at)}</span></span></div>))}</div>) : <div className="muted xs mt-8">No notes yet.</div>;
}

const TEAM_MARKS = [['', 'Not checked'], ['checked', 'Checked – number is correct'], ['in_transit', 'Still in transit'], ['delivered', 'Delivered'], ['lost', 'Lost'], ['failed', "Couldn't deliver"]];

/** A person checks the parcel on the carrier page and records what they found. Delivered, Lost and Couldn't deliver
 *  move the parcel to Resolved at once (owner, 2 Dec). "Checked – number is correct" takes it out of Invalid tracking
 *  for 5 days; if the carrier still has said nothing by then it is listed again (owner, 5 Dec). */
function TeamMark({ parcel, onSaved }) {
    const [mark, setMark] = useState(parcel.manual?.status ?? '');
    const [busy, setBusy] = useState(false);
    const toast = useToast();
    const save = async () => {
        setBusy(true);
        try {
            await api.post(`/shipping/shipments/${parcel.trackingId}/mark`, { mark: mark || null });
            toast.ok(mark ? 'Team mark saved.' : 'Team mark cleared.');
            onSaved();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    return (<div className="row mt-8" style={{ gap: 8 }}>
      <label className="small" htmlFor={`tm-${parcel.key}`}>Team mark</label>
      <select id={`tm-${parcel.key}`} className="select sm" style={{ width: 'auto' }} value={mark} onChange={(e) => setMark(e.target.value)}>
        {TEAM_MARKS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
      </select>
      <Button size="sm" loading={busy} disabled={mark === (parcel.manual?.status ?? '')} onClick={save}>Save</Button>
    </div>);
}

const JOURNEY = ['Ordered', 'Dispatched', 'In transit', 'Out for delivery', 'Delivered'];
/** Where a parcel is on the five-step journey (0-4), from its stage and carrier status. */
function journeyIndex(p) {
    if (p.cat === 'delivered')
        return 4;
    if (p.stage === 'pre_dispatch')
        return 0;
    if (p.status === 'out_for_delivery')
        return 3;
    return ['', 'pending', 'info_received'].includes(p.status || '') ? 1 : 2;
}

/** The carrier's own answer on a FedEx or DHL parcel (the server asks FedEx and DHL itself): did the carrier receive
 * it, and where is it. */
export function fedexLines(fx, c = 'FedEx') {
    if (!fx)
        return [];
    const checked = fx.checkedAt ? ` (asked ${c} ${timeAgo(fx.checkedAt)})` : '';
    if (fx.ack === 'not_found')
        return [[c, `${c} does not know this tracking number${checked}.`]];
    const ack = fx.ack === 'received'
        ? `Received by ${c}${fx.receivedAt ? ` ${fmtDateTime(fx.receivedAt)}` : ''}${fx.receivedPlace ? ` · ${fx.receivedPlace}` : ''}`
        : fx.ack === 'cancelled' ? `${c} says this shipment was cancelled`
            : `Not received by ${c}: label created${fx.labelAt ? ` ${fmtDateTime(fx.labelAt)}` : ''}, no pickup scan yet`;
    const now = fx.deliveredAt
        ? `Delivered ${fmtDateTime(fx.deliveredAt)}${fx.place ? ` · ${fx.place}` : ''} (confirmed by ${c})`
        : `${fx.text || (fx.status || '').replace(/_/g, ' ') || 'No status'}${fx.lastText && fx.lastText !== fx.text ? `: ${fx.lastText}` : ''}${fx.place ? ` · ${fx.place}` : ''}${fx.eta ? ` · expected ${fmtDate(fx.eta)}` : ''}`;
    return [[`${c} acknowledgement`, `${ack}${checked}`], [`${c} status`, `${now}${fx.exception ? `. ${fx.exception}` : ''}${fx.service ? ` · ${fx.service}` : ''}`]];
}

/** One parcel in the order drawer: key facts, the journey bar, the carrier timeline and the next step. */
function ParcelPanel({ p, order, many, onSaved }) {
    const canChange = useChangeable('shipping');   // a team mark already set is listed with the parcel's facts
    const at = journeyIndex(p);
    const bad = ['red', 'orange', 'tracking_missing'].includes(p.cat);
    const warn = p.cat === 'yellow';
    const [allScans, setAllScans] = useState(false);
    const newest = newestFirst(p.events);
    const events = allScans ? newest : newest.slice(0, SCANS_SHOWN);
    const hidden = (p.events?.length ?? 0) - SCANS_SHOWN;
    const extra = [
        ...(p.deliveredBy?.detail ? [['Delivered', p.deliveredBy.detail]] : p.resolved ? [['Resolved', `${p.resolved.label} (${p.resolved.by === 'team' ? `team${p.resolved.who ? `: ${p.resolved.who}` : ''}` : p.resolved.by === 'shopify' ? 'Shopify' : `carrier: ${p.resolved.detail || 'last update'}`})${p.resolved.at ? ` · ${timeAgo(p.resolved.at)}` : ''}`]] : []),
        ...(p.reshipped ? [['Reshipped', `${p.reshipped.detail}${p.reshipped.newOrder && p.reshipped.newOrder !== order ? ` New order ${p.reshipped.newOrder}.` : ''}${p.reshipped.newTracking ? ` New tracking ${p.reshipped.newTracking}.` : ''} Close this old parcel in Shopify / Amazon.`]] : []),
        ...fedexLines(p.fedex),
        ...fedexLines(p.dhl, 'DHL'),
        ...(p.amazonStatus ? [['Amazon (MCF)', `${p.amazonStatus}${p.amazonAt ? ` · ${timeAgo(p.amazonAt)}` : ''}${p.amazonTracking && p.amazonTracking !== p.tracking ? ` · Amazon's tracking ${p.amazonTracking} (Shopify has a different number)` : ''}`]] : []),
        ...(p.manual ? [['Team mark', `${TEAM_LABEL[p.manual.status] ?? p.manual.status}${p.manual.at ? ` · ${timeAgo(p.manual.at)}` : ''}`]] : []),
        ...(p.checkedUntil ? [['Off Invalid tracking until', `${fmtDate(p.checkedUntil)} (back on the list then if the carrier has still said nothing)`]] : []),
        ...(p.delayReason ? [['Delay reason', p.delayReason]] : []),
    ];
    return (<section className="parcel">
      <div className="parcel-head">
        <div style={{ minWidth: 0 }}>
          <div className="parcel-carrier">{p.carrier || 'Unknown carrier'}{many && p.tracking ? <span className="mono faint"> {p.tracking}</span> : null}</div>
          <div className="row-wrap mt-4" style={{ gap: 4 }}><CatPill cat={p.cat} resolved={p.resolved}/>{p.exception ? <Pill tone="crit">{p.exception.replace(/_/g, ' ')}</Pill> : null}</div>
        </div>
        <div className="parcel-days">{p.cat === 'delivered' ? <span>Delivered</span> : <>{dayText(p.days)}<span>since last update</span></>}</div>
      </div>
      <div className="parcel-meta">
        <div><small>Tracking</small><b className="mono">{p.missingTracking ? 'Missing' : p.trackUrl ? <a href={p.trackUrl} target="_blank" rel="noreferrer">{p.tracking}</a> : (p.tracking || '—')}</b></div>
        <div><small>Carrier status</small><b>{(p.status || '').replace(/_/g, ' ') || '—'}</b></div>
        <div><small>Ordered</small><b>{p.orderCreatedAt ? fmtDateTime(p.orderCreatedAt) : '—'}</b></div>
        <div><small>Dispatched</small><b>{p.dispatchedAt ? fmtDateTime(p.dispatchedAt) : 'Not yet'}</b></div>
        <div><small>Promised by</small><b>{p.promisedAt ? fmtDateTime(p.promisedAt) : '—'}</b></div>
        <div><small>Last scan</small><b>{p.lastScanAt ? timeAgo(p.lastScanAt) : 'No scan data'}</b></div>
      </div>
      <div className="parcel-journey" aria-label={`Journey: ${JOURNEY[at]}`}>
        {JOURNEY.map((label, i) => <span key={label} className={`pj-seg${i < at ? ' done' : i === at ? (at === 4 ? ' done' : bad ? ' crit' : warn ? ' warn' : ' now') : ''}`} title={label}/>)}
      </div>
      <div className="pj-labels">{JOURNEY.map((label, i) => <span key={label} className={i === at ? 'on' : ''}>{label}</span>)}</div>
      <div className="parcel-sub">Tracking history</div>
      {events.length ? (<ol className="ptl">{events.map((e, i) => (
          <li key={e.at + e.description} className={`ptl-ev${i === 0 ? (e.status === 'delivered' ? ' done' : bad ? ' crit' : ' now') : ' done'}`}>
            <b>{e.description}</b><span>{fmtDateTime(e.at)}{e.location ? ` · ${e.location}` : ''}</span>
          </li>))}</ol>)
        : <div className="muted small">{p.missingTracking ? 'No tracking number, so there are no scans.' : 'No carrier scan has been recorded yet.'}</div>}
      {hidden > 0 ? <div className="mt-4"><Button size="xs" variant="ghost" onClick={() => setAllScans(!allScans)}>{allScans ? `Show the latest ${SCANS_SHOWN} only` : `Show all ${p.events.length} scans`}</Button></div> : null}
      {extra.length ? <div className="mt-12"><Kv items={extra}/></div> : null}
      <div className={`parcel-next${bad ? ' crit' : ''}`}><b>Next step</b>{p.action}</div>
      <div className="row-wrap mt-8">
        {p.trackUrl ? <a className="btn sm" href={p.trackUrl} target="_blank" rel="noreferrer">Track on carrier site <Icon name="external" size="sm"/></a> : null}
      </div>
      {canChange && p.trackingId && !['delivered', 'resolved'].includes(p.cat) ? <TeamMark parcel={p} onSaved={onSaved}/> : null}
    </section>);
}

/** Production actions on an order not dispatched yet (owner, 12 Dec 2026): Cancelled, Refunded and Moved take it off
 *  the In production list, On hold keeps it there with its reason. Saved in Flowmerce only; each can be undone. */
function ProductionOutcome({ a, busy, run }) {
    const [ask, setAsk] = useState('');       // Moved / On hold: waiting for where or why
    const [why, setWhy] = useState('');
    const p = a.production;
    if (p)
        return (<div className="row-wrap mt-12">
          <Pill tone={p.closes ? 'neutral' : 'warn'}>{p.label}{p.ref ? ` · ${p.ref}` : ''}</Pill>
          <span className="muted xs">by {p.by || 'the team'} · {timeAgo(p.at)}.{p.closes ? ' Off the In production list.' : ' Still on the In production list.'}</span>
          <Button size="sm" loading={busy === 'clear_production'} onClick={() => run('clear_production', {}, 'Removed. The order is back on the In production list.')}>Undo</Button>
        </div>);
    const save = (k, ref = '') => run('production', { text: k, ref }, `Marked ${PRODUCTION_OUTCOMES.find(([x]) => x === k)[1].toLowerCase()}.`);
    return (<div className="mt-12">
      <div className="small">What happened to this order before dispatch (Shopify is not changed):</div>
      <div className="row-wrap mt-4">{PRODUCTION_OUTCOMES.map(([k, l]) => (<Button key={k} size="sm" variant={ask === k ? 'primary' : undefined}
          loading={busy === 'production' && ask === k}
          onClick={() => { if (PRODUCTION_ASK[k]) { setAsk(k); setWhy(''); } else save(k); }}>{l}</Button>))}</div>
      {ask ? (<div className="row mt-8">
          <input className="input sm" style={{ flex: 1 }} value={why} onChange={(e) => setWhy(e.target.value)} maxLength={120} autoFocus
            placeholder={PRODUCTION_ASK[ask]} aria-label={PRODUCTION_ASK[ask]}/>
          <Button size="sm" variant="primary" disabled={!why.trim()} loading={busy === 'production'} onClick={() => save(ask, why).then((saved) => { if (saved) setAsk(''); })}>Save</Button>
          <Button size="sm" variant="ghost" onClick={() => setAsk('')}>Cancel</Button>
        </div>) : null}
    </div>);
}

/** The Overview's order search (owner, 12 Dec 2026): an order or tracking number, wherever the order is now (in
 *  production, shipping, delivered, closed). Asks the server only once typing stops and 3 letters or digits are in;
 *  a result opens the order's panel with its whole journey. */
export function OrderSearch({ brand, onOpen, onOpenGift }) {
    const [text, setText] = useState('');
    const [q, setQ] = useState('');
    useEffect(() => {
        const t = setTimeout(() => setQ(text.trim()), 300);
        return () => clearTimeout(t);
    }, [text]);
    const ready = q.replace(/[^a-z0-9]/gi, '').length >= 3;
    const res = useApi(ready ? `/shipping/find${qs({ q, brand })}` : null);
    const found = ready ? res.data?.orders : null;
    const gifts = found ? res.data.gifts ?? null : [];
    const { brandOf } = useApp();
    return (<Card title="Find an order" sub="Order or tracking number. Finds it in production, on its way, delivered or closed.">
      <div className="input-icon" style={{ maxWidth: 420 }}><Icon name="search"/>
        <input className="input sm" value={text} onChange={(e) => setText(e.target.value)} placeholder="For example 10177 or a tracking number" aria-label="Find an order by order or tracking number"/></div>
      {res.error && ready ? <ErrorState error={res.error} onRetry={res.reload}/> : null}
      {found ? (found.length ? (<div className="table-wrap mt-8"><table className="t compact">
          <thead><tr><th>Order</th><th>Where it is now</th><th className="hide-sm">Placed</th></tr></thead>
          <tbody>{found.map((o) => (<tr key={`${o.brand}|${o.order}`}>
            <td className="nowrap"><Button size="xs" variant="ghost" onClick={() => onOpen(o.order, o.brand)} title="Open this order's journey">{o.order}</Button>
              {brand ? null : <span className="muted xs"> {brandOf(o.brand)?.short ?? o.brand}</span>}</td>
            <td className="small">{o.where}</td>
            <td className="hide-sm small">{o.placedAt ? fmtDate(o.placedAt) : <span className="faint">No date</span>}</td>
          </tr>))}</tbody>
        </table></div>) : gifts?.length ? null : <div className="muted small mt-8">No order or tracking number holds “{q}”.</div>) : null}
      <FoundGifts gifts={gifts} brand={brand} onOpen={onOpenGift}/>
    </Card>);
}

/** The gifts to creators the order search found (owner, 22 Dec 2026), apart from customers' orders. One still on its way
 *  opens in Gift items; `gifts` null: the server could not read them, and the customers' orders above still count. */
function FoundGifts({ gifts, brand, onOpen }) {
    const { brandOf } = useApp();
    if (gifts === null)
        return <div className="muted small mt-8">Gifts to creators could not be searched just now.</div>;
    if (!gifts.length) return null;
    return (<div className="table-wrap mt-8"><table className="t compact">
      <thead><tr><th>Gift to a creator</th><th>Where it is now</th></tr></thead>
      <tbody>{gifts.map((g) => (<tr key={g.number}>
        <td className="nowrap">{g.listed ? <button type="button" className="link-btn small" onClick={() => onOpen(g.number)} title="Open in Gift items">{g.number}</button> : <span className="small">{g.number}</span>}
          {brand ? null : <span className="muted xs"> {brandOf(g.brand)?.short ?? g.brand}</span>}</td>
        <td className="small">{giftWhere(g)}</td>
      </tr>))}</tbody>
    </table></div>);
}

/** The order's whole journey (owner, 12 Dec 2026): placed, production step, Amazon, each parcel, and what it waits for.
 *  While it waits the line under the title is its production step; once dispatched, its carriers' word. */
function JourneyCard({ j, packages }) {
    const sub = j.step ? `In production: ${j.stepLabel}${j.printer ? ' · waiting for printer' : ''}${j.outOfStock ? ' · out of stock' : ''}`
        : !j.stage ? carrierWord(packages) : '';
    return (<Card title="Journey" sub={sub || undefined}>
      <ol className="ptl">{j.journey.map((s, i) => (
        <li key={`${s.key}|${i}`} className={`ptl-ev${s.at ? ' done' : ' now'}`}>
          <b>{s.label}</b><span>{s.at ? fmtDateTime(s.at) : 'Now'}{s.detail ? ` · ${s.detail}` : ''}</span>
        </li>))}</ol>
    </Card>);
}

/** Each item of the order with its stock in India and at Amazon (owner, 12 Dec 2026), every figure with its date.
 *  `stock` null: the server could not read it, so the card says so rather than show nothing. */
function StockCard({ stock }) {
    if (!stock)
        return <Card title="Stock"><div className="muted small">Stock could not be read just now. The rest of the order is up to date.</div></Card>;
    return (<Card title="Stock" sub="For each item: India stock list and Amazon (FBA)">
      {stock.items.length ? (<div className="col" style={{ gap: 10 }}>{stock.items.map((it, i) => (
          <div key={`${it.sku}|${i}`} className="small">
            <b>{it.title}</b>{it.variant ? ` · ${it.variant}` : ''} <span className="muted">× {it.quantity}{it.sent ? `, ${it.sent} sent` : ''}{it.sku ? ` · ${it.sku}` : ' · no SKU'}</span>
            <div className="muted xs">India: {indiaStockText(it.india)}</div>
            <div className="muted xs">Amazon: {amazonStockText(it.amazon)}</div>
          </div>))}</div>) : <div className="muted small">No items of this order were found in the database.</div>}
    </Card>);
}

export function OrderDrawer({ order, brand, onClose, onChanged }) {
    const q = useApi(`/shipping/shipments/${encodeURIComponent(order)}${brand ? `?brand=${encodeURIComponent(brand)}` : ''}`);
    const d = q.data;
    const saved = () => { q.reload(); onChanged?.(); };   // a team mark: the drawer and the lists behind it
    const { brandOf } = useApp();
    const canChange = useChangeable('shipping');
    const who = brand && brand !== 'all' ? brandOf(brand)?.short ?? brand : null;   // two brands can share an order number
    return (<Drawer title={`Order ${order}${who ? ` · ${who}` : ''}`} onClose={onClose}>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !d ? <LoadingBlock rows={6}/> : (<div className="col" style={{ gap: 16, padding: '16px 18px 24px' }}>
          {d.shopifyUrl ? <div><ShopifyOrderLink url={d.shopifyUrl} label="Open in Shopify"/></div> : null}
          {d.excluded ? <div className="callout warn"><Icon name="info"/><div>This order is {d.excluded}, so it is left out of the active figures.</div></div> : null}
          {d.journey ? <JourneyCard j={d.journey} packages={d.packages}/> : null}
          {'stock' in d ? <StockCard stock={d.stock}/> : null}
          {d.sentUntracked ? <div className="muted small">{d.sentUntracked}: its parcels are no longer followed here. Shopify has the dispatch details.</div>
            : !d.packages.length ? <div className="muted small">Nothing has been dispatched for this order yet.</div> : null}
          {d.packages.map((p) => <ParcelPanel key={p.key} p={p} order={order} many={d.packages.length > 1} onSaved={saved}/>)}
          {d.destination ? <div className="muted small">Ship to {d.destination.city}, {d.destination.state} <span className="faint">(city and state only)</span></div> : null}
          {canChange ? <OrderActions order={order} detail={d} setData={q.setData} brand={brand} onChanged={onChanged}/> : <TeamRecord annotation={d.annotation}/>}
          <Card title="Order check">
            {d.check ? (<Kv items={[
                  ['Fulfilment', d.check.fulfillment || '—'],
                  ['Payment', d.check.financial || '—'],
                  ['Cancelled', d.check.cancelled ? 'Yes' : 'No'],
                  ['Note says DONE', d.check.notesSayDone ? 'Yes' : 'No'],
                  ['Order value', fmtMoney(d.check.total, d.check.currency)],
                  ['Amazon (MCF)', d.check.amazon ? `${d.check.amazon}${d.check.amazonAt ? ` · ${timeAgo(d.check.amazonAt)}` : ''}` : (d.check.amazonKnown === false ? 'Not read yet' : 'No Amazon record')],
              ]}/>) : <div className="muted small">{d.checkAvailable ? 'No order check is stored for this order.' : 'Order checks are unavailable right now.'}</div>}
            <div className="muted xs mt-8">The order note itself is never shown here, only whether it says DONE.</div>
          </Card>
        </div>)}
    </Drawer>);
}

/** Tracking-number sheet check. PREVIEW ONLY: the server reports what would change and changes nothing. */
export function ImportPreview({ brand }) {
    const [text, setText] = useState('');
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    const [result, setResult] = useState(null);
    const [carriers, setCarriers] = useState([]);
    const readFile = (file) => {
        if (!file)
            return;
        const reader = new FileReader();
        reader.onload = () => setText(String(reader.result ?? ''));
        reader.readAsText(file);
    };
    const fillSample = async () => {
        try {
            const r = await api.get(`/shipping/import/sample${brand ? `?brand=${brand}` : ''}`);
            setText(r.text);
            setCarriers(r.carriers ?? []);
            setResult(null);
        }
        catch (e) {
            setError(e);
        }
    };
    const check = async () => {
        setBusy(true);
        setError(null);
        try {
            const r = await api.post(`/shipping/import/preview${brand ? `?brand=${brand}` : ''}`, { text });
            setResult(r);
            if (r.carriers)
                setCarriers(r.carriers);
        }
        catch (e) {
            setResult(null);
            setError(e);
        }
        finally {
            setBusy(false);
        }
    };
    return (<Card title="Tracking number sheet (preview only)" sub="Paste or upload a CSV with the columns order_number, tracking_number, carrier. Nothing is saved anywhere: this only shows what would change.">
      <div className="col" style={{ gap: 10 }}>
        <textarea className="textarea" rows={5} value={text} onChange={(e) => setText(e.target.value)} placeholder={'order_number,tracking_number,carrier\n#1234,9400111202555842761234,USPS'} aria-label="Sheet contents"/>
        <div className="row-wrap">
          <input type="file" accept=".csv,text/csv,text/plain" onChange={(e) => readFile(e.target.files?.[0])} aria-label="Upload a CSV"/>
          <Button variant="primary" loading={busy} disabled={!text.trim()} onClick={check} icon="search">Check sheet</Button>
          <Button onClick={fillSample}>Use a sample sheet</Button>
          {carriers.length ? <span className="muted small">Carriers: {carriers.join(', ')}.</span> : null}
        </div>
        <ErrorState error={error}/>
        {result ? (<>
            <div className="small"><b>{result.rows.length}</b> rows · <b>{result.counts.will_update}</b> would update · <b>{result.counts.skip_has_tracking}</b> already have tracking · <b>{result.counts.ambiguous}</b> need a choice · <b>{result.counts.error}</b> errors <span className="muted">· {result.note}</span></div>
            <div className="table-wrap"><table className="t compact">
                <thead><tr><th>Line</th><th>Order</th><th>Tracking</th><th>Carrier</th><th>Result</th><th>Why</th></tr></thead>
                <tbody>{result.rows.map((r) => (<tr key={r.line}>
                    <td>{r.line}</td><td>{r.order || '—'}</td><td className="mono small">{r.tracking || '—'}</td><td>{r.carrier || '—'}</td>
                    <td><Pill tone={OUTCOME[r.outcome]?.tone ?? 'neutral'}>{OUTCOME[r.outcome]?.label ?? r.outcome}</Pill></td><td className="small">{r.message}</td></tr>))}</tbody>
              </table></div>
          </>) : null}
      </div>
    </Card>);
}
