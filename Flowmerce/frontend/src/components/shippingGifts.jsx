'use client';
/*
 * Shipping > Shipments > Gift items (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md, 2.4): the gifts to
 * creators Amazon is sending, from Instagram > Gift orders. A list of its own, one request (GET /api/shipping/gifts),
 * so a gift never sits among customers' orders or in their figures. Problems first, then the gift sent longest ago.
 * Read only, and without any money. A read that fails says so, with Try again; it never shows an empty list instead.
 */
import { useEffect, useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDate, fmtDateTime, timeAgo } from '../lib/format';
import { handleText } from '../lib/instagramCreators';
import { STATES, itemsText } from '../lib/instagramGifts';
import { Icon } from './Icon';
import { pageFoot } from './instagramWork';
import { BrandTag, Card, Empty, ErrorState, LoadingBlock, Pill } from './ui';

const TYPING_WAIT_MS = 250;

export function GiftItems({ brand, sp, update }) {
    const page = Number(sp.get('page') ?? '0');
    const typed = sp.get('q') ?? '';
    const [text, setText] = useState(typed);
    useEffect(() => {
        if (text === typed) return undefined;
        const t = setTimeout(() => update({ q: text || null, page: null }), TYPING_WAIT_MS);
        return () => clearTimeout(t);
    }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
    const q = useApi(`/shipping/gifts${qs({ brand, q: typed, page: page || undefined })}`);
    return (<>
      <div className="toolbar ship-toolbar" style={{ marginBottom: 0 }}>
        <div className="input-icon" style={{ width: 240, maxWidth: '100%' }}><Icon name="search"/>
          <input className="input sm" placeholder="Gift or tracking number" value={text} onChange={(e) => setText(e.target.value)} aria-label="Search gift and tracking numbers"/></div>
      </div>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={6}/> : !q.data.enabled ? <GiftItemsOff/> : (
        <Card flush foot={pageFoot({ page: q.data.page, total: q.data.total, size: q.data.page_size, onPage: (n) => update({ page: n ? String(n) : null }) })}>
          {q.data.gifts.length ? <GiftTable gifts={q.data.gifts}/>
              : <Empty icon="truck" title={typed ? 'No gift matches' : 'No gifts on their way'}>{typed ? 'No gift on its way holds that number.' : 'A gift shows here once Amazon has the order.'}</Empty>}
        </Card>)}
      <div className="muted xs">Gifts to creators only, never counted among customer orders. Delivered gifts leave this list and stay in Instagram &gt; Gift orders.</div>
    </>);
}

export function GiftItemsOff() {
    return <Card><Empty icon="truck" title="Gift items is switched off">Choose another filter.</Empty></Card>;
}

/* One row a gift; its parcels stand under each other, each with its own last scan. */
function GiftTable({ gifts }) {
    return (<div className="table-wrap"><table className="t compact ig-gift-t">
      <thead><tr><th>Gift</th><th>For</th><th>Creator</th><th>Items</th><th>State</th><th>Carrier, tracking and last scan</th><th>Sent</th></tr></thead>
      <tbody>{gifts.map((g) => { const [label, tone] = STATES[g.state] ?? [g.state, 'neutral']; return (<tr key={g.number}>
        <td className="mono small">{g.number}</td>
        <td><BrandTag id={g.brand}/></td>
        <td className="ig-gift-wide" data-label="Creator">{g.handle ? `${handleText(g.handle)} · round ${g.round}` : <span className="muted">Removed creator</span>}</td>
        <td className="small ig-gift-wide ig-gift-items" data-label="Items">{itemsText(g.items)}</td>
        <td className="small" data-label="State"><Pill tone={tone}>{label}</Pill>{g.reason ? <div className="muted">{g.reason}</div> : null}</td>
        <td className="small ig-gift-wide" data-label="Carrier, tracking and last scan">{g.parcels.length ? g.parcels.map((p, i) => <Parcel key={i} parcel={p}/>) : <span className="faint">Not shipped yet</span>}</td>
        <td className="small nowrap" data-label="Sent">{g.sent_at ? fmtDate(g.sent_at) : '—'}</td>
      </tr>); })}</tbody>
    </table></div>);
}

function Parcel({ parcel: p }) {
    return (<div>{p.carrier || 'Unknown carrier'}{' '}
      {!p.tracking_number ? 'No tracking number yet' : p.url ? <a className="mono" href={p.url} target="_blank" rel="noreferrer">{p.tracking_number}</a> : <span className="mono">{p.tracking_number}</span>}
      <div className="muted"><LastScan parcel={p}/></div></div>);
}

function LastScan({ parcel: p }) {
    if (p.delivered_at) return `Delivered ${fmtDate(p.delivered_at)}`;
    const status = p.status.replace(/^./, (c) => c.toUpperCase());
    if (!p.last_scan_at) return status || 'No scan yet';
    return <span title={fmtDateTime(p.last_scan_at)}>{status ? `${status}, ` : ''}last scan {timeAgo(p.last_scan_at)}</span>;
}
