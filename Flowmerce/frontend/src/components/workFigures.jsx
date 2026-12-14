'use client';
/* The figures Creative's version briefs show the same way (owner, 10 Dec 2026): money as $ with ₹ in brackets and its
 * change against the period before, the funnel of a row's group of ads, and a "Sort by" for the cards. The funnel is
 * read only when a row is opened (one request), never when the page opens (light pages rule).
 * Errors: a funnel that cannot be read says so inside the opened row; everything else is shown from the page's answer. */
import { useApi } from '../lib/api';
import { pct1, usd } from '../lib/ads';
import { fmtInt } from '../lib/format';
import { FORMULA, funnelPath, rupees } from '../lib/workFigures';
import { Change } from './ads';
import { Skeleton } from './ui';

/** "$1,240 (₹1,09,120) +12.0%": the ₹ only when the day's rate is known, the change only when there is one. */
export function Money({ value, rate, change, good = 'up' }) {
    const inr = rupees(value, rate);
    return (<span className="num nowrap">{usd(value)}
      {inr ? <span className="muted small"> ({inr})</span> : null}
      {change === null || change === undefined ? null : <> <Change value={change} good={good}/></>}
    </span>);
}

/** The funnel of one ad set or one group of ads: people at each step, the share kept and lost, and the cost of each. */
export function RowFunnel({ brand, days, adSet, ads, title }) {
    const q = useApi(funnelPath({ brand, days, adSet, ads }));
    if (q.error) return <div className="small" style={{ color: 'var(--crit)' }}>The funnel could not be read: {q.error.message ?? 'try again in a minute'}.</div>;
    if (!q.data) return <Skeleton h={120}/>;
    const d = q.data;
    return (<div className="col" style={{ gap: 6 }}>
      <div className="small"><b>{title}</b> <span className="muted">· {d.from} to {d.to} · {fmtInt(d.ads)} {d.ads === 1 ? 'ad' : 'ads'} · {usd(d.spend)} spent</span></div>
      <div className="table-wrap"><table className="t compact">
        <thead><tr><th>Step</th><th className="r">People</th><th className="r">Kept</th><th className="r">Lost</th><th className="r" title={FORMULA.cost}>Cost each</th></tr></thead>
        <tbody>{d.steps.map((s) => (<tr key={s.key}>
          <td>{s.label}</td><td className="r">{fmtInt(s.people)}</td>
          <td className="r">{pct1(s.kept_pct)}</td>
          <td className="r" style={{ color: (s.lost_pct ?? 0) >= 50 ? 'var(--crit)' : undefined }}>{pct1(s.lost_pct)}</td>
          <td className="r" title={FORMULA.cost}>{usd(s.cost_each, 2)}</td>
        </tr>))}</tbody>
      </table></div>
      {d.note ? <div className="muted small">{d.note}</div> : null}
    </div>);
}

/** "Sort by" for a list of cards, which has no column heads to click. `options` are { key, label }. */
export function SortBy({ id, value, onChange, options }) {
    return (<label className="row small nowrap" style={{ gap: 6 }} htmlFor={id}>Sort by
      <select id={id} className="select sm" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
      </select>
    </label>);
}
