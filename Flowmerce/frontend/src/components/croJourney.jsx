'use client';
/* CRO Visitor journey and checkout time (owner, managers' meeting of 10 Dec 2026; docs/plans/cro-journey.md parts 3
 * and 4): landing page -> viewed a product -> cart -> checkout -> order for the whole store, per device and per busiest
 * landing page, with the average minutes to each step and an ESTIMATE of the minutes spent in checkout. GA4 gives only
 * the product step (in people, US visitors only: GA4 keeps bot visits from abroad); Shopify gives the rest (in visits), because GA4 misses about half of Shopify's
 * checkouts. Every figure comes from /api/cro/journey (modules/cro/journey.py), read once a day and stored. */
import { qs, useApi } from '../lib/api';
import { fmtDate, fmtDateTime, fmtInt } from '../lib/format';
import { JOURNEY_DEVICE, minutesText, shareText } from '../lib/cro';
import { CroEmpty, CroGate } from './cro';
import { InfoMark } from './croOverview';
import { Notice } from './notices';
import { Card } from './ui';

const NOTE_TITLE = { journey: 'Visitor journey not shown.', ga4: 'The product step is missing.' };

/** The steps of one journey row, each with its share and where it comes from. */
const STEPS = [
    { key: 'product_rate', label: 'Product view rate', source: 'GA4', help: 'Of the people in the US who started a session, the share who then viewed a product (GA4, in people; visitors from other countries are left out because GA4 counts bot visits from abroad).' },
    { key: 'cart_rate', label: 'Add to cart rate', source: 'Shopify', help: 'Sessions with an add to cart, out of all sessions (Shopify).' },
    { key: 'checkout_rate', label: 'Checkout rate', source: 'Shopify', help: 'Sessions that reached checkout, out of all sessions (Shopify).' },
    { key: 'order_rate', label: 'Conversion rate', source: 'Shopify', help: 'Sessions that completed checkout, out of all sessions (Shopify).' },
];

/** CRO > Visitor journey (its own sidebar page since 11 Dec 2026; it was Landing pages > 8): one request, when opened. */
export function VisitorJourney({ brand }) {
    const q = useApi(`/cro/journey${qs({ brand })}`);
    return (<CroGate query={q}>
      {(d) => {
          const j = d.journey;
          return (<>
            {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
            {j ? (<>
              <Card title={<>Visitor journey <InfoMark text={`Product view rate comes from GA4 in people, US visitors only; the other steps and the times come from Shopify in sessions (GA4 misses about half of the checkouts Shopify counts). The other rates are out of all Shopify sessions.${j.read_at ? ` Read ${fmtDateTime(j.read_at)}.` : ''}`}/></>} sub={`${fmtDate(j.period.from)} – ${fmtDate(j.period.to)} · 28 complete days`}>
                <div className="vj-steps" role="list">
                  <div className="vj-step" role="listitem"><span className="muted xs">Sessions (Shopify)</span><b className="num">{fmtInt(j.all.visits ?? 0)}</b>
                    <span className="muted xs">{j.all.people !== null ? `${fmtInt(j.all.people)} US people (GA4)` : 'GA4 not read'}</span></div>
                  {STEPS.map((s) => (<div key={s.key} className="vj-step" role="listitem" title={s.help}>
                    <span className="muted xs">{s.label} ({s.source})</span><b className="num">{shareText(j.all[s.key], 1)}</b>
                  </div>))}
                  <div className="vj-step time" role="listitem" title="Shopify's average minutes from the start of a session to its first purchase, minus to its first checkout. The two averages are over different sessions, so this is an estimate.">
                    <span className="muted xs">In checkout (estimate)</span><b className="num">≈ {minutesText(j.all.checkout_min)}</b>
                    <span className="muted xs">{minutesText(j.all.to_checkout_min)} to reach checkout</span></div>
                </div>
              </Card>
              <JourneyTable title="By device" first="Device" rows={j.devices} name={(r) => JOURNEY_DEVICE[r.name] ?? r.name}/>
              <JourneyTable title="Busiest landing pages" first="Landing page" rows={j.landing_pages} name={(r) => r.name}
                sub="Shopify's 15 busiest · a product page's product view rate is near 100%"/>
            </>) : <CroEmpty icon="inbox" title="No visitor journey yet">Read once a day. The reason is under Updates.</CroEmpty>}
          </>);
      }}
    </CroGate>);
}

function JourneyTable({ title, first, rows, name, sub }) {
    if (!rows.length) return null;
    return (<Card title={title} sub={sub} flush>
      <div className="table-wrap"><table className="t compact sticky-first">
        <thead><tr>
          <th>{first}</th><th className="r" title="Sessions (Shopify)">Sessions</th>
          {STEPS.map((s) => <th key={s.key} className={`r${s.key === 'checkout_rate' ? ' hide-sm' : ''}`} title={s.help}>{s.label}</th>)}
          <th className="r hide-sm" title="Shopify's average minutes from the start of a session to its first checkout">To checkout</th>
          <th className="r" title="Estimate: Shopify's average minutes to the first purchase minus to the first checkout">In checkout ≈</th>
        </tr></thead>
        <tbody>{rows.map((r) => (<tr key={r.name}>
          <td><b>{name(r)}</b></td>
          <td className="r num">{r.visits === null ? '—' : fmtInt(r.visits)}</td>
          {STEPS.map((s) => <td key={s.key} className={`r num${s.key === 'checkout_rate' ? ' hide-sm' : ''}`}>{shareText(r[s.key], 1)}</td>)}
          <td className="r num hide-sm">{minutesText(r.to_checkout_min)}</td>
          <td className="r num">{minutesText(r.checkout_min)}</td>
        </tr>))}</tbody>
      </table></div>
    </Card>);
}
