'use client';
/* CRO Overview > Monthly goal: this week's and this month's pace against the goal, weighted by how sales usually fall
 * (managers' request, 10 Dec 2026; behind CRO_GOAL_PACE). Every figure comes from /api/cro/goal-pace
 * (modules/cro/goal_pace.py); this file only lays it out. */
import { fmtDay } from '../lib/format';
import { money } from '../lib/cro';
import { InfoMark } from './croOverview';

const METHOD = {
    last_year: 'Each day’s share of the goal follows the same days a year ago (same weekday, 52 weeks back).',
    weekdays: 'Each day’s share of the goal follows how each weekday usually sold over the last 12 weeks; a year ago there were too few sales to follow.',
    even: 'Too little sales history to weight the days, so the goal is spread evenly over the month.',
};

/** The month line under the bar, from the pace: sales through yesterday against the usual target so far. */
export function monthPaceText(m) {
    if (m.state === 'not_started') return `First day of the month: compared from tomorrow. Target ${money(m.target, 'USD', 0)}.`;
    return `${money(m.sales_so_far, 'USD', 0)} through yesterday against ${money(m.target_so_far, 'USD', 0)} usual · ${stateText(m)}`;
}

/** This week and the projected month end as two tiles, today's sales so far (not yet in the pace), and how the days
 * were weighted. `todaySales` is the Overview's own today figure (orders so far), shown apart, never added. */
export function PaceRows({ p, todaySales }) {
    const w = p.week;
    return (<div className="goal-pace-rows">
      <div className="goal-tile">
        <div className="muted xs">This week · {fmtDay(w.from)} – {fmtDay(w.to)}</div>
        <div className="strong">{w.state === 'not_started' ? 'Starts today' : stateText(w)}</div>
        <div className="muted xs">{w.state === 'not_started' ? `Target ${money(w.target, 'USD', 0)}` : `${money(w.sales_so_far, 'USD', 0)} of ${money(w.target_so_far, 'USD', 0)} by yesterday · week target ${money(w.target, 'USD', 0)}`}</div>
      </div>
      <div className="goal-tile">
        <div className="muted xs">Projected month end <InfoMark text={`Sales so far ÷ the share of the month that usually sells by now. ${METHOD[p.method]} Compared through yesterday, so the pace does not jump at midnight.`}/></div>
        <div className="strong">{p.projected_month_end === null ? 'Too early to tell' : money(p.projected_month_end, 'USD', 0)}</div>
        {p.projected_month_end === null ? <div className="muted xs">{`Shown once ${p.min_share_for_projection}% of the month's usual sales have passed`}</div> : null}
      </div>
      {todaySales !== null ? <div className="muted xs goal-method"><b>Today so far: {money(todaySales, 'USD', 0)}</b> · counts from tomorrow</div> : null}
    </div>);
}

function stateText(x) {
    return x.state === 'on_pace' ? `On pace (${money(x.gap, 'USD', 0)} ahead)` : `Behind by ${money(x.gap, 'USD', 0)}`;
}
