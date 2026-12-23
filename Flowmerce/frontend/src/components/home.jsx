'use client';
import { useState } from 'react';
import Link from 'next/link';
import { Icon } from './Icon';
import { BrandTag, Button, Card, Empty, Skeleton } from './ui';
import { AdsGate, FunnelSteps } from './ads';
import { qs, useApi } from '../lib/api';
import { LineChart } from './charts';
import { CountUp } from './motion';
import { PLATFORM_LABEL, adsCoverage, explainAdsError, ratioTone, usd, x2 } from '../lib/ads';
import { conversionBand, conversionScale, groupStrip, money, stripReady, tileDays, pct } from '../lib/cro';
import { JourneyCard, PeriodTiles, UnitSwitch, changeText, periodName } from './croOverview';
import { linkWithBrand } from '../lib/address.mjs';
import { ExplainedError } from './cro';
import { fmtDate, fmtDay, fmtInt, timeAgo } from '../lib/format';

/** A titled list on Home with a real empty state and an optional link to the full page. */
export function ListCard({ title, sub, to, linkLabel, emptyTitle, emptyText, icon, children }) {
    const has = !!children && children.length > 0;
    return (<section className="card flush">
      <div className="card-head">
        <div style={{ minWidth: 0 }}>
          <h2 className="card-title">{title}</h2>
          {sub ? <div className="card-sub">{sub}</div> : null}
        </div>
        <div className="row" style={{ marginLeft: 'auto' }}></div>
      </div>
      <div className="card-body">
        {has ? <div className="alert-list">{children}</div> : <Empty icon={icon} title={emptyTitle}>{emptyText}</Empty>}
      </div>
      {to ? (<div className="card-foot">
        <Link href={to} className="strong">{linkLabel} <Icon name="arrowRight" size="sm"/></Link>
      </div>) : null}
    </section>);
}
/** A row inside a ListCard. With `to` the whole row is a link, so it stays keyboard reachable. */
export function ListRow({ icon, tone, title, meta, brand, brands, showBrand, trailing, to }) {
    const inner = (<>
      <span className={`list-icon ${tone ?? ''}`}><Icon name={icon}/></span>
      <span style={{ minWidth: 0, flex: 1 }}>
        <span className="strong small" style={{ display: 'block' }}>{title}</span>
        <span className="muted xs" style={{ display: 'block', overflowWrap: 'anywhere' }}>{meta}</span>
      </span>
      {trailing}
      {showBrand && brand ? <BrandTag id={brand} brands={brands}/> : null}
    </>);
    return to ? <Link href={to} className="alert-item list-row">{inner}</Link> : <div className="alert-item list-row">{inner}</div>;
}
export function brandLabel(filter, brands) {
    if (filter === 'all')
        return brands.map((b) => b.name).join(' and ');
    return brands.find((b) => b.id === filter)?.name ?? filter;
}

/* ------------------------------------------------------------------ the CEO view, layout "A · Bento" (owner, 2026-11-27)
 * Chosen from design-mockups/home-ceo/a-bento.html. One dashboard for All, Ridhi and CPC, for a period against the one
 * before: a large Sales tile (the days drawn against the days before), four smaller tiles (orders, average order,
 * conversion, sessions), a wide Ads tile, the brands' (or channels') shares, the month's goal, and a small row of
 * operations figures. Figures only: no headline sentence and no advice; definitions in tooltips. Size shows importance.
 * Colours are the dashboard theme (--theme-* in globals.css). On All both brands are added on the server. */

const has = (v) => v !== null && v !== undefined;
const WEEKDAY = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];
const weekday = (iso) => WEEKDAY[new Date(`${iso}T12:00:00Z`).getUTCDay()];
const BAND_COLOR = { high: 'var(--theme-good)', mid: 'var(--theme-usual)', low: 'var(--theme-low)' };

/** A change as a chip: green when it moved the good way, red when not, plain for a figure that is neither (spend).
 *  `good`: 'up', 'down' or 'none'. Nothing while it is too early to compare. */
export function Chip({ v, good = 'up' }) {
    if (!has(v)) return null;
    const flat = Math.abs(v) < 0.05;
    const tone = flat || good === 'none' ? 'flat' : (v > 0) === (good === 'up') ? 'good' : 'bad';
    return <span className={`hb-chip ${tone}`}>{flat ? '' : v > 0 ? '▲ ' : '▼ '}{Math.abs(v).toFixed(1)}%</span>;
}
const change = (b) => (b && !b.too_early ? b.change_pct : null);

/** What a figure was in the period before. */
function Was({ block, format }) {
    if (!has(block?.baseline_value)) return null;
    return <div className="hb-was">was <b>{format(block.baseline_value)}</b></div>;
}

/** A line that stretches to its tile's width (the newest point is always at the right edge). */
function Spark({ values, color = 'var(--theme-primary)', height = 34 }) {
    const vals = values.map((v) => (has(v) ? Number(v) : null));
    const known = vals.filter(has);
    if (known.length < 2) return null;
    const W = 100, H = 30;
    const max = Math.max(...known), min = Math.min(...known);
    const x = (i) => (i / (vals.length - 1)) * W;
    const y = (v) => H - 3 - ((v - min) / (max - min || 1)) * (H - 6);
    const d = vals.map((v, i) => (has(v) ? `${i && has(vals[i - 1]) ? 'L' : 'M'}${x(i).toFixed(2)},${y(v).toFixed(2)}` : '')).join('');
    const last = vals.length - 1;
    return (<svg className="hb-spark" style={{ height }} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true">
      <path className="line-draw" d={d} fill="none" stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
      {has(vals[last]) ? <circle cx={x(last)} cy={y(vals[last])} r="1.6" fill={color} vectorEffect="non-scaling-stroke"/> : null}
    </svg>);
}

/** Columns for the last days, the last one in navy; `colors` overrides a column's colour, `format` the tooltip figure. */
export function Columns({ days, value, colors, height = 56, letters = true, format = fmtInt }) {
    const max = Math.max(1, ...days.map((d) => value(d) || 0));
    return (<div>
      <div className={`hb-cols${days.length > 14 ? ' dense' : ''}`} style={{ height }}>
        {days.map((d, i) => (<span key={d.date} title={`${fmtDay(d.date)}: ${format(value(d))}`}
          style={{ height: `${Math.max(3, ((value(d) || 0) / max) * 100)}%`, background: i === days.length - 1 ? 'var(--theme-primary)' : colors?.[i] ?? 'var(--theme-primary-soft)' }}/>))}
      </div>
      {letters ? <div className="hb-cols-l">{days.map((d) => <span key={d.date}>{weekday(d.date)}</span>)}</div> : null}
    </div>);
}

/** A track with the theme's three zones (below usual, usual, good), a navy bar to the value and a tick at the mark. */
function Bullet({ value, lo, hi, low, high, mark, format, markLabel }) {
    const at = (v) => `${Math.max(0, Math.min(100, ((v - lo) / (hi - lo || 1)) * 100))}%`;
    return (<div className="hb-bullet-wrap">
      <div className="hb-bullet" role="img" aria-label={`${format(value)}; ${markLabel} ${format(mark)}`}>
        {has(low) ? <><span className="z" style={{ left: 0, width: at(low), background: 'var(--theme-low)' }}/>
          <span className="z" style={{ left: at(low), width: `calc(${at(high)} - ${at(low)})`, background: 'var(--theme-usual)' }}/>
          <span className="z" style={{ left: at(high), right: 0, background: 'var(--theme-good)' }}/></> : null}
        {has(value) ? <span className="v" style={{ width: at(value) }}/> : null}
        {has(mark) ? <span className="t" style={{ left: at(mark) }}/> : null}
      </div>
      <div className="hb-bullet-s"><span>{format(lo)}</span>{has(mark) ? <span>{markLabel} {format(mark)}</span> : <span/>}<span>{format(hi)}</span></div>
    </div>);
}

/** A ring of parts ([{ value, color }]) with a figure in its middle. */
function Ring({ parts, size = 104, stroke = 14, center, sub }) {
    const r = (size - stroke) / 2;
    const C = 2 * Math.PI * r;
    const total = parts.reduce((n, p) => n + Math.max(0, p.value || 0), 0) || 1;
    let at = 0;
    return (<svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="hb-ring" aria-hidden="true">
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--line-2)" strokeWidth={stroke}/>
      {parts.map((p, i) => {
          const len = (Math.max(0, p.value || 0) / total) * C;
          const el = <circle key={i} className="ring-arc" cx={size / 2} cy={size / 2} r={r} fill="none" stroke={p.color} strokeWidth={stroke}
            strokeDasharray={`${Math.max(len - 2, 0.5)} ${C}`} strokeDashoffset={-at} transform={`rotate(-90 ${size / 2} ${size / 2})`}/>;
          at += len;
          return el;
      })}
      <text x={size / 2} y={size / 2 + 2} textAnchor="middle" className="hb-ring-n">{center}</text>
      {sub ? <text x={size / 2} y={size / 2 + 17} textAnchor="middle" className="hb-ring-s">{sub}</text> : null}
    </svg>);
}

const HELP = {
    sales: 'Total sales: Shopify’s total sales for the period, in each store’s own time zone, against the period just before.',
    orders: 'Orders placed in the period (cancelled and test orders left out).',
    aov: 'Average order: total sales divided by orders.',
    conversion: 'Share of store sessions that ended in an order (complete days only: Shopify reports sessions a day late). Band: the last 28 days’ usual range.',
    visits: 'Store sessions from every channel (complete days only). Columns: sessions by day, coloured by how the day converted.',
    spend: 'Amount spent: what Meta and Google charged for the period, against the period before.',
    mer: 'Store sales (order totals, bulk orders left out) for every $1 of ad spend: MER. Zones: cut back, hold, grow, as on the Ads page.',
    cpo: 'Ad spend divided by every store order.',
};

/** The large Sales tile: total sales against the period before, the days drawn against the days before, and where the
 *  gross sales went. `h` is /cro/home-period's answer. */
export function SalesHero({ h, scope }) {
    const m = h.metrics;
    const cur = h.chart?.current ?? [];
    const prev = h.chart?.previous ?? [];
    const n = cur.length;
    const series = [
        { key: 'cur', label: 'Sales', color: 'var(--theme-primary)', points: cur.map((d) => ({ x: d.date, y: d.revenue })) },
        // The days before, drawn on the same dates so the two lines can be compared day by day.
        ...(prev.length === n && n ? [{ key: 'prev', label: 'Before', color: 'var(--faint)', dashed: true, points: cur.map((d, i) => ({ x: d.date, y: prev[i].revenue })) }] : []),
    ];
    const row = (k) => h.breakdown?.rows?.find((r) => r.key === k)?.value ?? null;
    const gross = row('gross');
    const share = (v) => (gross && has(v) ? `${((Math.max(0, v) / gross) * 100).toFixed(1)}%` : '—');
    return (<section className="card hb-tile hb-hero" title={HELP.sales}>
      <div className="hb-head"><h2 className="hb-title">Sales</h2><span className="hb-sub">total sales · {scope}{n ? ` · ${fmtDay(cur[0].date)} to ${fmtDay(cur[n - 1].date)} against the ${n} days before` : ''}</span></div>
      <div className="hb-fig"><span className="hb-huge num">{has(m.revenue?.value) ? <CountUp value={usd(m.revenue.value)}/> : '—'}</span><Chip v={change(m.revenue)}/></div>
      <Was block={m.revenue} format={(v) => usd(v)}/>
      <div className="hb-hero-chart">
        {n ? <LineChart ariaLabel="Total sales by day against the days before" height={190} yFormat={(v) => usd(v)} series={series} area/>
          : <Empty icon="analytics" title="No days yet">Daily sales appear once orders are read.</Empty>}
      </div>
      {gross ? (<div className="hb-legend">
        <span><i style={{ background: 'var(--theme-primary)' }}/>net {usd(row('net'))}</span>
        <span><i style={{ background: 'var(--theme-low)' }}/>returns {share(row('returns'))}</span>
        <span><i style={{ background: 'var(--theme-usual)' }}/>discounts {share(row('discounts'))}</span>
      </div>) : null}
    </section>);
}

/**
 * The period's shopper journey, small (owner, 19 Dec 2026: the manager asked for it on Home): impressions, sessions, add
 * to cart, checkout and purchases, both stores added on All, with a link to each store's full funnel on the same days
 * (CRO > Conversion; the link's brand becomes the top bar's). From /cro/home-period's `journey` and `seen`.
 * Error strategy: no journey yet (only today picked) shows one line that says why; visits that could not be read are
 * already explained by the page's own note, so nothing is shown here; unread impressions leave the other four steps.
 * Someone without Ads sees those four steps too: the impressions are mostly Meta's (no ad figures without Ads, owner,
 * 11 Dec 2026).
 */
export function HomeJourney({ h, brands, adsOpen }) {
    const t = h.journey;
    if (!t) return h.cvr_error ? null : <p className="muted ov-journey-sub hb-journey">Shopper journey: no finished day in this period yet. Shopify gives a day&apos;s sessions once it is over.</p>;
    const funnel = `/cro?${new URLSearchParams({ tab: 'conversion', r: 'custom', from: t.from, to: t.to })}`;
    const short = (id) => brands.find((b) => b.id === id)?.short ?? id;
    return (<div className="hb-journey"><JourneyCard t={t} seen={adsOpen && h.seen ? { ...h.seen, on: true } : null}
      sub={t.from === t.to ? fmtDay(t.from) : `${fmtDay(t.from)} – ${fmtDay(t.to)}`}
      actions={<span className="row" style={{ gap: 14, flexWrap: 'wrap', fontSize: 13 }}>{h.brands.map((b) => (
        <Link key={b} className="link-btn" href={linkWithBrand(funnel, b)}>{h.brands.length > 1 ? `${short(b)} full funnel` : 'See full funnel'} →</Link>))}</span>}/></div>);
}

/** A smaller tile: label, the figure, its change, what it was, and a small chart at the bottom. */
function Tile({ label, help, block, format, good = 'up', foot, children }) {
    return (<section className="card hb-tile hb-small" title={help}>
      <div className="hb-label">{label}</div>
      <div className="hb-fig"><span className="hb-num num">{has(block?.value) ? <CountUp value={format(block.value)}/> : '—'}</span><Chip v={change(block)} good={good}/></div>
      {foot ?? <Was block={block} format={format}/>}
      <div className="hb-tile-viz">{children}</div>
    </section>);
}

/** Orders, average order, conversion and sessions, each with its small chart. `scale` is conversionScale() of the last 28
 *  days. */
export function StoreTiles({ h, scale }) {
    const m = h.metrics;
    const chart = h.chart?.current ?? [];
    const days = (h.days ?? []).filter((d) => d.date <= h.to);
    const reported = days.filter((d) => has(d.sessions));
    const orderDays = tileDays(chart, h, 7);
    const lastVisits = tileDays(reported, h, 6);
    const cvr = m.conversion_rate;
    return (<>
      <Tile label="Orders" help={HELP.orders} block={m.orders} format={fmtInt}>
        <Columns days={orderDays} value={(d) => d.orders} letters={orderDays.length <= 7}/>
      </Tile>
      <Tile label="Average order" help={HELP.aov} block={m.aov} format={(v) => usd(v, 2)}>
        <Spark values={tileDays(days, h, Math.max(14, chart.length)).map((d) => d.aov)}/>
      </Tile>
      <Tile label="Conversion" help={HELP.conversion} block={cvr} format={(v) => pct(v)}
        foot={<div className="hb-was">{has(cvr?.sessions) ? `from ${fmtInt(cvr.sessions)} sessions` : 'complete days only'}</div>}>
        {scale ? <Bullet value={cvr?.value} lo={scale.lo} hi={scale.hi} low={scale.low} high={scale.high} mark={scale.avg} markLabel="usual" format={(v) => pct(v)}/> : null}
      </Tile>
      <Tile label="Sessions" help={HELP.visits} block={m.sessions} format={fmtInt}
        foot={has(m.sessions?.value) ? undefined : <div className="hb-was">complete days only</div>}>
        {lastVisits.length ? <Columns days={lastVisits} value={(d) => d.sessions} letters={false}
          colors={lastVisits.map((d) => BAND_COLOR[conversionBand(d.conversion_rate, scale)] ?? 'var(--line)')}/> : null}
      </Tile>
    </>);
}

/** The wide Ads tile: ad spend and its Meta / Google split, sales per $1 of ads on the cut back / hold / grow zones with
 *  the target, and ad cost per order. `ads` is useHomeAds' data. */
export function AdsTile({ ads, error, scope, h, today = false }) {
    // Today the ad accounts' day runs ahead of the stores' day (seen live 27 Nov: $1,711 spent by 03:30 store time,
    // $199 of sales), so the two ratios and every change against the full day before would be false alarms. Today
    // shows the spend so far only; the ratios are for complete days, like Conversion and Sessions.
    const partNote = 'Today the ad accounts’ day and the stores’ day do not cover the same hours yet, so this is shown for complete days only.';
    const note = error ? explainAdsError(error) : null;
    const m = ads?.metrics;
    const ready = (ads?.brands ?? []).filter((b) => b.ready);
    const same = (f) => (ready.length && ready.every((b) => f(b) === f(ready[0])) ? f(ready[0]) : null);
    const target = same((b) => b.targets?.mer);
    const red = same((b) => b.gate_lines?.red);
    const green = same((b) => b.gate_lines?.green);
    const mer = m?.mer_ex_bulk?.value;
    const top = Math.max(3.5, (target ?? 0) + 0.5, (mer ?? 0) + 0.3);
    const split = (ads?.platforms ?? []).filter((p) => p.spend > 0);
    const colors = ['var(--theme-primary)', 'var(--theme-primary-soft)'];
    const cover = adsCoverage(ads);
    return (<section className="card hb-tile hb-ads">
      <div className="hb-head"><h2 className="hb-title">Ads</h2><span className="hb-sub">Meta and Google · {scope}</span></div>
      {note ? <div className={`callout ${note.tone}`}><Icon name="info"/><div><b>{note.title}.</b> {note.text}</div></div>
        : error ? <div className="muted small">Ad figures could not be read.</div>
        : !m ? <div className="muted small">Reading the ad accounts…</div>
        : cover.state === 'none' ? <div className="hb-was">{noAdData(cover.from)}</div> : (<div className="hb-ads-grid">
          <div title={HELP.spend}>
            <div className="hb-label">{today ? 'Amount spent so far' : 'Amount spent'}</div>
            <div className="hb-fig"><span className="hb-num num">{has(m.spend?.value) ? <CountUp value={usd(m.spend.value)}/> : '—'}</span>{today ? null : <Chip v={change(m.spend)} good="none"/>}</div>
            {split.length ? (<>
              <div className="hb-split">{split.map((p, i) => <span key={p.platform} style={{ width: `${p.share_of_spend ?? 0}%`, background: colors[i % 2] }}/>)}</div>
              <div className="hb-was">{split.map((p) => `${PLATFORM_LABEL[p.platform] ?? p.platform} ${Math.round(p.share_of_spend ?? 0)}%`).join(' · ')}</div>
            </>) : null}
            {cover.state === 'part' ? <div className="hb-was">ad figures from {fmtDate(cover.from)}</div> : null}
          </div>
          {today ? (<>
            <div className="hb-well" title={partNote}>
              <div className="hb-label">Sales per $1 of ads</div>
              <div className="hb-fig"><span className="hb-mid num">—</span></div>
              <div className="hb-was">complete days only</div>
            </div>
            <div className="hb-well" title={partNote}>
              <div className="hb-label">Ad cost per order</div>
              <div className="hb-fig"><span className="hb-mid num">—</span></div>
              <div className="hb-was">complete days only</div>
            </div>
          </>) : (<>
            <div className="hb-well" title={HELP.mer}>
              <div className="hb-label">Sales per $1 of ads</div>
              <div className="hb-fig"><span className={`hb-mid num t-${ratioTone(mer, target) || 'none'}`}>{x2(mer)}</span><Chip v={change(m.mer_ex_bulk)}/></div>
              {has(mer) ? <Bullet value={mer} lo={0} hi={top} low={red} high={green} mark={target} markLabel="target" format={(v) => x2(v)}/> : null}
            </div>
            <div className="hb-well" title={HELP.cpo}>
              <div className="hb-label">Ad cost per order</div>
              <div className="hb-fig"><span className="hb-mid num">{has(m.cost_per_order?.value) ? usd(m.cost_per_order.value, 2) : '—'}</span><Chip v={change(m.cost_per_order)} good="down"/></div>
              <Spark values={tileDays(ads.trend ?? [], h, (ads.trend ?? []).length).map((d) => d.spend)} color="var(--theme-usual-strong)" height={28}/>
              <div className="hb-mini">amount spent by day</div>
            </div>
          </>)}
        </div>)}
    </section>);
}

/** Days before the stored ad history are unknown, not $0 of spend (owner, 8 Dec 2026). */
function noAdData(from) {
    return `No ad data before ${fmtDate(from)}: the ad accounts are copied into Flowmerce from that day.`;
}

/** On All: each brand's share of sales, with its sales per $1 of ads. On one brand: Meta's and Google's share of the ad
 *  spend, with each one's return. */
export function MixTile({ h, ads, brands, oneBrand, today = false }) {
    const name = (id) => brands.find((b) => b.id === id)?.short ?? id;
    const colors = ['var(--theme-primary)', 'var(--theme-primary-soft)'];
    if (!oneBrand) {
        const rows = h.by_brand ?? [];
        // Today: orders, not sales per $1 of ads (the ad day runs ahead of the store day; see AdsTile).
        const merOf = (id) => (today ? null : ads?.brands?.find((b) => b.brand === id)?.metrics?.mer_ex_bulk?.value);
        const lead = rows[0];
        return (<section className="card hb-tile">
          <div className="hb-label">Brands · share of sales</div>
          <div className="hb-mix">
            <Ring parts={rows.map((r, i) => ({ value: r.revenue, color: colors[i % 2] }))} center={lead ? `${Math.round(lead.share ?? 0)}%` : '—'} sub={lead ? name(lead.brand) : ''}/>
            <div className="hb-mix-list">{rows.map((r, i) => (<div key={r.brand}>
              <div className="hb-kv"><span><i style={{ background: colors[i % 2] }}/>{name(r.brand)}</span><b>{usd(r.revenue)}</b></div>
              <div className="hb-mini">{has(merOf(r.brand)) ? `${x2(merOf(r.brand))} per $1 of ads` : `${fmtInt(r.orders)} orders`}</div>
            </div>))}</div>
          </div>
        </section>);
    }
    const rows = ads?.platforms ?? [];
    const lead = rows[0];
    const cover = adsCoverage(ads);
    return (<section className="card hb-tile">
      <div className="hb-label">Channels · share of amount spent</div>
      {cover.state === 'none' ? <div className="hb-was">{noAdData(cover.from)}</div> : rows.length ? (<div className="hb-mix">
        <Ring parts={rows.map((r, i) => ({ value: r.spend, color: colors[i % 2] }))} center={lead ? `${Math.round(lead.share_of_spend ?? 0)}%` : '—'} sub={lead ? PLATFORM_LABEL[lead.platform] : ''}/>
        <div className="hb-mix-list">{rows.map((r, i) => (<div key={r.platform}>
          <div className="hb-kv"><span><i style={{ background: colors[i % 2] }}/>{PLATFORM_LABEL[r.platform] ?? r.platform}</span><b>{usd(r.spend)}</b></div>
          <div className="hb-mini">{r.platform === 'meta' ? 'Purchase ROAS' : 'ROAS'} {x2(r.roas)} (the platform's own count)</div>
        </div>))}</div>
      </div>) : <div className="hb-was">No ad spend in these days.</div>}
    </section>);
}

/** The month's sales goal: how much of it is reached, and the pace (sales so far against the goal's share for the days
 *  gone). The goal is set per store on the CRO page; on All both stores' goals are added. */
export function GoalTile({ goal, oneBrand = false }) {
    if (!goal) return (<section className="card hb-tile">
      <div className="hb-label">Monthly goal</div>
      <div className="hb-was" style={{ margin: '8px 0 10px' }}>
        {oneBrand ? 'No monthly sales goal set for this store yet.' : 'Not every store has a monthly sales goal yet.'}
      </div>
      <Link className="btn sm" href="/cro">{oneBrand ? 'Set it on the CRO page' : 'Set them on the CRO page'}</Link>
    </section>);
    const tone = goal.pace_pct >= 100 ? 'good' : goal.pace_pct >= 90 ? 'usual' : 'bad';
    const k = (v) => (v >= 10000 ? `$${(v / 1000).toFixed(1)}k` : usd(v));
    return (<section className="card hb-tile" title="Sales this month against the monthly goal set on the CRO page; pace: against the goal's share for the days gone">
      <div className="hb-label">{goal.month} goal</div>
      <div className="hb-mix">
        <Ring parts={[{ value: Math.min(goal.pct, 100), color: 'var(--theme-good-strong)' }, { value: Math.max(0, 100 - goal.pct), color: 'var(--line-2)' }]}
          center={`${Math.round(goal.pct)}%`} sub={`of ${k(goal.goal)}`}/>
        <div>
          <div className="hb-mid num">{k(goal.sales)}</div>
          <div className="hb-mini">so far, day {goal.day} of {goal.days}</div>
          <span className={`hb-chip ${tone === 'usual' ? 'flat' : tone}`} style={{ marginTop: 6 }}>pace {Math.round(goal.pace_pct)}%</span>
        </div>
      </div>
    </section>);
}

/**
 * The small row of operations figures: delivery problems, on-time delivery, decisions waiting, revenue from blogs, data
 * freshness. Blog revenue (owner, 7 Dec 2026) is the last 30 days of orders from shoppers who read a blog article first
 * (GET /api/home `blogRevenue`); null until Shopify's orders have been read, shown as "—".
 */
export function OpsRow({ shipProblems, shipSummary, waiting, blogRevenue, ordersSyncedAt, adsBrands }) {
    const oldest = (vals) => vals.filter(Boolean).sort()[0] ?? null;
    const adsTo = oldest((adsBrands ?? []).map((b) => b.meta_saved_to));
    const onTime = shipSummary?.delivery30?.onTimePct;
    const op = (label, sub, value, tone, to) => (<Link href={to} className="card hb-op">
      <span><span className="hb-label">{label}</span><span className="hb-mini">{sub}</span></span>
      <span className={`hb-op-n num t-${tone || 'none'}`}>{value}</span>
    </Link>);
    return (<div className="hb-ops">
      {op('Delivery problems', `${fmtInt(shipSummary?.activeTotal)} parcels on the way`, fmtInt(shipProblems), shipProblems ? 'crit' : '', '/shipping')}
      {op('On time · 30 days', 'delivered parcels', has(onTime) ? `${onTime}%` : '—', has(onTime) ? (onTime >= 90 ? 'ok' : onTime >= 75 ? 'warn' : 'crit') : '', '/shipping')}
      {op('Waiting for you', 'SEO & Blog decisions', fmtInt(waiting), waiting ? 'warn' : '', '/publishing')}
      {op(`Blog revenue · ${blogRevenue?.days ?? 30} days`, blogRevenue ? `${fmtInt(blogRevenue.orders)} ${blogRevenue.orders === 1 ? 'order' : 'orders'} from readers` : 'not measured yet',
          blogRevenue ? money(blogRevenue.cents / 100, 'USD', 0) : '—', '', '/blog')}
      {op('Data as of', adsTo ? `orders · ads to ${fmtDay(adsTo)}` : 'store orders', ordersSyncedAt ? timeAgo(ordersSyncedAt).replace(' ago', '') : '—', '', '/settings/data')}
    </div>);
}

/* ------------------------------------------------------------------ the strip by day, week or month */
const day3 = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', { weekday: 'short', timeZone: 'UTC' });
const CVR_LEGEND = (<div className="row" style={{ gap: 6 }}>
  <span className="lane-chip lane-live">Converted well</span><span className="lane-chip lane-event">Usual</span><span className="lane-chip lane-due">Below usual</span>
</div>);

/**
 * Home's strip (owner, 7 Dec 2026), as on the CRO and Ads Overviews: the last 14 days, 12 weeks or 12 months ending
 * today, switched with Day / Week / Month beside its title. Each tile: total sales, orders and the sales change against
 * the day, week or month before (the unfinished week or month on its complete days against the same days before); the
 * bar is how well it converted against the other tiles. Clicking a tile shows its days in every tile below (again: back).
 * `q` is GET /api/cro/home-strip (both brands added on All).
 */
export function HomeStrip({ q, unit, onUnit, scope, picked, onPick }) {
    if (q.error && !q.data) return <section className="card hb-strip"><ExplainedError error={q.error} onRetry={q.reload}/></section>;
    if (!q.data || !stripReady(q.data.from, unit, q.data.today)) return <section className="card hb-strip"><Skeleton h={88} r={12}/></section>;
    const today = q.data.today;
    const days = (q.data.days ?? []).map((d) => ({ ...d, cvr: d.conversion_rate ?? null }));
    if (unit !== 'day') {
        const word = unit === 'week' ? 'week' : 'month';
        const periods = groupStrip(days, unit, today, 12, { field: 'revenue' });
        const scale = conversionScale(periods.map((p) => p.cvr));
        return (<section className="card hb-strip" aria-label={`Sales by ${word}, ${scope}`}>
          <PeriodTiles title="sales" legend={CVR_LEGEND} unit={unit} onUnit={onUnit} periods={periods} from={picked?.from} to={picked?.to} onPick={onPick}
            lines={(p) => [usd(p.value), `${fmtInt(p.orders)} orders`]} band={(p) => conversionBand(p.cvr, scale)}
            tip={(p) => `${periodName(p, unit)} (${fmtDay(p.from)} – ${fmtDay(p.to)}${p.partial ? ', so far' : ''}): total sales ${usd(p.value)}${changeText(p, word, usd)}, ${fmtInt(p.orders)} orders${p.cvr !== null ? `, ${pct(p.cvr)} converted` : ''}`}/>
        </section>);
    }
    const scale = conversionScale(days.map((d) => d.cvr));
    return (<section className="card hb-strip" aria-label={`Sales by day, ${scope}`}>
      <div className="ov-strip-wrap">
        <div className="ov-strip-head">
          <div className="row" style={{ gap: 12 }}><b>Last {days.length} days</b><UnitSwitch unit="day" onUnit={onUnit}/></div>
          {CVR_LEGEND}
        </div>
        <div className="ov-strip" role="group" aria-label="Pick a day" style={{ gridTemplateColumns: `repeat(${Math.max(1, days.length)}, minmax(58px, 1fr))` }}>
          {days.map((d, i) => {
              const before = days[i - 1];
              const change = d.date < today && before && before.revenue ? ((d.revenue - before.revenue) / before.revenue) * 100 : null;
              const band = conversionBand(d.cvr, scale);
              const one = picked?.from === d.date && picked?.to === d.date;
              return (<button key={d.date} type="button" className={`ov-day${one ? ' sel' : ''}`} aria-pressed={one} onClick={() => onPick(d.date, d.date)}
                title={`${day3(d.date)} ${fmtDay(d.date)}${d.date === today ? ' (so far)' : ''}: total sales ${usd(d.revenue)}, ${fmtInt(d.orders)} orders${change !== null ? `, ${change >= 0 ? '▲' : '▼'} ${Math.abs(change).toFixed(1)}% vs the day before` : ''}${d.cvr !== null ? `, ${pct(d.cvr)} converted` : ''}`}>
                <span className="w">{day3(d.date)}</span>
                <span className="n">{Number(d.date.slice(8))}</span>
                <span className="o">{usd(d.revenue)}</span>
                <span className="o">{fmtInt(d.orders)} orders</span>
                <span className={`ov-day-bar ${band ? `z-${band}` : 'z-none'}`}/>
              </button>);
          })}
        </div>
      </div>
    </section>);
}

/**
 * Ads' funnel on Home (owner, 11 Dec 2026: "take the funnel to the home page and remove its alone section"), for Home's own
 * days (always shown since ADS_TODAY was retired, 11 Dec 2026). Folded each time the page opens: GET /api/ads/funnel is asked only once it is
 * opened, one request per brand. Platform figures are never added across brands (as on GET /api/ads/company), so on All
 * each brand's funnel shows on its own, side by side.
 */
export function AdFunnelTile({ brand, brands, from, to, sub }) {
    const [open, setOpen] = useState(false);
    const shown = brand === 'all' ? brands : brands.filter((b) => b.id === brand);
    return (<Card title="Ad funnel" sub={sub}
      actions={<Button size="sm" variant="ghost" icon={open ? 'arrowUp' : 'chevronDown'} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Show'}</Button>}>
      {open ? (<div className="layout-grid">
        {shown.map((b) => <BrandFunnel key={b.id} brand={b.id} label={shown.length > 1 ? b.short ?? b.name : null} from={from} to={to}
          className={shown.length > 1 ? 'span-6' : 'span-12'}/>)}
      </div>) : null}
    </Card>);
}

/** One brand's Meta and Google funnels from impression to purchase, against the days before. */
function BrandFunnel({ brand, label, from, to, className }) {
    const q = useApi(`/ads/funnel${qs({ brand, platform: 'all', from, to })}`);
    const tip = 'Each step and the share that came through from the step before. A step in red lost more people than before.';
    return (<div className={className}>
      <AdsGate query={q} rows={4}>
        {(d) => (<>
          {d.meta ? (<div title={tip}><div className="small muted" style={{ marginBottom: 6 }}>{label ? `${label} · ` : ''}Meta{d.compare ? ` · vs ${d.compare.label}` : ''}</div>
            <FunnelSteps steps={d.meta.steps}/></div>) : null}
          {d.google ? (<div title={d.google.note}><div className="small muted" style={{ marginBottom: 6 }}>{label ? `${label} · ` : ''}Google</div>
            <FunnelSteps steps={d.google.steps}/></div>) : null}
        </>)}
      </AdsGate>
    </div>);
}
