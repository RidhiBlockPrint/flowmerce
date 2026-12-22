'use client';
/* The Ads Overview (views/Ads.jsx) for the directors, heads of department and managers (owner, 2026-11-24; reworked
 * 17 Dec 2026: "the plan half the height, Meta and Google compared separately"). In the CRO Overview's visual language
 * (serif card titles, big figures, coloured change chips, the strip):
 *   1. Today's plan in one band: the spend call in plain words, a slim meter that shows why, the top 3 to-dos.
 *   2. Four headline figures: store sales, ad spend, blended ROAS and the daily goal (editable in place).
 *   3. Meta against Google in one table (inspired by Northbeam's breakdown table), a store total row, and up to three
 *      plain lines on what it means (written by the server's rules, no AI).
 *   4. The day tiles and the spend / ROAS charts by platform.
 * Every figure comes from /api/ads/...; definitions live in tooltips instead of lines under each number. Errors: the
 * page's one request fails loudly through AdsGate; saving the goal reports through a toast. */
import { useState } from 'react';
import { Sparkline } from './charts';
import { Icon } from './Icon';
import { CountUp } from './motion';
import { Button, Pill, Skeleton } from './ui';
import { ExplainedError } from './cro';
import { PeriodTiles, UnitSwitch, changeText, periodName } from './croOverview';
import { PlatformTag, Ratio } from './ads';
import { conversionBand, conversionScale, groupStrip, stripReady } from '../lib/cro';
import { GATE, PLATFORM_LABEL, TODAY_TONES, changeOf, pct1, ratioTone, usd, withoutToday, x2 } from '../lib/ads';
import { fmtDate, fmtDay, fmtInt } from '../lib/format';

const WEEKDAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const weekday = (iso) => WEEKDAY[new Date(`${iso}T00:00:00Z`).getUTCDay()];

/** A change against the comparison as a coloured chip: green when it moved the good way, red otherwise, grey for a
 *  figure that is neither good nor bad (spend). */
export function ChangeChip({ value, good = 'up' }) {
    if (value === null || value === undefined) return null;
    const flat = Math.abs(value) < 0.05;
    const tone = flat || good === 'none' ? 'flat' : (value > 0) === (good === 'up') ? 'good' : 'bad';
    return (<span className={`ads-chg ${tone}`}>
      {flat ? null : <Icon name={value > 0 ? 'arrowUp' : 'arrowDown'} size="sm"/>}
      {`${Math.abs(value).toFixed(Math.abs(value) < 10 ? 1 : 0)}%`}
    </span>);
}

/**
 * A headline figure: label (definition on hover), the value large, its change chip and the comparison value at a
 * readable size, and the last 14 days as a sparkline. `tone` colours the value against a target ('ok', 'warn', 'crit').
 */
export function KpiTile({ label, help, block, format, good = 'up', spark, sparkColor = 'var(--theme-primary)', tone, compareLabel }) {
    const b = block || {};
    const missing = b.value === null || b.value === undefined;
    return (<section className="card ads-kpi" title={help}>
      <div className="ads-kpi-label">{label}{help ? <Icon name="info" size="sm"/> : null}</div>
      <div className={`ads-kpi-value${tone ? ` t-${tone}` : ''}`}>{missing ? '—' : <CountUp value={format(b.value)}/>}</div>
      <div className="ads-kpi-cmp">
        <ChangeChip value={b.change_pct} good={good}/>
        {b.baseline_value !== null && b.baseline_value !== undefined
            ? <span>{withoutToday(b) ? <>before today <b>{format(b.compared_value)}</b>, </> : null}{compareLabel ?? 'was'} <b>{format(b.baseline_value)}</b></span> : null}
      </div>
      {spark && spark.filter((v) => v !== null).length > 1 ? (<div className="ads-kpi-spark" aria-hidden="true">
        <Sparkline values={spark.map((v) => v ?? 0)} color={sparkColor} width={150} height={34}/>
        <span className="muted xs">14 days</span>
      </div>) : null}
    </section>);
}

/* ------------------------------------------------------------------ Today's plan */
/** What the spend call means, in words a director reads in one go. */
function verdict(gate) {
    const now = gate.avg_daily_spend_7d;
    const next = gate.recommended_daily_spend;
    const pct = now ? Math.round(Math.abs(next / now - 1) * 100) : 0;
    if (gate.state === 'green') return { title: pct ? `Room to spend up to ${pct}% more` : 'Room to spend more', line: 'Ads are paying back well: raise the budget of the strongest campaigns over the next 3 days.' };
    if (gate.state === 'unknown') return { title: 'No spend call yet', line: 'Part of the ad spend of the last 7 days is not saved yet, so this cannot say whether to cut, hold or grow. Keep spend as it is until it is.' };
    if (gate.state === 'red') return { title: `Cut ad spend by about ${pct || 15}%`, line: 'Ads are not paying back enough: trim the weakest campaigns and ads first, then reassess in 3 days.' };
    return { title: 'Keep total spend steady', line: 'Ads pay back, but not enough to grow: move budget from weak campaigns to strong ones.' };
}

/**
 * The store's sales per $1 of ad spend (MER, bulk orders left out) on a scale with three zones: cut back, hold, grow.
 * The 3-day and 7-day figures are marked on it, so the spend call explains itself.
 */
export function MerMeter({ mer3, mer7, red, green, target }) {
    const top = Math.max(3.5, target + 0.5, (mer3 ?? 0) + 0.3, (mer7 ?? 0) + 0.3);
    const at = (v) => `${Math.max(0, Math.min(100, (v / top) * 100))}%`;
    const dot = (v, cls) => (v === null || v === undefined ? null : <span className={`ads-meter-dot ${cls}`} style={{ left: at(v) }}/>);
    return (<div className="ads-meter" role="img" aria-label={`Store sales per $1 of ads: last 3 days ${x2(mer3)}, last 7 days ${x2(mer7)}. Cut back below ${x2(red)}, grow from ${x2(green)}.`}>
      <div className="ads-meter-legend">
        <span className="ads-meter-name">Blended ROAS</span>
        <span><i className="ads-meter-key d3"/>Last 3 days <b>{x2(mer3)}</b></span>
        <span><i className="ads-meter-key d7"/>Last 7 days <b>{x2(mer7)}</b></span>
        <span><i className="ads-meter-key tg"/>Target <b>{x2(target)}</b></span>
      </div>
      <div className="ads-meter-bar">
        <div className="ads-meter-track">
          <span className="z z-red" style={{ width: at(red) }}/>
          <span className="z z-amber" style={{ left: at(red), width: `calc(${at(green)} - ${at(red)})` }}/>
          <span className="z z-green" style={{ left: at(green), right: 0 }}/>
        </div>
        <span className="ads-meter-target" style={{ left: at(target) }}/>
        {dot(mer7, 'd7')}{dot(mer3, 'd3')}
      </div>
      <div className="ads-meter-scale">
        <span style={{ left: 0 }}>Cut back <em>under {x2(red)}</em></span>
        <span style={{ left: at((red + green) / 2), transform: 'translateX(-50%)' }}>Hold</span>
        <span style={{ right: 0 }}>Grow <em>from {x2(green)}</em></span>
      </div>
    </div>);
}

/** How many of Ads > Today's cards the plan shows; the rest are one click away (owner, 17 Dec 2026). */
const PLAN_TODOS = 3;

/**
 * Today's plan in one band (owner, 17 Dec 2026: half its old height): the spend call and today's budget against the
 * suggested one on top; the slim meter and the top to-dos of Ads > Today side by side under it. `today` is the
 * /ads/today answer (or null while it loads).
 */
export function TodayPlan({ gate, lines, targets, today, onToday, warning, pastTo = null }) {
    const g = GATE[gate.state] ?? GATE.amber;
    const v = verdict(gate);
    const open = today?.cards ?? [];
    return (<div className="ov-halo">
      <section className={`card ads-plan s-${gate.state}`} aria-labelledby="ads-plan-title">
        <div className="ads-plan-head">
          <h2 id="ads-plan-title" className="serif ov-serif">{pastTo ? `The call on ${fmtDate(pastTo)}` : <>Today&rsquo;s plan</>}</h2>
          <div className="ads-verdict" title={v.line}>
            <span className="ads-verdict-dot" style={{ background: g.color }} aria-hidden="true"/>
            <span className="ads-verdict-title">{v.title}</span>
          </div>
          <div className="ads-budget" title="Total ad spend a day: the average of the last 7 days, and what the rule suggests for the next 3 days">
            <span className="muted small">Amount spent a day (7-day avg)</span><b>{usd(gate.avg_daily_spend_7d)}</b>
            {gate.state === 'unknown' ? null : (<>
              <Icon name="arrowRight" size="sm"/>
              <span className="muted small">Suggested</span><b style={{ color: g.ink }}>{usd(gate.recommended_daily_spend)}</b>
            </>)}
          </div>
        </div>
        <div className="ads-plan-body">
          <div className="ads-why" title="Store sales for every $1 of ads, from the last 3 and 7 days">
            <MerMeter mer3={gate.mer_3d} mer7={gate.mer_7d} red={lines.red} green={lines.green} target={targets.mer}/>
          </div>
          <div className="ads-plan-todo">
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <b>Do today{today ? <span className="muted xs"> · {open.length} to do</span> : null}</b>
              <Button size="sm" variant="ghost" onClick={onToday}>All of Today <Icon name="arrowRight" size="sm"/></Button>
            </div>
            {pastTo ? <div className="muted small">These days are past: today&rsquo;s list is worked out from the last 7 full days.</div>
                : !today ? <div className="muted small">Loading today&rsquo;s list…</div>
                : open.length ? (<ol className="ads-todo">
                  {open.slice(0, PLAN_TODOS).map((a) => (<li key={a.id} title={`${a.title}: ${a.proposed}`}>
                    <Pill tone={TODAY_TONES[a.group] ?? 'neutral'}>{today.groups[a.group] ?? a.group}</Pill>
                    <span className="ellipsis">{a.title}</span>
                  </li>))}
                </ol>) : <div className="muted small">Nothing to change today.</div>}
          </div>
        </div>
        {warning ? <div className="ads-plan-warn"><Icon name="alert" size="sm"/>{warning}</div> : null}
      </section>
    </div>);
}

/* ------------------------------------------------------------------ the daily sales goal */
// The goal can be set between these, in dollars a day.
const GOAL_MIN = 100;
const GOAL_MAX = 1e7;

/**
 * The daily store-sales goal as one headline figure: the 7-day average as a share of the goal, a bar, and how many of
 * the last days reached it. Edited in place (pencil, type, Save). `onSave(n)` stores it and resolves when done;
 * without one (View-only people) there is no pencil. `days` are the last days of the trend.
 */
export function GoalTile({ goal, days, onSave }) {
    const [editing, setEditing] = useState(false);
    const [draft, setDraft] = useState(String(goal.daily_sales_goal));
    const [saving, setSaving] = useState(false);
    const pct = goal.pct_of_goal;
    const color = pct >= 100 ? 'var(--theme-good-strong)' : 'var(--theme-usual-strong)';
    const hit = days.filter((d) => (d.sales_ex_bulk ?? 0) >= goal.daily_sales_goal).length;
    const n = Number(draft);
    const ok = Number.isFinite(n) && n >= GOAL_MIN && n <= GOAL_MAX;
    const save = async () => {
        setSaving(true);
        try { await onSave(n); setEditing(false); } finally { setSaving(false); }
    };
    return (<section className="card ads-kpi ads-goal-tile" title={`Average store sales a day over the last 7 days (${usd(goal.avg_sales_7d)}) against the daily goal. Ad spend the goal needs: ${goal.spend_needed === null ? '—' : usd(goal.spend_needed)} a day at the last 7 days' blended ROAS.`}>
      <div className="ads-kpi-label">Daily goal · last 7 days
        {editing || !onSave ? null : <Button size="sm" variant="ghost" icon="edit" aria-label="Change the daily sales goal"
          onClick={() => { setDraft(String(goal.daily_sales_goal)); setEditing(true); }}/>}</div>
      <div className="ads-kpi-value"><CountUp value={`${pct}%`}/></div>
      {editing ? (<div className="ads-goal-edit">
        <span className="muted">Goal $</span>
        <input className="input sm" type="number" min={GOAL_MIN} step="500" value={draft} autoFocus aria-label="Daily store sales goal in dollars"
          onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && ok) save(); if (e.key === 'Escape') setEditing(false); }}/>
        <Button size="sm" variant="primary" loading={saving} disabled={!ok} onClick={save}>Save</Button>
        <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
      </div>) : <div className="ads-kpi-cmp"><span><b>{usd(goal.avg_sales_7d)}</b> of {usd(goal.daily_sales_goal)} a day</span></div>}
      <div className="ads-goal-bar" aria-hidden="true"><span style={{ width: `${Math.min(pct, 100)}%`, background: color }}/></div>
      {days.length ? <span className="muted xs">{hit} of {days.length} days reached it</span> : null}
    </section>);
}

/* ------------------------------------------------------------------ Meta against Google */
const DASH = '—';
const money2 = (v) => (v === null || v === undefined ? DASH : usd(v, 2));
const count = (v) => (v === null || v === undefined ? DASH : fmtInt(v));
const SPARK_FIELD = { meta: 'meta_roas', google: 'google_roas' };
const PLATFORM_COLOR = { meta: 'var(--theme-primary)', google: 'var(--theme-usual-strong)' };

/** A figure and its change chip in one cell. */
// `sub` names what a store total row figure is, under it on wide screens (the column heading speaks for the platforms).
const Fig = ({ value, change, good, sub }) => (<span className="ads-cmp-fig">{value}<ChangeChip value={change} good={good}/>
  {sub ? <span className="ads-cmp-sub">{sub}</span> : null}</span>);

/**
 * Meta against Google in one table (owner, 17 Dec 2026, option B): one row a platform with its share of spend, money
 * figures and delivery, a 14-day ROAS line, and a store total row; under it the server's plain lines on what it means.
 * `d` is the /ads/overview answer; `metrics` its figures for the range. On a phone each row becomes a card.
 */
export function PlatformTable({ d, vs }) {
    const m = d.metrics;
    const t = d.ad_total ?? {};
    const last14 = d.trend.slice(-14);
    const spark = (field, color) => {
        const vals = last14.map((r) => r[field]);
        return vals.filter((v) => v !== null && v !== undefined).length > 1
            ? <Sparkline values={vals.map((v) => v ?? 0)} color={color} width={96} height={24}/> : null;
    };
    return (<section className="card ov-card ads-cmp" aria-labelledby="ads-cmp-title">
      <div className="ov-card-head"><h2 id="ads-cmp-title" className="serif ov-serif">Meta and Google</h2>
        <span className="muted xs" title={`${d.notes.join(' ')} Each platform counts the sales it claims; the store's own sales are the total.`}>{vs} <Icon name="info" size="sm"/></span></div>
      <table className="ads-cmp-table">
        <thead><tr>
          <th>Platform</th><th>Share of spend</th><th>Amount spent</th><th title="Sales the platform claims for its ads">Sales it claims</th><th title="Sales the platform claims for every $1 it spent">Platform ROAS</th>
          <th>Purchases</th><th>Cost per purchase</th><th title="Meta: Outbound CTR (outbound clicks per 100 impressions). Google: clicks per 100 impressions">CTR</th><th title="Cost per 1,000 impressions">CPM</th>
          <th title="Meta: Cost per outbound click. Google: cost per click">CPC</th><th>ROAS, 14 days</th>
        </tr></thead>
        <tbody>
          {d.platforms.map((p) => (p.spend === null ? (<tr key={p.platform} className="ads-cmp-off">
            <td data-label="Platform"><PlatformTag platform={p.platform}/></td>
            <td colSpan={10} className="muted small">{PLATFORM_LABEL[p.platform]} Ads is not connected for this brand yet.</td>
          </tr>) : (<tr key={p.platform}>
            <td data-label="Platform"><PlatformTag platform={p.platform}/><span className="muted xs ellipsis" title={p.account}>{p.account}</span></td>
            <td data-label="Share of spend"><span className="ads-cmp-share">
              <span className="ads-goal-bar" aria-hidden="true"><span style={{ width: `${p.share_of_spend ?? 0}%`, background: PLATFORM_COLOR[p.platform] }}/></span>
              {p.share_of_spend === null ? DASH : `${Math.round(p.share_of_spend)}%`}</span></td>
            <td data-label="Amount spent"><Fig value={usd(p.spend)} change={changeOf((p.compared ?? p).spend, p.prev_spend)} good="none"/></td>
            <td data-label="Sales it claims">{usd(p.value)}</td>
            <td data-label={p.platform === 'meta' ? 'Purchase ROAS' : 'ROAS'}><Fig value={<Ratio value={p.roas} target={p.platform === 'meta' ? d.targets.roas : null} strong/>} change={changeOf((p.compared ?? p).roas, p.prev_roas)}/></td>
            <td data-label="Purchases"><Fig value={count(p.purchases)} change={changeOf((p.compared ?? p).purchases, p.prev_purchases)}/></td>
            <td data-label="Cost per purchase"><Fig value={money2(p.cpa)} change={changeOf((p.compared ?? p).cpa, p.prev_cpa)} good="down"/></td>
            <td data-label={p.platform === 'meta' ? 'Outbound CTR' : 'CTR'}>{pct1(p.ctr)}</td>
            <td data-label="CPM">{money2(p.cpm)}</td>
            <td data-label={p.platform === 'meta' ? 'Cost per outbound click' : 'CPC'}>{money2(p.cpc)}</td>
            <td data-label="ROAS, 14 days">{spark(SPARK_FIELD[p.platform], PLATFORM_COLOR[p.platform])}</td>
          </tr>)))}
          <tr className="ads-cmp-total">
            <td data-label="Platform" title="The store's own count, each order once: store sales and blended ROAS leave bulk orders out; orders and ad cost per order count every order">All ads (store&rsquo;s count)</td>
            <td data-label="Share of spend">100%</td>
            <td data-label="Amount spent"><Fig value={usd(m.total_spend.value)} change={m.total_spend.change_pct} good="none"/></td>
            <td data-label="Store sales excl. bulk"><Fig value={usd(m.sales_ex_bulk.value)} sub="store, excl. bulk"/></td>
            <td data-label="Blended ROAS"><Fig value={<Ratio value={m.mer_ex_bulk.value} target={d.targets.mer}/>} change={m.mer_ex_bulk.change_pct} sub="blended ROAS"/></td>
            <td data-label="Store orders"><Fig value={count(m.orders.value)} change={m.orders.change_pct} sub="store orders"/></td>
            <td data-label="Ad cost per order"><Fig value={money2(m.cost_per_order.value)} change={m.cost_per_order.change_pct} good="down" sub="ad cost per order"/></td>
            <td data-label="CTR">{pct1(t.ctr)}</td>
            <td data-label="CPM">{money2(t.cpm)}</td>
            <td data-label="CPC">{money2(t.cpc)}</td>
            <td data-label="ROAS, 14 days">{spark('mer_ex_bulk', 'var(--theme-good-strong)')}</td>
          </tr>
        </tbody>
      </table>
      {d.platform_lines?.length ? (<div className="ads-cmp-lines" aria-label="What it means">
        <b>What it means</b>
        <ul>{d.platform_lines.map((line) => <li key={line}>{line}</li>)}</ul>
      </div>) : null}
    </section>);
}

/* ------------------------------------------------------------------ the last 14 days */
/** One tile per day, as on the CRO page: weekday, date, store sales, and a bar coloured by that day's MER. The
 * tiles say "ROAS" for it (team feedback, 12 Dec 2026) and the heading names it blended ROAS (owner, 17 Dec 2026), as the big tile
 * does; "Blended" does not fit in a tile. */
const MER_LEGEND = (<div className="row" style={{ gap: 6 }}>
  <span className="lane-chip lane-live">Grow</span><span className="lane-chip lane-event">Hold</span><span className="lane-chip lane-due">Cut back</span>
</div>);

/* Both brands together (the company view) have no single spend call, so a tile's bar there says how its MER compares
 * with the other tiles shown instead. */
const RELATIVE_LEGEND = (<div className="row" style={{ gap: 6 }} title="Blended ROAS (store sales ÷ all ad spend) against the other tiles shown">
  <span className="lane-chip lane-live">ROAS above usual</span><span className="lane-chip lane-event">Usual</span><span className="lane-chip lane-due">Below usual</span>
</div>);
const BAND = { green: 'z-high', amber: 'z-mid', red: 'z-low' };

export function AdsDayStrip({ days, onPick, onUnit, relative = false }) {
    const scale = relative ? conversionScale(days.map((d) => d.mer_ex_bulk)) : null;
    const bar = (d) => (relative ? (conversionBand(d.mer_ex_bulk, scale) ? `z-${conversionBand(d.mer_ex_bulk, scale)}` : 'z-none') : BAND[d.colour] ?? 'z-none');
    return (<div className="ov-strip-wrap">
      <div className="ov-strip-head">
        <div className="row" style={{ gap: 12 }}><b>Last {days.length} days <span className="muted small" style={{ fontWeight: 500 }}>· store sales and blended ROAS</span></b><UnitSwitch unit="day" onUnit={onUnit}/></div>
        {relative ? RELATIVE_LEGEND : MER_LEGEND}
      </div>
      <div className="ov-strip" role="group" aria-label="Pick a day">
        {days.map((d) => (<button key={d.date} type="button" className={`ov-day${d.in_range ? ' in' : ''}`} onClick={() => onPick(d.date)}
          title={`${weekday(d.date)} ${fmtDay(d.date)}: store sales ${usd(d.sales_ex_bulk)}, ad spend ${usd(d.spend)}, blended ROAS ${x2(d.mer_ex_bulk)}`}>
          <span className="w">{weekday(d.date)}</span>
          <span className="n">{Number(d.date.slice(8))}</span>
          <span className="o">{usd(d.sales_ex_bulk)}</span>
          <span className="o">ROAS {x2(d.mer_ex_bulk)}</span>
          <span className={`ov-day-bar ${bar(d)}`}/>
        </button>))}
      </div>
    </div>);
}


/**
 * The strip by week or month (owner, 7 Dec 2026): store sales a week or month with the change against the one before
 * (the unfinished one on its complete days against the same days before), ad spend, and MER, the bar coloured by MER
 * against the spend call's lines, as the day tiles are. `q` is GET /api/ads/days for the weeks or months shown.
 */
export function AdsPeriodStrip({ q, unit, today, from, to, onPick, onUnit }) {
    const word = unit === 'week' ? 'week' : 'month';
    if (q.error) return <ExplainedError error={q.error} onRetry={q.reload}/>;
    if (!q.data || !stripReady(q.data.from, unit, today)) return <Skeleton h={88} r={12}/>;
    const lines = q.data.gate_lines;
    const periods = groupStrip(q.data.trend, unit, today, 12, { field: 'sales_ex_bulk', sums: ['spend'] });
    const mer = (p) => (p.totals.spend ? p.value / p.totals.spend : null);
    // Without the spend call's lines (both brands together) the bar compares the tile's MER with the other tiles.
    const scale = lines ? null : conversionScale(periods.map(mer));
    return (<PeriodTiles title="store sales and blended ROAS" legend={lines ? MER_LEGEND : RELATIVE_LEGEND} unit={unit} onUnit={onUnit} periods={periods} from={from} to={to} onPick={onPick}
      lines={(p) => [usd(p.value), `ROAS ${x2(mer(p))}`]}
      band={(p) => (!lines ? conversionBand(mer(p), scale) : mer(p) === null ? null : mer(p) >= lines.green ? 'high' : mer(p) >= lines.red ? 'mid' : 'low')}
      tip={(p) => `${periodName(p, unit)} (${fmtDay(p.from)} – ${fmtDay(p.to)}${p.partial ? ', so far' : ''}): store sales ${usd(p.value)}${changeText(p, word, usd)}, ad spend ${usd(p.totals.spend)}, blended ROAS ${x2(mer(p))}`}/>);
}

/* ------------------------------------------------------------------ both brands (the company view) */
/**
 * One brand in the company view (top bar on All): its spend call in plain words, its spend, store sales and MER with
 * their change, its share of the company's ad spend, how its spend splits between Meta and Google, and its daily goal.
 * `b` is one entry of GET /api/ads/company `brands`; `onOpen` shows that brand's own Overview.
 */
export function BrandCard({ b, onOpen }) {
    if (!b.ready) {
        return (<section className="card ov-card ads-brand">
          <div className="ov-card-head"><h2 className="serif ov-serif">{b.label}</h2></div>
          <div className="muted small">{b.message}</div>
        </section>);
    }
    const g = GATE[b.gate.state] ?? GATE.amber;
    const v = verdict(b.gate);
    const m = b.metrics;
    const spendOf = (p) => b.platforms.find((x) => x.platform === p)?.spend ?? null;
    const meta = spendOf('meta') ?? 0;
    const google = spendOf('google');
    const split = meta + (google ?? 0);
    const metaPct = split ? Math.round((meta / split) * 100) : 0;
    const merTone = ratioTone(m.mer_ex_bulk.value, b.targets.mer_floor); // as on the brand's own Overview
    return (<section className={`card ov-card ads-brand s-${b.gate.state}`} aria-label={b.label}>
      <div className="ov-card-head"><h2 className="serif ov-serif">{b.label}</h2>
        <span className="ads-plat-share">{b.share_of_spend === null ? '' : `${Math.round(b.share_of_spend)}% of company ad spend`}</span></div>
      <div className="ads-verdict">
        <span className="ads-verdict-dot" style={{ background: g.color }} aria-hidden="true"/>
        <div><div className="ads-verdict-title">{v.title}</div><div className="ads-verdict-line">{v.line}</div></div>
      </div>
      <div className="ads-brand-figs">
        <div><span>Amount spent</span><b>{usd(m.total_spend.value)}</b><ChangeChip value={m.total_spend.change_pct} good="none"/></div>
        <div><span>Store sales</span><b>{usd(m.sales_ex_bulk.value)}</b><ChangeChip value={m.sales_ex_bulk.change_pct}/></div>
        <div><span>Blended ROAS</span><b className={merTone ? `t-${merTone}` : ''}>{x2(m.mer_ex_bulk.value)}</b><ChangeChip value={m.mer_ex_bulk.change_pct}/></div>
        <div title="Average store sales a day over the last 7 days, against the brand's daily goal"><span>Daily goal</span><b>{b.goal.pct_of_goal}%</b>
          <span className="muted xs">of {usd(b.goal.daily_sales_goal)}</span></div>
      </div>
      <div className="ads-brand-split" title="How the brand's ad spend splits between Meta and Google">
        <div className="ads-goal-bar" aria-hidden="true"><span style={{ width: `${metaPct}%`, background: 'var(--theme-primary)' }}/></div>
        <div className="row muted xs" style={{ justifyContent: 'space-between' }}>
          <span>Meta {usd(meta)} ({metaPct}%)</span>
          <span>{google === null ? 'Google not connected' : `Google ${usd(google)} (${100 - metaPct}%)`}</span>
        </div>
      </div>
      <Button size="sm" variant="ghost" onClick={onOpen}>Open {b.label} <Icon name="arrowRight" size="sm"/></Button>
    </section>);
}
