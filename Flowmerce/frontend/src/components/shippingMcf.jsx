'use client';
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { fmtDate, fmtDateTime, fmtInt, timeAgo } from '../lib/format';
import { dayText } from '../lib/shipping';
import { ORDER_FILTERS, TRACK_FILTERS, VERDICT, arrivalText, cheapestSpeed, countsFor, fmtCents, ordersFor, trackedFor, trackingLink } from '../lib/mcf';
import { Button, Card, Empty, ErrorState, Field, LoadingBlock, Paged, Pill } from './ui';
import { ConfirmDialog, Drawer, useToast } from './overlays';
import { Icon } from './Icon';
import { Notice } from './notices';
import { ShopifyOrderLink, Tile } from './shipping';

/* Shipping > Send to Amazon (MCF), Dec 2026. Shopify orders that Amazon's own stock (FBA) can ship, sent to Amazon as
 * Multi-Channel Fulfillment orders, and the tracking of every MCF order. Same rules as the team's Apps Script and the
 * R1 ERP screen: the MCF id is SHOP-<order>, an order ships only from its own store's Amazon account, and Amazon's MCF
 * list decides what was sent.
 * Requests: one when the page opens (GET /api/shipping/mcf). An order's prices (POST /mcf/preview) and Amazon's live
 * tracking (GET /mcf/track) load only when asked. Sending (POST /mcf/send) creates a real order at Amazon, which
 * charges its fee: it shows only when the server says this person may send (SHIPPING_MCF_SEND and the admin
 * permission), and asks for the order number to be typed first. Nothing is written to Shopify.
 * Errors: a failed read shows the usual error with Retry; a failed price check or send shows Amazon's own reason. */

const ROWS = 15;

export function McfTab({ brand }) {
    const q = useApi(`/shipping/mcf${qs({ brand })}`);
    const [view, setView] = useState('orders');
    const [open, setOpen] = useState(null);       // an open Shopify order (row)
    const [track, setTrack] = useState(null);     // an MCF order to track live
    if (q.error)
        return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data)
        return <LoadingBlock rows={6}/>;
    const d = q.data;
    if (d.enabled === false)
        return (<Empty icon="send" title="Send to Amazon is switched off">
          This page is switched off by the setting SHIPPING_MCF_PAGE=off.</Empty>);
    const c = d.counts;
    return (<div className="col" style={{ gap: 16 }}>
      <McfNotices d={d}/>
      <div className="kpis kpis-5">
        <Tile label="Ready for Amazon" value={c.ready} tone={c.ready ? 'ok' : undefined} foot="Amazon has every item"
          onClick={() => setView('orders:ready')}/>
        <Tile label="Partly in stock" value={c.part} tone={c.part ? 'warn' : undefined} foot="some items at Amazon"
          onClick={() => setView('orders:part')}/>
        <Tile label="Sent, not fulfilled" value={c.sent} foot="open MCF orders" onClick={() => setView('orders:sent')}/>
        <Tile label="Needs attention" value={c.problems} tone={c.problems ? 'crit' : undefined} foot="late, stuck or a problem"
          onClick={() => setView('tracking:needs')}/>
        <Tile label="MCF orders tracked" value={c.tracked} foot={`last ${d.windowDays} days`} onClick={() => setView('tracking:all')}/>
      </div>
      <div className="row-wrap">
        <div className="seg" role="group" aria-label="View">
          <button aria-pressed={view.startsWith('orders')} onClick={() => setView('orders')}>Orders to send</button>
          <button aria-pressed={view.startsWith('tracking')} onClick={() => setView('tracking')}>Tracking</button>
        </div>
        <span className="spacer"/>
        <span className="muted xs">{d.stockAsOf ? `Amazon stock as of ${timeAgo(d.stockAsOf)}` : 'Amazon stock time not known'} · updated every 5 minutes</span>
        <Button size="sm" icon="refresh" onClick={q.reload}>Reload</Button>
      </div>
      {view.startsWith('orders')
        ? <OrdersList key={view} d={d} brand={brand} start={view.split(':')[1] || 'ready'} onOpen={setOpen}/>
        : <TrackingList key={view} d={d} start={view.split(':')[1] || 'needs'} onTrack={setTrack}/>}
      {open ? <OrderPanel row={open} d={d} onClose={() => setOpen(null)} onSent={() => { setOpen(null); q.reload(); }}
        onTrack={(m) => setTrack({ ...m, store: open.store })}/> : null}
      {track ? <TrackPanel m={track} onClose={() => setTrack(null)}/> : null}
    </div>);
}

function McfNotices({ d }) {
    const missing = Object.entries(d.accounts ?? {}).filter(([, ok]) => !ok).map(([s]) => s);
    return (<>
      {!d.sendOn ? <Notice tone="info" title="Prices and tracking only.">Sending is switched off (SHIPPING_MCF_SEND=off), so no order can be sent to Amazon from here.</Notice>
        : !d.canSend ? <Notice tone="info">Only an administrator can send orders to Amazon. You can check prices and tracking.</Notice> : null}
      {missing.length ? <Notice tone="warn">The Amazon account of {missing.join(' and ')} is not connected, so its orders cannot be priced or sent. Each order ships only from its own store's Amazon account.</Notice> : null}
      {d.unavailable?.length ? <Notice tone="warn" title="Some data is unavailable:">{d.unavailable.join('; ')}. Orders are shown without it; try Reload in a minute.</Notice> : null}
      {d.capped ? <Notice tone="info">Only the newest open orders are listed. Older open orders are not shown here.</Notice> : null}
    </>);
}

/* ------------------------------------------------------------------ Orders to send */
function OrdersList({ d, brand, start, onOpen }) {
    const { brandOf } = useApp();
    const [filter, setFilter] = useState(start);
    const [text, setText] = useState('');
    const counts = countsFor(d.orders, ORDER_FILTERS, (rows, k) => ordersFor(rows, k));
    const rows = ordersFor(d.orders, filter, text);
    return (<>
      <div className="row-wrap">
        <div className="chips" role="group" aria-label="Which orders">
          {ORDER_FILTERS.map((f) => (<button key={f.key} className="chip" aria-pressed={filter === f.key} onClick={() => setFilter(f.key)}>
            {f.label} <span className="chip-n">{fmtInt(counts[f.key])}</span></button>))}
        </div>
        <span className="spacer"/>
        <div className="input-icon" style={{ width: 240, maxWidth: '100%' }}><Icon name="search"/>
          <input className="input sm" placeholder="Order, city or SKU" value={text} onChange={(e) => setText(e.target.value)} aria-label="Search orders"/></div>
      </div>
      <Card flush title={`${fmtInt(rows.length)} order${rows.length === 1 ? '' : 's'}`}
        sub={`Open Shopify orders of the last ${d.windowDays} days, newest first, with what Amazon's stock in the order's own store can ship. Open an order to see Amazon's price for each speed${d.canSend ? ' and send it' : ''}.`}>
        {!rows.length ? <Empty icon="checkCircle" title="No orders here">Nothing matches this filter.</Empty> : (
          <Paged rows={rows} size={ROWS} resetKey={`${filter}|${text}|${brand}`}>{(page) => (<div className="table-wrap"><table className="t compact">
            <thead><tr><th>Order</th><th>Amazon</th><th>Items at Amazon</th><th className="hide-sm">Ship to</th><th className="hide-sm">Placed</th><th className="r hide-sm">Value</th><th/></tr></thead>
            <tbody>{page.map((r) => {
                const v = VERDICT[r.verdict] ?? { label: r.verdict, tone: 'neutral' };
                const ok = r.lines.filter((l) => l.ok).length;
                return (<tr key={r.key}>
                  <td className="nowrap">
                    <Button size="xs" variant="ghost" onClick={() => onOpen(r)} title="Open this order">{r.order}</Button>
                    <ShopifyOrderLink url={r.shopifyUrl}/>
                    {brand === 'all' ? <span className="muted xs"> {brandOf(r.brand)?.short ?? r.store}</span> : null}
                  </td>
                  <td><Pill tone={v.tone} title={v.hint}>{v.label}</Pill>
                    {r.mcf?.[0] && r.verdict === 'sent' ? <div className="faint xs mt-4">{r.mcf[0].sfoId} · {r.mcf[0].flagLabel}</div> : null}</td>
                  <td className="small">{ok} of {r.lines.length} item{r.lines.length === 1 ? '' : 's'}
                    <div className="faint xs">{r.lines.slice(0, 2).map((l) => l.sku || l.title).join(', ')}{r.lines.length > 2 ? ` +${r.lines.length - 2}` : ''}</div></td>
                  <td className="small hide-sm">{[r.city, r.state].filter(Boolean).join(', ') || '—'}{r.country && r.country !== 'US' ? <Pill tone="warn">{r.country}</Pill> : null}</td>
                  <td className="small hide-sm">{r.days ? `${dayText(r.days)} ago` : 'Today'}</td>
                  <td className="r small hide-sm">{fmtCents(r.totalCents, r.currency)}</td>
                  <td className="r"><Button size="xs" variant={r.verdict === 'ready' ? 'primary' : undefined} onClick={() => onOpen(r)}>
                    {r.verdict === 'sent' ? 'Track' : r.verdict === 'ready' || r.verdict === 'part' ? 'Check price' : 'Details'}</Button></td>
                </tr>);
            })}</tbody>
          </table></div>)}</Paged>)}
      </Card>
    </>);
}

/* ------------------------------------------------------------------ One order: stock, Amazon's prices, send */
function OrderPanel({ row, d, onClose, onSent, onTrack }) {
    const toast = useToast();
    const [pv, setPv] = useState(null);
    const [busy, setBusy] = useState('');
    const [speed, setSpeed] = useState('');
    const [comment, setComment] = useState('');
    const [allowPart, setAllowPart] = useState(false);
    const [confirm, setConfirm] = useState(false);
    const v = VERDICT[row.verdict] ?? { label: row.verdict, tone: 'neutral' };
    const canPrice = row.account && (row.verdict === 'ready' || row.verdict === 'part');
    const getPrices = async () => {
        setBusy('preview');
        try {
            const r = await api.post('/shipping/mcf/preview', { store: row.store, order: row.order });
            setPv(r);
            setSpeed(cheapestSpeed(r.options));
            setAllowPart(false);
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy('');
        }
    };
    const send = async () => {
        setBusy('send');
        try {
            const r = await api.post('/shipping/mcf/send', { store: row.store, order: row.order, speed, comment, allowPart, confirm: true });
            if (r.state === 'sent')
                toast.ok(`Sent ${r.order} to Amazon as ${r.mcfId} (${r.speed}). It shows here as sent; tracking follows once Amazon ships.`);
            else
                toast.ok(`${r.order} was already sent to Amazon as ${r.mcfId}. Nothing new was created.`);
            setConfirm(false);
            onSent();
        }
        catch (e) {
            toast.error(e);
            setConfirm(false);
        }
        finally {
            setBusy('');
        }
    };
    const chosen = pv?.options.find((o) => o.speed === speed);
    const part = pv && pv.sending < pv.of;
    const ready = d.canSend && pv && chosen?.fulfillable && !pv.alreadySent.length && (!part || allowPart);
    return (<Drawer title={<>{row.order} <Pill tone={v.tone}>{v.label}</Pill></>} onClose={onClose}>
      <div className="col" style={{ gap: 14 }}>
        <div className="parcel-meta">
          <div><small>Store</small><b>{row.store}</b></div>
          <div><small>Placed</small><b>{row.placedAt ? fmtDateTime(row.placedAt) : '—'}</b></div>
          <div><small>Ship to</small><b>{[row.city, row.state, row.country].filter(Boolean).join(', ') || '—'}</b></div>
          <div><small>Order value</small><b>{fmtCents(row.totalCents, row.currency)}</b></div>
        </div>
        <div className="row-wrap"><ShopifyOrderLink url={row.shopifyUrl} label="Open in Shopify"/></div>

        <section>
          <div className="parcel-sub">Items still to send</div>
          <div className="table-wrap"><table className="t compact">
            <thead><tr><th>Item</th><th className="r">Need</th><th className="r">Amazon</th><th/></tr></thead>
            <tbody>{row.lines.map((l) => (<tr key={l.lineId}>
              <td className="small"><b>{l.title}</b>{l.variant ? <span className="muted"> · {l.variant}</span> : null}
                <div className="faint xs mono">{l.sku || 'no SKU'}{l.amazonSku && l.amazonSku !== l.sku ? ` → Amazon ${l.amazonSku}` : ''}</div></td>
              <td className="r">{l.need}</td>
              <td className="r small">{l.fulfillable === null ? <span className="faint">not at Amazon</span> : fmtInt(l.fulfillable)}
                {l.inbound ? <div className="faint xs">+{fmtInt(l.inbound)} on the way in</div> : null}</td>
              <td>{l.ok ? <Pill tone="ok">OK</Pill> : <Pill tone="warn">{l.sku ? 'Short' : 'No SKU'}</Pill>}</td>
            </tr>))}</tbody>
          </table></div>
        </section>

        {row.mcf?.length ? (<section>
          <div className="parcel-sub">At Amazon</div>
          {row.mcf.map((m) => (<div key={m.sfoId} className="row-wrap mt-4">
            <span className="mono small">{m.sfoId}</span><Pill tone={m.tone}>{m.flagLabel}</Pill>
            <span className="muted xs">{m.status || 'sent'}{m.receivedAt ? ` · ${timeAgo(m.receivedAt)}` : ''}</span>
            <Button size="xs" onClick={() => onTrack(m)}>Live tracking</Button>
          </div>))}
        </section>) : null}

        {canPrice && !pv ? (<div className="row-wrap">
            <Button variant="primary" icon="refresh" loading={busy === 'preview'} onClick={getPrices}>Get Amazon's prices</Button>
            <span className="muted xs">Asks Amazon for each speed. Nothing is created.</span>
          </div>) : null}
        {!row.account ? <Notice tone="warn">The Amazon account of {row.store} is not connected.</Notice> : null}

        {pv ? (<section>
          <div className="parcel-sub">Amazon's price for {pv.sending} of {pv.of} item{pv.of === 1 ? '' : 's'} · to {[pv.to.city, pv.to.state].filter(Boolean).join(', ')}</div>
          {pv.alreadySent.length ? <Notice tone="info">Already at Amazon as {pv.alreadySent.join(', ')}. Sending again is not offered.</Notice> : null}
          <div className="mcf-speeds" role="radiogroup" aria-label="Shipping speed">
            {pv.options.map((o) => (<button key={o.speed} type="button" role="radio" aria-checked={speed === o.speed} disabled={!o.fulfillable}
                className={`mcf-speed${speed === o.speed ? ' on' : ''}`} onClick={() => setSpeed(o.speed)}>
              <span className="mcf-speed-name">{o.speed}</span>
              <span className="mcf-speed-fee">{o.fulfillable ? fmtCents(o.feeCents, o.currency) : 'Cannot ship'}</span>
              <span className="mcf-speed-date">{o.fulfillable ? arrivalText(o.earliestArrival, o.latestArrival) : (o.unfulfillable.flatMap((u) => u.reasons).join(', ') || 'Amazon cannot ship this speed')}</span>
              {o.weight ? <span className="faint xs">{o.weight}</span> : null}
            </button>))}
          </div>
          {part ? (<label className="row mt-8 small" style={{ gap: 8 }}>
              <input type="checkbox" checked={allowPart} onChange={(e) => setAllowPart(e.target.checked)}/>
              Send only the {pv.sending} item{pv.sending === 1 ? '' : 's'} Amazon has; the rest ships from India.
            </label>) : null}
          {d.canSend ? (<>
            <Field label="Note on Amazon's packing slip" hint="Optional. Leave empty for “Thank you for your order.”">
              <input className="input" maxLength={250} value={comment} onChange={(e) => setComment(e.target.value)}/>
            </Field>
            <div className="row-wrap mt-8">
              <Button variant="primary" icon="send" disabled={!ready} onClick={() => setConfirm(true)}>
                Send to Amazon{chosen?.fulfillable ? ` · ${fmtCents(chosen.feeCents, chosen.currency)}` : ''}</Button>
              <Button variant="ghost" loading={busy === 'preview'} onClick={getPrices}>Check again</Button>
              <span className="muted xs">MCF id {pv.mcfId}</span>
            </div>
          </>) : <div className="muted xs mt-8">MCF id would be {pv.mcfId}.</div>}
        </section>) : null}
      </div>
      {confirm ? (<ConfirmDialog title={`Send ${row.order} to Amazon?`} confirmLabel="Send to Amazon" phrase={row.order}
          busy={busy === 'send'} onClose={() => setConfirm(false)} onConfirm={send}>
          <div className="small">Amazon creates MCF order <b className="mono">{pv.mcfId}</b> from the {row.store} account and ships {pv.sending} item{pv.sending === 1 ? '' : 's'} by <b>{speed}</b>, {arrivalText(chosen?.earliestArrival, chosen?.latestArrival)}.</div>
          <div className="small">Amazon charges about <b>{fmtCents(chosen?.feeCents, chosen?.currency)}</b>. This cannot be undone here; cancel it in Seller Central if needed. Shopify is not changed.</div>
        </ConfirmDialog>) : null}
    </Drawer>);
}

/* ------------------------------------------------------------------ Tracking */
function TrackingList({ d, start, onTrack }) {
    const [filter, setFilter] = useState(start);
    const counts = countsFor(d.tracked, TRACK_FILTERS, trackedFor);
    const rows = trackedFor(d.tracked, filter);
    return (<>
      <div className="chips" role="group" aria-label="Which MCF orders">
        {TRACK_FILTERS.map((f) => (<button key={f.key} className="chip" aria-pressed={filter === f.key} onClick={() => setFilter(f.key)}>
          {f.label} <span className="chip-n">{fmtInt(counts[f.key])}</span></button>))}
      </div>
      <Card flush title={`${fmtInt(rows.length)} MCF order${rows.length === 1 ? '' : 's'}`}
        sub={`Every Amazon MCF order of the last ${d.windowDays} days (sent from here or anywhere else), worst first. From the Amazon sync, every 5 minutes; open one for Amazon's live scans.`}>
        {!rows.length ? <Empty icon="checkCircle" title="Nothing here">No MCF order in this list.</Empty> : (
          <Paged rows={rows} size={ROWS} resetKey={filter}>{(page) => (<div className="table-wrap"><table className="t compact">
            <thead><tr><th>MCF order</th><th>State</th><th>Tracking</th><th className="hide-sm">Expected</th><th className="hide-sm">Last scan</th><th/></tr></thead>
            <tbody>{page.map((m) => {
                const p = m.packages[0];
                const link = trackingLink(p?.carrier, p?.trackingNumber);
                return (<tr key={m.sfoId}>
                  <td className="nowrap"><span className="mono small">{m.sfoId}</span>
                    <div className="faint xs">{m.store}{m.shown ? ` · order ${m.shown}` : ''}{m.receivedAt ? ` · ${fmtDate(m.receivedAt)}` : ''}</div></td>
                  <td><Pill tone={m.tone}>{m.flagLabel}</Pill><div className="faint xs">{m.status}</div></td>
                  <td className="small">{p?.trackingNumber ? (link ? <a className="mono" href={link} target="_blank" rel="noreferrer">{p.trackingNumber}</a> : <span className="mono">{p.trackingNumber}</span>) : <span className="faint">none yet</span>}
                    {p ? <div className="faint xs">{p.carrier}{m.packages.length > 1 ? ` · ${m.packages.length} parcels` : ''}</div> : null}</td>
                  <td className="small hide-sm">{p?.eta ? fmtDate(p.eta) : '—'}</td>
                  <td className="small hide-sm">{p?.lastEventAt ? <>{timeAgo(p.lastEventAt)}<div className="faint xs">{p.lastEventText}</div></> : '—'}</td>
                  <td className="r"><Button size="xs" onClick={() => onTrack(m)}>Live</Button></td>
                </tr>);
            })}</tbody>
          </table></div>)}</Paged>)}
      </Card>
    </>);
}

/** Amazon's live answer for one MCF order: status, parcels and each parcel's scans (asked when opened). */
function TrackPanel({ m, onClose }) {
    const t = useApi(`/shipping/mcf/track${qs({ store: m.store, id: m.sfoId })}`, { remember: false });
    return (<Drawer title={<>{m.sfoId} {m.flagLabel ? <Pill tone={m.tone}>{m.flagLabel}</Pill> : null}</>} onClose={onClose}>
      {t.error ? <ErrorState error={t.error} onRetry={t.reload}/> : !t.data ? <LoadingBlock rows={5}/> : (<div className="col" style={{ gap: 14 }}>
        <div className="parcel-meta">
          <div><small>Amazon status</small><b>{t.data.status || '—'}</b></div>
          <div><small>Received by Amazon</small><b>{t.data.receivedAt ? fmtDateTime(t.data.receivedAt) : '—'}</b></div>
          <div><small>Speed</small><b>{t.data.speed || '—'}</b></div>
          <div><small>Now</small><b><Pill tone={t.data.tone}>{t.data.flagLabel}</Pill></b></div>
        </div>
        {!t.data.parcels.length ? <div className="muted small">Amazon has not shipped this order yet, so there is no parcel to track.</div> : null}
        {t.data.parcels.map((p) => {
            const link = p.tracking?.link || trackingLink(p.carrier, p.trackingNumber);
            const events = p.tracking?.events ?? [];
            return (<section key={p.number ?? p.trackingNumber} className="parcel">
              <div className="parcel-head"><div className="parcel-carrier">{p.carrier || 'Amazon'} <span className="mono faint">{p.trackingNumber || 'no number yet'}</span></div></div>
              <div className="parcel-meta">
                <div><small>Status</small><b>{p.tracking?.statusText || p.tracking?.status || p.shipment || '—'}</b></div>
                <div><small>Shipped</small><b>{p.shipped ? fmtDateTime(p.shipped) : 'Not yet'}</b></div>
                <div><small>Expected</small><b>{p.tracking?.eta || p.eta ? fmtDate(p.tracking?.eta || p.eta) : '—'}</b></div>
                <div><small>Signed for</small><b>{p.tracking?.signedBy ? 'Yes' : '—'}</b></div>
              </div>
              <div className="parcel-sub">Tracking history</div>
              {events.length ? (<ol className="ptl">{events.map((e, i) => (<li key={`${e.at}${e.text}`} className={`ptl-ev${i === 0 ? ' now' : ' done'}`}>
                  <b>{e.text || e.code}</b><span>{fmtDateTime(e.at)}{e.city ? ` · ${[e.city, e.state].filter(Boolean).join(', ')}` : ''}</span></li>))}</ol>)
                : <div className="muted small">No scans from Amazon yet.</div>}
              {link ? <div className="row-wrap mt-8"><a className="btn sm" href={link} target="_blank" rel="noreferrer">Track on carrier site <Icon name="external" size="sm"/></a></div> : null}
            </section>);
        })}
      </div>)}
    </Drawer>);
}
