'use client';
/* CRO Visitor journey and checkout time (owner, managers' meeting of 10 Dec 2026; docs/plans/cro-journey.md parts 3
 * and 4): landing page -> viewed a product -> cart -> checkout -> order for the whole store, per device and per busiest
 * landing page, with the average minutes to each step and an ESTIMATE of the minutes spent in checkout. GA4 gives only
 * the product step (in people, US visitors only: GA4 keeps bot visits from abroad); Shopify gives the rest (in visits), because GA4 misses about half of Shopify's
 * checkouts. Every figure comes from /api/cro/journey (modules/cro/journey.py): the last 28 days are read once a day and
 * stored, other days (owner, 25 Dec 2026) are read when picked. Under each figure stands the one of the days compared
 * with, in grey: a move is not tested for chance here, so it is never red or green. */
import { LoadGateContext, qs, useApi } from '../lib/api';
import { fmtDate, fmtDateTime, fmtInt } from '../lib/format';
import { JOURNEY_DEVICE, fromText, minutesText, rangeDays, shareText, withProduct } from '../lib/cro';
import { CroGate } from './cro';
import { InfoMark } from './croOverview';
import { Notice } from './notices';
import { Card } from './ui';

const NOW = { fontWeight: 600, color: 'var(--ink)' };
const FROM = { fontSize: 15, fontWeight: 400, color: 'var(--ink-2)' };

/** The steps of one journey row, each with its share and where it comes from. */
const STEPS = [
    { key: 'product_rate', label: 'Product view rate', source: 'GA4', help: 'Of the people in the US who started a session, the share who then viewed a product (GA4, in people; visitors from other countries are left out because GA4 counts bot visits from abroad).' },
    { key: 'cart_rate', label: 'Add to cart rate', source: 'Shopify', help: 'Sessions with an add to cart, out of all sessions (Shopify).' },
    { key: 'checkout_rate', label: 'Checkout rate', source: 'Shopify', help: 'Sessions that reached checkout, out of all sessions (Shopify).' },
    { key: 'order_rate', label: 'Conversion rate', source: 'Shopify', help: 'Sessions that completed checkout, out of all sessions (Shopify).' },
];

/** A figure's earlier value under it; nothing without one. */
function From({ now, before, text }) {
    const line = fromText(now, before, text);
    return line ? <div style={FROM}>{line}</div> : null;
}
const visitsWas = (before) => (before?.visits === null || before?.visits === undefined ? null : `was ${fmtInt(before.visits)}`);

/** CRO > Visitor journey (its own sidebar page since 11 Dec 2026; it was Landing pages > 8). `rq` is the date range and
 * comparison of the bar above (views/Cro.jsx, which opens the page afresh for other days). At most three requests: the
 * days' journey, the journey compared with, and GA4's product step of both, which can take half a minute: it does not
 * hold the page back (outside the load gate) and joins in when it comes. Only the first can stop the page; the other two failing gives a line under Updates. */
export function VisitorJourney({ rq }) {
    const compared = rq.compare !== 'none';
    const q = useApi(`/cro/journey${qs(rq)}`);
    const b = useApi(compared ? `/cro/journey${qs({ ...rq, part: 'before' })}` : null);
    return <LoadGateContext.Provider value={null}><Journey q={q} b={b} rq={rq}/></LoadGateContext.Provider>;
}

function Journey({ q, b, rq }) {
    const g = useApi(`/cro/journey/product${qs(rq)}`);
    return (<CroGate query={q}>
      {(d) => {
          const j = withProduct(d.journey, g.data?.now);
          const was = withProduct(b.data?.journey, g.data?.before);
          const failed = g.error ? 'no answer' : [g.data?.now, g.data?.before].find((x) => x && x.state !== 'ok')?.state;
          const noFigure = g.loading ? 'Reading GA4…' : 'GA4 not read';
          return (<>
            {failed ? <Notice tone="info" title="GA4's product step is not complete.">{`GA4 did not give its part for all of these days (${failed}), so some of Product view rate is not shown. Open the page again later.`}</Notice> : null}
            {b.error ? <Notice tone="info" title="Nothing to compare with.">{`Shopify did not answer for the days compared with (${b.error.message ?? 'no reply'}). Open the page again later.`}</Notice> : null}
            <Card title={<>Visitor journey <InfoMark text={`Product view rate comes from GA4 in people, US visitors only; the other steps and the times come from Shopify in sessions (GA4 misses about half of the checkouts Shopify counts). The other rates are out of all Shopify sessions. The grey line under a figure is the days compared with; a small move can be chance.${j.read_at ? ` Read ${fmtDateTime(j.read_at)}.` : ''}`}/></>}
              sub={j.period.from === rq.from && j.period.to === rq.to ? null : `${spanWords(j.period)}${was ? ` against ${spanWords(was.period)}` : ''}`}>
              {j.all.visits ? null : <p style={{ ...FROM, margin: '0 0 12px' }}>Too little data: Shopify has no sessions for these dates. Pick other days.</p>}
              <div className="vj-steps" role="list">
                <div className="vj-step" role="listitem"><span className="muted xs">Sessions (Shopify)</span><b className="num">{fmtInt(j.all.visits ?? 0)}</b>
                  {visitsWas(was?.all) ? <div style={FROM}>{visitsWas(was.all)}</div> : null}
                  <span className="muted xs">{j.all.people !== null ? `${fmtInt(j.all.people)} US people (GA4)` : noFigure}</span></div>
                {STEPS.map((s) => (<div key={s.key} className="vj-step" role="listitem" title={s.help}>
                  <span className="muted xs">{s.label} ({s.source})</span><b className="num">{shareText(j.all[s.key], 1)}</b>
                  {s.key === 'product_rate' && j.all.product_rate === null ? <span className="muted xs">{noFigure}</span> : <From now={j.all[s.key]} before={was?.all[s.key]} text={(v) => shareText(v, 1)}/>}
                </div>))}
                <div className="vj-step time" role="listitem" title="Shopify's average minutes from the start of a session to its first purchase, minus to its first checkout. The two averages are over different sessions, so this is an estimate.">
                  <span className="muted xs">In checkout (estimate)</span><b className="num">≈ {minutesText(j.all.checkout_min)}</b>
                  <From now={j.all.checkout_min} before={was?.all.checkout_min} text={minutesText}/>
                  <span className="muted xs">{minutesText(j.all.to_checkout_min)} to reach checkout</span></div>
              </div>
            </Card>
            <JourneyTable title="By device" first="Device" rows={j.devices} was={was?.devices} name={(r) => JOURNEY_DEVICE[r.name] ?? r.name}/>
            <JourneyTable title={<>Busiest landing pages <InfoMark text="On a product page the product view rate is always near 100%, so it says nothing about how good that page is."/></>} first="Landing page" rows={j.landing_pages} was={was?.landing_pages} name={(r) => r.name}
              sub="Shopify's 15 busiest"/>
          </>);
      }}
    </CroGate>);
}

/** "Nov 27, 2026 – Dec 24, 2026 · 28 days". */
function spanWords({ from, to }) {
    const n = rangeDays(from, to);
    return `${n === 1 ? fmtDate(from) : `${fmtDate(from)} – ${fmtDate(to)}`} · ${n} day${n === 1 ? '' : 's'}`;
}

function JourneyTable({ title, first, rows, was, name, sub }) {
    if (!rows.length) return null;
    const before = (r) => was?.find((x) => x.name === r.name);
    return (<Card title={title} sub={sub} flush>
      <div className="table-wrap"><table className="t compact sticky-first" style={{ fontSize: 15 }}>
        <thead><tr>
          <th>{first}</th><th className="r" title="Sessions (Shopify)">Sessions</th>
          {STEPS.map((s) => <th key={s.key} className={`r${s.key === 'checkout_rate' ? ' hide-sm' : ''}`} title={s.help}>{s.label}</th>)}
          <th className="r hide-sm" title="Shopify's average minutes from the start of a session to its first checkout">To checkout</th>
          <th className="r" title="Estimate: Shopify's average minutes to the first purchase minus to the first checkout">In checkout ≈</th>
        </tr></thead>
        <tbody>{rows.map((r) => {
            const b = before(r);
            return (<tr key={r.name}>
              <td><b>{name(r)}</b></td>
              <td className="r num" style={NOW}>{r.visits === null ? '—' : fmtInt(r.visits)}{visitsWas(b) ? <div style={FROM}>{visitsWas(b)}</div> : null}</td>
              {STEPS.map((s) => <td key={s.key} className={`r num${s.key === 'checkout_rate' ? ' hide-sm' : ''}`} style={NOW}>{shareText(r[s.key], 1)}<From now={r[s.key]} before={b?.[s.key]} text={(v) => shareText(v, 1)}/></td>)}
              <td className="r num hide-sm" style={NOW}>{minutesText(r.to_checkout_min)}<From now={r.to_checkout_min} before={b?.to_checkout_min} text={minutesText}/></td>
              <td className="r num" style={NOW}>{minutesText(r.checkout_min)}<From now={r.checkout_min} before={b?.checkout_min} text={minutesText}/></td>
            </tr>);
        })}</tbody>
      </table></div>
    </Card>);
}
