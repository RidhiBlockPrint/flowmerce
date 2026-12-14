'use client';
/* Ads > Audiences (team feedback, 12 Dec 2026, point 5; owner approved the same day): for one product line at a time,
 * who buys it (Meta's 30-day split by age and gender, and by platform, placement and device), the segments worth a
 * look (spent enough and sold nothing, or far below the line), the US states its buyers live in (Shopify's sales
 * report: items and sales only, no customer detail) and winning ads of a related line to remake for it, each tested
 * against the line's own best running ad. Suggestions only: Flowmerce changes nothing in Meta. One request when the
 * page opens (/api/ads/audiences); a part the server could not read is listed under Updates.
 * "Whole account" (point 6, same day) judges every campaign together by device (tablets together), placement, the full
 * combination and age and gender; its flagged device, placement and age rows are also cards on Ads > Today. */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { usd, x2 } from '../lib/ads';
import { fmtDate, fmtInt } from '../lib/format';
import { AdsGate } from './ads';
import { Card, Pill } from './ui';
import { Notice } from './notices';

const FLAG = { no_sale: { tone: 'crit', label: 'No sale' }, weak: { tone: 'warn', label: 'Low ROAS' } };
const ACCOUNT = 'account'; // the picker's first choice: every campaign together

export function AdsAudiencesTab({ brand }) {
    const q = useApi(`/ads/audiences${qs({ brand })}`);
    const [pick, setPick] = useState(null);
    return (<AdsGate query={q}>
      {(d) => {
          // Whole account first once Meta's figures are in; before that, the first product line (its states and remakes).
          const line = d.lines.find((l) => l.key === pick) ?? (pick === null && !d.account.who.length ? d.lines[0] : undefined);
          return (<>
            {d.notes.map((n) => <Notice key={n} tone="warn" title="Part of Audiences is not shown yet.">{n}</Notice>)}
            <div className="callout"><span className="small">
              <b>Who buys each product, where they live, and which winning ads to remake for it.</b>{' '}
              {fmtDate(d.window.from)} to {fmtDate(d.window.to)}. A segment is judged once it has spent {x2(d.rule.spend_x)}× the
              line&apos;s cost per purchase, and flagged when it sold nothing or its ROAS is under {d.rule.weak_pct}% of the line&apos;s (on Whole account: the account&apos;s).
              Meta&apos;s age, gender and placement figures are its own estimates; it gives none by state, so states come from the store&apos;s orders (the store&apos;s own days).
              {d.no_line_spend ? ` ${usd(d.no_line_spend)} of Meta spend is in campaigns whose name names no product, so it is in no line here.` : ''}
            </span></div>
            <Picker value={line ? line.key : ACCOUNT} lines={d.lines} onPick={setPick}/>
            {line ? <LineView line={line}/> : <AccountView account={d.account}/>}
          </>);
      }}
    </AdsGate>);
}

function Picker({ value, lines, onPick }) {
    return (<label className="row small" style={{ gap: 6 }}>
      <span className="muted nowrap">Product</span>
      <select className="select sm" value={value} onChange={(e) => onPick(e.target.value)}>
        <option value={ACCOUNT}>Whole account</option>
        {lines.map((l) => <option key={l.key} value={l.key}>{l.label}</option>)}
      </select>
    </label>);
}

function AccountView({ account }) {
    if (!account.who.length) return <Card><div className="muted small">No Meta figures for the account yet.</div></Card>;
    return (<>
      {account.look_at.length ? <Card flush title="To look at" sub="Spent enough to judge and sells nothing, or far below the whole account. Device, placement and age rows are also on Today.">
        <LookAt rows={account.look_at}/>
      </Card> : null}
      {/* Up to four lists in two columns; an odd last list takes the whole row (no empty space). */}
      <div className="grid cols-2">
        {account.who.map((v, i) => (account.who.length % 2 && i === account.who.length - 1
          ? <div key={v.split} style={{ gridColumn: '1 / -1', display: 'grid' }}><SplitCard view={v}/></div>
          : <SplitCard key={v.split} view={v}/>))}
      </div>
    </>);
}

function LineView({ line }) {
    // Two columns with no hole (owner rule: no empty space): an odd last card takes the whole row.
    const odd = (Math.max(line.who.length, 1) + 2) % 2 === 1;
    return (<>
      {line.look_at.length ? <Card flush title="To look at" sub="Spent enough to judge and sells nothing, or far below the rest of the line.">
        <LookAt rows={line.look_at}/>
      </Card> : null}
      <div className="grid cols-2">
        {line.who.map((v) => <SplitCard key={v.split} view={v}/>)}
        {line.who.length ? null : <Card title="Who buys"><div className="muted small">No Meta figures for this line yet.</div></Card>}
        <StatesCard states={line.states}/>
        {odd ? <div style={{ gridColumn: '1 / -1', display: 'grid' }}><RemakeCard line={line}/></div> : <RemakeCard line={line}/>}
      </div>
    </>);
}

function LookAt({ rows }) {
    return (<div className="table-wrap"><table className="t compact">
      <thead><tr><th>Segment</th><th className="r">Spend</th><th className="r">Purchases</th><th className="r">ROAS</th><th>Why</th><th className="hide-sm">What to do</th></tr></thead>
      <tbody>{rows.map((s) => (<tr key={`${s.split}:${s.segment}`}>
        <td className="title-cell"><span className="ttl"><Pill tone={FLAG[s.flag.kind].tone}>{FLAG[s.flag.kind].label}</Pill> {s.label}</span><span className="sub">{s.split_label}</span></td>
        <td className="r">{usd(s.spend)}</td><td className="r">{fmtInt(s.purchases)}</td><td className="r">{x2(s.roas)}</td>
        <td className="small" style={{ minWidth: 200 }}>{s.flag.why}</td>
        <td className="small muted hide-sm" style={{ minWidth: 200 }}>{s.flag.do}</td>
      </tr>))}</tbody>
    </table></div>);
}

function SplitCard({ view: v }) {
    return (<Card flush title={v.label} sub={`${usd(v.spend)} spent · ${fmtInt(v.purchases)} purchases · ROAS ${x2(v.roas)}${v.more ? ` · ${v.more} smaller not listed` : ''}`}>
      <div className="table-wrap"><table className="t compact">
        <thead><tr><th>Segment</th><th className="r">Share of spend</th><th className="r">Purchases</th><th className="r">ROAS</th></tr></thead>
        <tbody>{v.segments.map((s) => (<tr key={s.segment}>
          <td>{s.label} {s.flag ? <Pill tone={FLAG[s.flag.kind].tone}>{FLAG[s.flag.kind].label}</Pill> : null}</td>
          <td className="r">{s.share_pct}%</td><td className="r">{fmtInt(s.purchases)}</td><td className="r">{x2(s.roas)}</td>
        </tr>))}</tbody>
      </table></div>
    </Card>);
}

function StatesCard({ states }) {
    return (<Card flush title="Where buyers live" sub="US states by items sold of this product (store orders).">
      {states.length ? <div className="table-wrap"><table className="t compact">
        <thead><tr><th>State</th><th className="r">Items</th><th className="r">Share</th><th className="r">Sales</th></tr></thead>
        <tbody>{states.map((s) => (<tr key={s.state}>
          <td>{s.state}</td><td className="r">{fmtInt(s.items)}</td><td className="r">{s.share_pct}%</td><td className="r">{usd(s.sales)}</td>
        </tr>))}</tbody>
      </table></div> : <div className="muted small" style={{ padding: '12px 16px' }}>No store sales of this product in these days.</div>}
    </Card>);
}

function RemakeCard({ line }) {
    const r = line.remake;
    const from = r.related.map((x) => x.label).join(', ');
    return (<Card flush title={`Remake for ${line.label.toLowerCase()}`}
      sub={from ? `Proven ads of ${from} not yet shown in this line's campaigns. Keep the hook, scene and format; show this product.` : 'This product stands alone: no related line to borrow winners from.'}>
      {r.winners.length ? <ol className="small" style={{ margin: 0, padding: '10px 16px 10px 32px' }}>
        {r.winners.map((w) => <li key={w.id} style={{ overflowWrap: 'anywhere' }}><b>{w.name}</b> <span className="muted">({w.line}: ROAS {x2(w.roas)}, {fmtInt(w.purchases)} purchases on {usd(w.spend)})</span></li>)}
      </ol> : <div className="muted small" style={{ padding: '12px 16px' }}>{from ? 'No proven ad of a related line to remake yet.' : 'Nothing to remake.'}</div>}
      {r.winners.length ? <div className="small" style={{ padding: '0 16px 12px', overflowWrap: 'anywhere' }}>
        {r.control ? <>Test each remake in its own ad set against <b>{r.control.name}</b> (ROAS {x2(r.control.roas)}) and judge it by the test rule on Rules.</>
            : <>This line has no running ad with enough purchases to compare with: judge each remake by the test rule on Rules.</>}
      </div> : null}
    </Card>);
}
