'use client';
/* CRO > Cart & checkout > "Why checkouts are left" (owner, 17 Dec 2026; behind CRO_CHECKOUT_WHY;
 * docs/plans/cro-checkout-why.md). Every figure comes from /api/cro/checkout-why (modules/cro/checkout_why.py); this
 * file only lays it out, and lib/cro.js (checkoutReasons, shippingLine) holds the words.
 * Light page: nothing is asked until "Show" is pressed (1 request). Big, plain words (owner): text 15 px or more, the
 * likely reasons first, each with what to do; the full figures behind "All figures".
 * "Why payments fail" (owner, 17 Dec 2026): the ways to pay come with the card; Shopify's reasons for failed tries are a
 * second request (/api/cro/checkout-why/payments, modules/cro/payment_failures.py) only when its button is pressed,
 * because the first read of the day takes about half a minute; later opens that day answer at once. */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDay, fmtInt } from '../lib/format';
import {
    CHECKOUT_TABLES, TABLE_NAMES, VERDICT_KEY, checkoutReasons, money, payFailLines, payStoppedLine, pct, shippingLine, verdictWords, waysDays, waysShown,
} from '../lib/cro';
import { CroGate } from './cro';
import { InfoMark } from './croOverview';
import { Button, Card } from './ui';

// Owner, 17 Dec 2026: "make text clearly visible ... conjusted hai": dark text (no light grey for sentences), more line
// height, more room between and inside the boxes, and each box in separate lines: what, how many, what it means, what to do.
const T = { lead: { fontSize: 16, lineHeight: 1.6, color: 'var(--ink-2)', margin: 0 }, body: { fontSize: 15, lineHeight: 1.65, color: 'var(--ink)' },
    note: { fontSize: 15, lineHeight: 1.65, color: 'var(--ink-2)' }, h3: { fontSize: 18, fontWeight: 700, margin: '26px 0 12px' } };
const CHIP = { fontSize: 15, padding: '3px 10px' };
const LIST = { listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 16 };
const PANEL = { ...T.body, padding: '16px 18px' };
const TITLE = { fontSize: 16, fontWeight: 700, lineHeight: 1.5 };
const TODO = { ...T.body, marginTop: 10, padding: '8px 12px', borderLeft: '3px solid var(--ok)', background: 'var(--surface)', borderRadius: 6 };
const CELL = { fontSize: 15 };

const ABOUT = 'Shopify lists a checkout as left only once the shopper typed an email or phone, so this counts fewer than the '
    + 'checkout abandonment above (which counts sessions). One shopper may start more than one checkout for the same cart, and '
    + 'someone who bought later in a new checkout still shows here as left. Each product, basket size, code and card is compared '
    + 'with the rest of the store; "Likely a reason" means it is clearly worse, beyond chance. A pattern, not proof.';

/** The card: a "Show" button until opened, then the reasons. */
export function CheckoutWhy({ rq }) {
    const [open, setOpen] = useState(false);
    const q = useApi(open ? `/cro/checkout-why${qs({ brand: rq.brand, from: rq.from, to: rq.to })}` : null);
    return (<Card title={<>Why checkouts are left <InfoMark text={ABOUT}/></>}>
      <p style={T.lead}>Which products, basket sizes, codes and cards are left most, and what to do.</p>
      <div style={{ marginTop: 14 }}>
        {open ? <CroGate query={q}>{(d) => <WhyBody d={d} brand={rq.brand}/>}</CroGate>
          : <Button variant="primary" style={{ fontSize: 15, height: 38 }} onClick={() => setOpen(true)}>Show why checkouts are left</Button>}
      </div>
    </Card>);
}

function WhyBody({ d, brand }) {
    const c = d.checkouts;
    const reasons = checkoutReasons(d);
    const ship = shippingLine(d.shipping);
    const cur = d.currency || 'USD';
    const cents = (v) => money((v ?? 0) / 100, cur, 0);
    return (<div className="col" style={{ gap: 14 }}>
      <div style={T.note}>{fmtDay(d.from)} – {fmtDay(d.to)}{d.cut ? ' · the last 30 complete days' : ''} · checkouts from {fmtDay(d.recent_from)} on may still be bought</div>
      {c ? (<div className="cro-three">
        <Tile k="Checkouts left" v={fmtInt(c.left)} s={`${cents(c.left_cents)} left in checkout`}/>
        <Tile k="Bought later" v={fmtInt(c.bought_later)} s={`${cents(c.bought_later_cents)} · same checkout`}/>
        <Tile k="Left, of checkouts + orders" v={pct(d.store_share, 1)} s={`${fmtInt(c.left)} left · ${fmtInt(d.orders)} orders`}/>
      </div>) : null}
      <Missing d={d}/>
      <h3 style={T.h3}>What stands out</h3>
      {reasons.length ? (<ul style={LIST}>{reasons.map((r) => (<li key={r.key} className="cro-panel" style={PANEL}>
        <div className="row" style={{ gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <span className="lane-chip lane-event" style={CHIP}>Likely · {r.kind}</span>
          {r.cents ? <b>About {cents(r.cents)} more left than usual</b> : null}
        </div>
        <div style={{ ...TITLE, marginTop: 10, overflowWrap: 'anywhere' }}>{r.title}</div>
        <div style={{ ...T.note, marginTop: 2 }}>{r.count}</div>
        <div style={TODO}><b>What to do:</b> {r.todo}</div>
      </li>))}</ul>) : <div style={T.body}>Nothing stands out beyond chance in these days.</div>}
      {reasons.filter((r) => r.cents).length > 1 ? <div style={T.note}>The amounts overlap (one checkout can hold a product, a code and a basket size), so do not add them up.</div> : null}
      {ship ? <div style={T.body}><b>Shipping:</b> {ship}</div> : null}
      <PayWhy d={d} brand={brand}/>
      <div style={{ ...T.body, marginTop: 10 }}><b>Not explained:</b> nothing else among the products, basket sizes, codes and cards stands out. To find out
        more: a short checkout survey, or recording the checkout steps (both change the store, so they need your yes).</div>
      <details>
        <summary style={{ ...T.body, cursor: 'pointer', fontWeight: 600 }}>All figures</summary>
        <div style={{ ...T.note, marginTop: 10 }}>{VERDICT_KEY}</div>
        {CHECKOUT_TABLES.map(([part, title, nameCol, othersCol, line, failed]) => (
          <Figures key={part} title={title} line={part === 'ways' ? `${line} ${waysDays(d)}` : line} nameCol={nameCol} othersCol={othersCol} failed={failed} rows={d[part]}
            name={TABLE_NAMES[part] ?? ((x) => x)}/>))}
      </details>
    </div>);
}

/** Why payments fail: the ways to pay compared (with the card), then Shopify's reasons on a press of the button. */
function PayWhy({ d, brand }) {
    const [open, setOpen] = useState(false);
    const q = useApi(open ? `/cro/checkout-why/payments${qs({ brand })}` : null);
    const ways = waysShown(d.ways);
    return (<div>
      <h3 style={T.h3}>Why payments fail</h3>
      {ways.length ? (<>
        {/* the same 30 days as Shopify's reasons below, whatever days the page shows (owner, 18 Dec 2026) */}
        <div style={{ ...T.body, marginBottom: 10 }}>Share of payment tries that failed, by way to pay, {fmtDay(d.ways_from)} – {fmtDay(d.ways_to)}:</div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 12, marginBottom: 16 }}>
          {ways.map((w) => <Tile key={w.key} k={w.name} v={pct(w.share, 1)} s={`of ${fmtInt(w.of)} tries`}/>)}
        </div>
      </>) : null}
      {open ? <CroGate query={q} rows={3}>{(p) => <PayReasons p={p}/>}</CroGate>
        : (<div className="row" style={{ gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
          <Button style={{ fontSize: 15, height: 38 }} onClick={() => setOpen(true)}>Show the reasons Shopify gives</Button>
          <span style={T.note}>The first look each day takes about half a minute.</span>
        </div>)}
    </div>);
}

function PayReasons({ p }) {
    const lines = payFailLines(p);
    const stopped = payStoppedLine(p);
    return (<div className="col" style={{ gap: 16 }}>
      {p.missing ? null : (<div style={T.note}>
        <div>{fmtDay(p.from)} – {fmtDay(p.to)}: {fmtInt(p.orders_with_failed_try)} of {fmtInt(p.orders_read)} orders had a payment fail first, then paid.</div>
        <div>Shopify gives no reason for shoppers who left after a failed payment.</div>
      </div>)}
      {stopped ? <div style={T.note}>{stopped}</div> : null}
      {lines.length ? (<ul style={LIST}>{lines.map((l) => (<li key={l.key} className="cro-panel" style={PANEL}>
        <div className="row" style={{ gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
          <span style={TITLE}>{l.label}</span>
          {l.codes ? <InfoMark text={`Shopify's codes: ${l.codes}`}/> : null}
        </div>
        <div style={{ ...T.note, marginTop: 2 }}>{l.count}</div>
        <div style={{ marginTop: 8 }}>{l.means}</div>
        {l.todo ? <div style={TODO}><b>What to do:</b> {l.todo}</div> : null}
      </li>))}</ul>) : (stopped ? null : <div style={T.body}>No order had a failed payment in these days.</div>)}
    </div>);
}

function Tile({ k, v, s }) {
    return (<div className="cro-mini"><span className="k" style={{ fontSize: 15, color: 'var(--ink-2)' }}>{k}</span>
      <span className="v num">{v}</span><span className="s" style={{ fontSize: 15, color: 'var(--ink-2)' }}>{s}</span></div>);
}

/** What could not be read, or why only some days are shown, in the server's own plain words. */
function Missing({ d }) {
    const lines = Object.values(d.missing ?? {});
    if (!lines.length) return null;
    return <div style={T.note}>{lines.join(' ')}</div>;
}

function Figures({ title, line, nameCol, othersCol, failed, rows, name }) {
    if (!rows) return null;
    const did = failed ? 'Failed' : 'Left';
    return (<div style={{ marginTop: 16 }}>
      <div style={{ ...T.body, fontWeight: 650 }}>{title}</div>
      <div style={{ ...T.note, marginBottom: 6 }}>{line}</div>
      {rows.length ? (<div className="table-wrap"><table className="t compact sticky-first">
        <thead><tr><th style={CELL}>{nameCol}</th><th className="r" style={CELL}>{did}</th>
          <th className="r" style={CELL}>{failed ? 'Payment attempts' : 'Checkouts + orders'}</th>
          <th className="r" style={CELL}>{did} %</th><th className="r" style={CELL}>{othersCol}</th><th style={CELL}>Result</th></tr></thead>
        <tbody>{rows.map((r) => {
            const v = verdictWords(r.verdict, failed);
            return (<tr key={r.key}><td style={{ ...CELL, minWidth: 180, maxWidth: 280, overflowWrap: 'break-word' }}>{name(r.label)}</td>
              <td className="r num" style={CELL}>{fmtInt(r.went)}</td><td className="r num" style={CELL}>{fmtInt(r.of)}</td>
              <td className="r num" style={{ ...CELL, fontWeight: 650 }}>{pct(r.share, 1)}</td><td className="r num" style={CELL}>{pct(r.rest_share, 1)}</td>
              <td style={CELL}>{v.lane ? <span className={`lane-chip ${v.lane}`} style={CHIP}>{v.label}</span> : <span className="muted">{v.label}</span>}</td></tr>);
        })}</tbody>
      </table></div>) : <div style={T.note}>None in these days.</div>}
    </div>);
}
