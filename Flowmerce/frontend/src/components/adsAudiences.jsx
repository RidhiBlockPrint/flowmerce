'use client';
/* Ads > Audiences (team feedback, 12 Dec 2026, point 5; owner approved the same day): for one product line at a time,
 * who buys it (Meta's 30-day split by age and gender, and by platform, placement and device), the groups that need
 * attention (spent enough and sold nothing, or far below the line), the US states its buyers live in (Shopify's sales
 * report: items and sales only, no customer detail) and winning ads of a related line to remake for it, each tested
 * against the line's own best running ad. Suggestions only: Flowmerce changes nothing in Meta. One request when the
 * page opens (/api/ads/audiences); a part the server could not read is listed under Updates.
 * "All products" (point 6, same day; called "Whole account" until 18 Dec) judges every campaign together by device
 * (tablets together), placement, the full combination and age and gender; its flagged device, placement and age rows
 * are also cards on Ads > Today.
 * Clearer page (owner, 18 Dec 2026): four answers first, age and gender as a grid of women and men by age, the other
 * lists as tables with a Purchase ROAS bar, two columns with no gap. The server picks the answers and every colour
 * ("tone"); this page only paints them. */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { FEW_SALES, fewSales, usd, x2 } from '../lib/ads';
import { fmtDate, fmtInt } from '../lib/format';
import { AdsGate } from './ads';
import { Card, Pill } from './ui';
import { Notice } from './notices';

const FLAG = { no_sale: { tone: 'crit', label: 'No sales' }, weak: { tone: 'warn', label: 'Low ROAS' } };
const ALL = 'account'; // the picker's first choice: every campaign together
// What each colour means, for the legend under the age and gender grid, against the list's own Purchase ROAS.
const tones = (roas, weakPct) => [['above', `Purchase ROAS ${x2(roas)} or more`], ['below', `Under ${x2(roas)}`], ['weak', `Under ${weakPct}% of it`], ['no_sale', 'No sales'], ['unjudged', 'Too little spend to judge']];
const PURCHASES_TIP = 'Purchases as Meta counts them (its own estimate), not store orders.';
const LUCK_TIP = `Fewer than ${FEW_SALES} sales: this ROAS could be luck. Wait for more sales before acting on it.`;
// Each list splits the same sales another way (owner, 18 Dec 2026), so lists never add up across each other.
const SAME_SALES = 'Each list splits the same Meta sales another way: add up within one list, never across lists.';

export function AdsAudiencesTab({ brand }) {
    const q = useApi(`/ads/audiences${qs({ brand })}`);
    const [pick, setPick] = useState(null);
    return (<AdsGate query={q}>
      {(d) => {
          // All products first once Meta's figures are in; before that, the first product line (its states and remakes).
          const line = d.lines.find((l) => l.key === pick) ?? (pick === null && !d.account.who.length ? d.lines[0] : undefined);
          return (<>
            {d.notes.map((n) => <Notice key={n} tone="warn" title="Part of Audiences is not shown yet.">{n}</Notice>)}
            <div className="aud-top">
              <Picker value={line ? line.key : ALL} lines={d.lines} onPick={setPick}/>
              <span className="muted small">{fmtDate(d.window.from)} to {fmtDate(d.window.to)} (30 days)</span>
              <HowFlagged d={d}/>
            </div>
            {line ? <LineView line={line} weakPct={d.rule.weak_pct}/> : <AllProductsView account={d.account} weakPct={d.rule.weak_pct}/>}
          </>);
      }}
    </AdsGate>);
}

function Picker({ value, lines, onPick }) {
    return (<label className="row small" style={{ gap: 6 }}>
      <span className="muted nowrap">Showing</span>
      <select className="select" value={value} onChange={(e) => onPick(e.target.value)}>
        <option value={ALL}>All products</option>
        {lines.map((l) => <option key={l.key} value={l.key}>{l.label}</option>)}
      </select>
    </label>);
}

function HowFlagged({ d }) {
    return (<details className="aud-how small">
      <summary>How a group is flagged</summary>
      <p>
        A group (an age, a placement, a device) is judged once it has spent {x2(d.rule.spend_x)}× the product&apos;s cost per
        purchase (on All products: the cost per purchase of all ads), and flagged when it sold nothing or its Purchase ROAS is under
        {' '}{d.rule.weak_pct}% of the product&apos;s. Purchase ROAS, purchases and the age, gender and placement split are Meta&apos;s own
        estimates; Meta gives none by state, so states come from the store&apos;s orders (the store&apos;s own days).
        {d.no_line_spend ? ` ${usd(d.no_line_spend)} of Meta spend is in campaigns whose name names no product, so it is in no product here.` : ''}
      </p>
    </details>);
}

function AllProductsView({ account, weakPct }) {
    if (!account.who.length) return <Card><div className="muted small">No Meta figures for these days yet.</div></Card>;
    const by = Object.fromEntries(account.who.map((v) => [v.split, v]));
    return (<>
      <Answers cards={account.highlights}/>
      <div className="muted xs">{SAME_SALES}</div>
      {/* Two columns that each keep their own height (owner, 18 Dec 2026): no card stretches to match its neighbour. */}
      <div className="aud-cols">
        <div className="aud-col">
          {by.age_gender ? <AgeGridCard view={by.age_gender} against="all products" weakPct={weakPct}/> : <NoFigures title="Who buys: age and gender"/>}
          {by.placement ? <ListCard view={by.placement}/> : <NoFigures title="Where ads show, by device"/>}
        </div>
        <div className="aud-col">
          {by.position ? <ListCard view={by.position}/> : null}
          {by.device ? <ListCard view={by.device}/> : null}
          <AttentionCard rows={account.look_at} against="all products" weakPct={weakPct} waste={account.highlights.find((h) => h.key === 'waste')}/>
        </div>
      </div>
    </>);
}

function LineView({ line, weakPct }) {
    const by = Object.fromEntries(line.who.map((v) => [v.split, v]));
    const against = line.label.toLowerCase();
    return (<>
      {line.who.length ? <><Answers cards={line.highlights}/><div className="muted xs">{SAME_SALES}</div></> : null}
      <div className="aud-cols">
        <div className="aud-col">
          {by.age_gender ? <AgeGridCard view={by.age_gender} against={against} weakPct={weakPct}/> : <NoFigures title="Who buys: age and gender"/>}
          {by.placement ? <ListCard view={by.placement}/> : <NoFigures title="Where ads show, by device"/>}
        </div>
        <div className="aud-col">
          <AttentionCard rows={line.look_at} against={against} weakPct={weakPct} waste={line.highlights.find((h) => h.key === 'waste')}/>
          <StatesCard states={line.states}/>
        </div>
      </div>
      <RemakeCard line={line}/>
    </>);
}

/* ------------------------------------------------------------------ the four answers */
const ANSWER_TIP = {
    best_age: 'The highest Purchase ROAS among age groups that have spent enough to judge and are not flagged.',
    best_placement: 'The highest Purchase ROAS among placements that have spent enough to judge and are not flagged.',
    best_device: 'The highest Purchase ROAS among devices that have spent enough to judge and are not flagged.',
    waste: 'The flagged group with the most spend; a group with no sales comes before a low Purchase ROAS.',
    top_state: 'The US state that bought the most of this product (store orders).',
};
const NO_ANSWER = { waste: 'Nothing to fix', top_state: 'No store sales yet', all_flagged: 'Every group is flagged', unjudged: 'Not enough spend to judge', no_sales: 'No sales at all' };

function Answers({ cards }) {
    return (<div className="aud-answers">
      {cards.map((c) => (<div key={c.key} className="card aud-answer" title={ANSWER_TIP[c.key]}>
        <div className="aud-answer-k">{c.title}</div>
        {c.name ? <b>{c.name}</b> : <b className="muted">{NO_ANSWER[c.reason ?? c.key]}</b>}
        {c.name ? <AnswerLine card={c}/> : c.reason === 'no_sales' ? <span className="small aud-t-crit">{usd(c.spend)} spent in these days</span> : null}
      </div>))}
    </div>);
}

function AnswerLine({ card: c }) {
    if (c.key === 'waste') {
        return <span className={`small ${c.kind === 'no_sale' ? 'aud-t-crit' : 'aud-t-warn'}`}>{usd(c.spend)} spent, {c.kind === 'no_sale' ? 'no sales' : `Purchase ROAS ${x2(c.roas)}`}</span>;
    }
    if (c.key === 'top_state') return <span className="small muted">{c.share_pct}% of items sold · {usd(c.sales)}</span>;
    return <span className="small aud-t-ok">Purchase ROAS {x2(c.roas)} · {c.share_pct}% of amount spent</span>;
}

/* ------------------------------------------------------------------ age and gender as a grid */
function AgeGridCard({ view: v, against, weakPct }) {
    return (<Card title={v.label} sub={`${totals(v)} · each box is coloured against ${against}`}
      foot={<div className="aud-legend">{tones(v.roas, weakPct).map(([t, label]) => <span key={t}><i className={`aud-sw aud-${t}`}/>{label}</span>)}</div>}>
      <div className="aud-heat">
        <span/><span className="aud-heat-h">Women</span><span className="aud-heat-h">Men</span>
        {v.grid.rows.map((row) => (<AgeRow key={row.age} row={row}/>))}
      </div>
      {v.grid.other_share_pct ? <div className="muted small" style={{ marginTop: 8 }}>Age or gender Meta could not tell: {v.grid.other_share_pct}% of amount spent.</div> : null}
    </Card>);
}

function AgeRow({ row }) {
    return (<>
      <span className="aud-heat-age">{row.age}</span>
      {row.cells.map((c, i) => (c
          ? <div key={i} className={`aud-cell aud-${c.tone}`} title={`${usd(c.spend)} spent`}>
              <b>{x2(c.roas)}</b><span>{c.share_pct}% of amount spent · {fmtInt(c.purchases)} purchases{fewSales(c.purchases) ? <em title={LUCK_TIP}> · few sales</em> : null}</span>
            </div>
          : <div key={i} className="aud-cell aud-none">No spend</div>))}
    </>);
}

/* ------------------------------------------------------------------ the other lists */
function ListCard({ view: v }) {
    const top = Math.max(...v.segments.map((s) => s.roas), v.roas, 0.01);
    return (<Card flush title={v.label} sub={`${totals(v)}${v.more ? ` · ${v.more} smaller not listed` : ''}`}>
      <div className="table-wrap"><table className="t compact aud-list">
        <thead><tr><th>{v.segment_word}</th><th className="r">% of amount spent</th><th className="r hide-sm" title={PURCHASES_TIP}>Purchases</th><th>Purchase ROAS</th></tr></thead>
        <tbody>{v.segments.map((s) => (<tr key={s.segment}>
          <td>{s.label} {s.flag ? <Pill tone={FLAG[s.flag.kind].tone}>{FLAG[s.flag.kind].label}</Pill> : null}
            {fewSales(s.purchases) ? <span className="muted xs" title={LUCK_TIP}> few sales</span> : null}</td>
          <td className="r">{s.share_pct}%</td><td className="r hide-sm">{fmtInt(s.purchases)}</td>
          <td><RoasBar roas={s.roas} tone={s.tone} top={top}/></td>
        </tr>))}</tbody>
      </table></div>
    </Card>);
}

function RoasBar({ roas, tone, top }) {
    return (<span className="aud-rbar">
      <span className="aud-rbar-track"><i className={`aud-${tone}`} style={{ width: `${Math.min(100, (100 * roas) / top)}%` }}/></span>
      <b className={`aud-t-${tone}`}>{x2(roas)}</b>
    </span>);
}

/** `waste` is the Biggest waste answer: with nothing flagged, its reason says whether that is good news or no group
 * could be judged (no sales at all, or too little spend). */
function AttentionCard({ rows, against, weakPct, waste }) {
    const [open, setOpen] = useState(null);
    return (<Card flush title="Needs attention" sub={`Spent enough to judge and sold nothing, or far below ${against}. Biggest spend first; tap a row for what to do.`}>
      {rows.length ? <div className="table-wrap"><table className="t compact aud-att">
        <thead><tr><th>Group</th><th className="r">Amount spent</th><th className="r">Purchase ROAS</th><th className="hide-sm">Why it&apos;s flagged</th></tr></thead>
        <tbody>{rows.map((s) => {
            const id = `${s.split}:${s.segment}`;
            return (<AttentionRow key={id} row={s} open={open === id} onToggle={() => setOpen(open === id ? null : id)}/>);
        })}</tbody>
      </table></div> : <div className="muted small" style={{ padding: '12px 16px' }}>{waste?.reason === 'no_sales'
          ? `No group can be judged: ${usd(waste.spend)} was spent on ${against} with no sales at all, so look at the ads and the product page first.`
          : waste?.reason === 'unjudged' ? 'No group has spent enough to judge yet.'
          : `Nothing to fix: every group that has spent enough has a Purchase ROAS of at least ${weakPct}% of ${against}'s.`}</div>}
    </Card>);
}

function AttentionRow({ row: s, open, onToggle }) {
    return (<>
      <tr className="aud-click" title={s.flag.do} onClick={onToggle} aria-expanded={open}>
        <td className="title-cell"><span className="ttl"><Pill tone={FLAG[s.flag.kind].tone}>{FLAG[s.flag.kind].label}</Pill> {s.label}</span><span className="sub">{s.split_label}</span><span className="sub aud-why-sm">{s.flag.why}</span></td>
        <td className="r">{usd(s.spend)}</td>
        <td className={`r aud-t-${s.flag.kind}`}>{x2(s.roas)}</td>
        <td className="small hide-sm" style={{ minWidth: 150 }}>{s.flag.why}</td>
      </tr>
      {open ? <tr className="aud-do"><td colSpan={4} className="small"><b>What to do:</b> {s.flag.do}</td></tr> : null}
    </>);
}

function StatesCard({ states }) {
    return (<Card flush title="Where buyers live (US states)" sub="Items sold of this product by state (store orders).">
      {states.length ? <div className="table-wrap"><table className="t compact">
        <thead><tr><th>State</th><th className="r">Items sold</th><th className="r">% of items</th><th className="r">Sales</th></tr></thead>
        <tbody>{states.map((s) => (<tr key={s.state}>
          <td>{s.state}</td><td className="r">{fmtInt(s.items)}</td><td className="r">{s.share_pct}%</td><td className="r">{usd(s.sales)}</td>
        </tr>))}</tbody>
      </table></div> : <div className="muted small" style={{ padding: '12px 16px' }}>No store sales of this product in these days.</div>}
    </Card>);
}

function RemakeCard({ line }) {
    const r = line.remake;
    const from = r.related.map((x) => x.label).join(', ');
    return (<Card flush title={`Winning ads to remake for ${line.label}`}
      sub={from ? `Proven ads of ${from} not yet shown in this product's campaigns. Keep the hook, scene and format; show this product.` : 'This product stands alone: no related product to borrow winners from.'}>
      {r.winners.length ? <ol className="small" style={{ margin: 0, padding: '10px 16px 10px 32px' }}>
        {r.winners.map((w) => <li key={w.id} style={{ overflowWrap: 'anywhere' }}><b>{w.name}</b> <span className="muted">({w.line}: Purchase ROAS {x2(w.roas)}, {fmtInt(w.purchases)} purchases on {usd(w.spend)})</span></li>)}
      </ol> : <div className="muted small" style={{ padding: '12px 16px' }}>{from ? 'No proven ad of a related product to remake yet.' : 'Nothing to remake.'}</div>}
      {r.winners.length ? <div className="small" style={{ padding: '0 16px 12px', overflowWrap: 'anywhere' }}>
        {r.control ? <>Test each remake in its own ad set against <b>{r.control.name}</b> (Purchase ROAS {x2(r.control.roas)}) and judge it by the test rule on Rules.</>
            : <>This product has no running ad with enough purchases to compare with: judge each remake by the test rule on Rules.</>}
      </div> : null}
    </Card>);
}

function NoFigures({ title }) {
    return <Card title={title}><div className="muted small">No Meta figures for this yet.</div></Card>;
}

const totals = (v) => `${usd(v.spend)} spent · ${fmtInt(v.purchases)} purchases · Purchase ROAS ${x2(v.roas)}`;
