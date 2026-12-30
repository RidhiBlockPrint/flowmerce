'use client';
/* The CRO Overview's pieces (views/Cro.jsx, Overview tab), design A2: the 14-day strip, the orders blocks, the
 * conversion gauge, visits by day and the shopper journey (the "Net sales by day" chart was removed on
 * 16 Dec 2026 at the owner's request). Colours are the content calendar's
 * lanes (.lane-* in globals.css), so a colour means the same here as on the calendar: green good, saffron usual or
 * an event, red a drop, blue this period. Every figure comes from /api/cro/...; these components only draw it.
 * Above Orders and Visits sit the Sales and Site health tiles (approved 2026-11-21), so the three columns end level
 * with the conversion card. */
import { useId, useLayoutEffect, useRef, useState } from 'react';
import { Icon } from './Icon';
import { CountUp } from './motion';
import { ExplainedError, Seg } from './cro';
import { Skeleton } from './ui';
import { BarList, LineChart } from './charts';
import { fmtCompact, fmtDay, fmtInt } from '../lib/format';
import { RATING, VITALS, plainVital, HOUR_DAYS, conversionBand, conversionScale, fmtHour, groupStrip, hourRows, hourTime, journeyAnswer, money, pct, rangeDays, readable, stripReady, seriesOf } from '../lib/cro';

/** Where the Visits note sits over a bar at `x`% across: from the left edge for bars in the left half, from the right
 *  edge for the rest, so on a narrow phone card its minimum width never pushes it past the card (owner, 8 Dec 2026). */
const tipSide = (x) => (x <= 50 ? { left: `${Math.max(0, x - 15)}%` } : { right: `${Math.max(0, 85 - x)}%` });

const weekday = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', { weekday: 'short', timeZone: 'UTC' });
const dayNum = (iso) => Number(iso.slice(8));
const arrow = (v) => `${v >= 0 ? '▲' : '▼'} ${Math.abs(v).toFixed(1)}%`;
const changeOf = (b) => (b && !b.too_early && b.change_pct !== null && b.change_pct !== undefined ? b.change_pct : null);

/** A metric block's change as a calendar-style chip (green up, red down), or "too early to compare". */
export function ChangeChip({ block, v = changeOf(block) }) {
    if (v === null || v === undefined) return <span className="muted xs" title="Below about 20 orders or 500 sessions a % change is mostly noise">too early to compare</span>;
    return <span className={`lane-chip ${v >= 0 ? 'lane-live' : 'lane-due'}`}>{arrow(v)}</span>;
}

/** A small "i" that holds the longer words, so a card keeps to a name, a number and one short line (owner, 17 Dec 2026:
 *  "they cannot understand ... make it easy like Meta ads"). Hover shows them; a click or tap opens them in the
 *  browser's own popover (as Creative Strategist's column notes), so phones get them too. Shared by the CRO pages. */
export function InfoMark({ text }) {
    const id = useId();
    const place = (e) => {
        if (e.newState !== 'open') return;
        const box = e.currentTarget;
        const at = document.querySelector(`[popovertarget="${id}"]`).getBoundingClientRect();
        box.style.left = `${Math.max(12, Math.min(at.left - 130, document.documentElement.clientWidth - 292))}px`;
        box.style.top = `${at.bottom + 8}px`;
        window.addEventListener('scroll', () => box.hidePopover(), { once: true, capture: true });
    };
    return (<><button type="button" className="cv-info ov-info" popoverTarget={id} title={text} aria-label={text}><Icon name="info" size="sm"/></button>
      <span id={id} popover="auto" className="cv-info-box ov-info-box" onBeforeToggle={place}>{text}</span></>);
}

/* ------------------------------------------------------------------ 14-day strip */
/**
 * The last 14 days as calendar tiles: orders, and a line coloured by how well the day converted. The chosen
 * day is dark; days inside a longer chosen range are outlined. Clicking a tile looks at that one day.
 */
const UNITS = [{ key: 'day', label: 'Day' }, { key: 'week', label: 'Week' }, { key: 'month', label: 'Month' }];

/** The strip's own Day / Week / Month switch, beside its title (it does not change the chosen dates). */
export const UnitSwitch = ({ unit, onUnit }) => (onUnit ? <Seg label="Show the strip by" options={UNITS} value={unit} onChange={onUnit}/> : null);

export function DayStrip({ days, startsOn, from, to, scale, onPick, unit = 'day', today, onUnit }) {
    const box = useRef(null);
    // On a narrow screen the strip scrolls sideways: start at the newest days, as the calendar does.
    useLayoutEffect(() => { if (box.current) box.current.scrollLeft = box.current.scrollWidth; }, [days.length, unit]);
    if (!days.length) return null;
    if (!stripReady(startsOn, unit, today)) return <Skeleton h={88} r={12}/>;
    if (unit !== 'day') return <PeriodStrip days={days} from={from} to={to} unit={unit} today={today} onPick={onPick} onUnit={onUnit} box={box}/>;
    return (<div className="ov-strip-wrap">
      <div className="ov-strip-head">
        <div className="row" style={{ gap: 12 }}><b>Last 14 days</b><UnitSwitch unit="day" onUnit={onUnit}/></div>
        <div className="row" style={{ gap: 6 }}>
          <span className="lane-chip lane-live">Converted well</span><span className="lane-chip lane-event">Usual</span><span className="lane-chip lane-due">Below usual</span>
        </div>
      </div>
      <div className="ov-strip" role="group" aria-label="Pick a day" ref={box}>
        {days.map((d) => {
            const one = from === to && d.date === from;
            const inRange = !one && d.date >= from && d.date <= to;
            const band = conversionBand(d.cvr, scale);
            return (<button key={d.date} type="button" className={`ov-day${one ? ' sel' : ''}${inRange ? ' in' : ''}`} aria-pressed={one}
              onClick={() => onPick(d.date)} title={`${weekday(d.date)} ${fmtDay(d.date)}: ${fmtInt(d.orders)} orders${d.cvr !== null ? `, ${pct(d.cvr)} converted` : ''}`}>
              <span className="w">{weekday(d.date)}</span>
              <span className="n">{dayNum(d.date)}</span>
              <span className="o">{fmtInt(d.orders)} orders</span>
              <span className={`ov-day-bar ${band ? `z-${band}` : 'z-none'}`}/>
            </button>);
        })}
      </div>
    </div>);
}

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monDay = (iso) => `${MON[Number(iso.slice(5, 7)) - 1]} ${Number(iso.slice(8))}`;

/**
 * The strip by week or month: orders per period, the change against the period before (week on week, month on month),
 * and a line coloured by how well the period converted against the other periods shown. The unfinished current period
 * is compared with the same days of the one before. Clicking a tile looks at that week or month.
 */
function PeriodStrip({ days, from, to, unit, today, onPick, onUnit, box }) {
    const periods = groupStrip(days, unit, today);
    const scale = conversionScale(periods.map((p) => p.cvr));
    const word = unit === 'week' ? 'week' : 'month';
    const name = (p) => (unit === 'week' ? `Week of ${monDay(p.from)}` : `${MON[Number(p.from.slice(5, 7)) - 1]} ${p.from.slice(0, 4)}`);
    return (<div className="ov-strip-wrap">
      <div className="ov-strip-head">
        <div className="row" style={{ gap: 12 }}>
          <b>Last {periods.length} {word}s <span className="muted small" style={{ fontWeight: 500 }}>· orders {word} on {word}</span></b>
          <UnitSwitch unit={unit} onUnit={onUnit}/>
        </div>
        <div className="row" style={{ gap: 6 }} title={`Conversion against the other ${word}s shown`}>
          <span className="lane-chip lane-live">Converted well</span><span className="lane-chip lane-event">Usual</span><span className="lane-chip lane-due">Below usual</span>
        </div>
      </div>
      <div className="ov-strip" role="group" aria-label={`Pick a ${word}`} ref={box} style={{ gridTemplateColumns: `repeat(${periods.length}, minmax(84px, 1fr))` }}>
        {periods.map((p) => {
            const one = from === p.from && to === p.to;
            const inRange = !one && p.from <= to && p.to >= from;
            const band = conversionBand(p.cvr, scale);
            const c = p.compared;
            const days = c ? `${c.days} complete ${c.days === 1 ? 'day' : 'days'}` : '';
            const change = p.change === null ? (p.partial ? ' (no complete day to compare yet)' : '')
                : c ? `; its first ${days} (${fmtInt(c.now)}) ${arrow(p.change)} vs the same days of the ${word} before (${fmtInt(p.base)})`
                    : `, ${arrow(p.change)} vs the ${word} before (${fmtInt(p.base)})`;
            const tip = `${name(p)} (${fmtDay(p.from)} – ${fmtDay(p.to)}${p.partial ? ', so far' : ''}): ${fmtInt(p.orders)} orders`
                + `${change}${p.cvr !== null ? `, ${pct(p.cvr)} converted` : ''}`;
            return (<button key={p.from} type="button" className={`ov-day${one ? ' sel' : ''}${inRange ? ' in' : ''}`} aria-pressed={one}
              onClick={() => onPick(p.from, p.to, unit)} title={tip}>
              <span className="w">{p.partial ? `This ${word}` : unit === 'week' ? 'Week of' : p.from.slice(0, 4)}</span>
              <span className="n">{unit === 'week' ? monDay(p.from) : MON[Number(p.from.slice(5, 7)) - 1]}</span>
              <span className="o">{fmtInt(p.orders)} orders</span>
              <span className={`c ${p.change === null ? '' : p.change >= 0 ? 'chg-up' : 'chg-down'}`}>{p.change === null ? '—' : arrow(p.change)}</span>
              <span className={`ov-day-bar ${band ? `z-${band}` : 'z-none'}`}/>
            </button>);
        })}
      </div>
    </div>);
}

/**
 * Weeks or months as tiles, for pages other than CRO (Ads Overview, Home): `periods` from groupStrip, `lines(p)` the
 * figures under the date, `band(p)` the bar colour ('high', 'mid', 'low' or null), `tip(p)` the hover text. With
 * `onPick` a tile picks its week or month; without it the tiles only show. The change is against the period before.
 */
export function PeriodTiles({ title, legend, unit, onUnit, periods, from, to, onPick, lines, band, tip }) {
    const box = useRef(null);
    useLayoutEffect(() => { if (box.current) box.current.scrollLeft = box.current.scrollWidth; }, [periods.length, unit]);
    const word = unit === 'week' ? 'week' : 'month';
    return (<div className="ov-strip-wrap">
      <div className="ov-strip-head">
        <div className="row" style={{ gap: 12 }}>
          <b>Last {periods.length} {word}s <span className="muted small" style={{ fontWeight: 500 }}>· {title} {word} on {word}</span></b>
          <UnitSwitch unit={unit} onUnit={onUnit}/>
        </div>
        {legend}
      </div>
      {periods.length ? (<div className="ov-strip" role="group" aria-label={onPick ? `Pick a ${word}` : `${title} by ${word}`} ref={box}
        style={{ gridTemplateColumns: `repeat(${periods.length}, minmax(84px, 1fr))` }}>
        {periods.map((p) => {
            const one = !!onPick && from === p.from && to === p.to;
            const inRange = !one && !!from && p.from <= to && p.to >= from;
            const b = band(p);
            const Tag = onPick ? 'button' : 'div';
            return (<Tag key={p.from} {...(onPick ? { type: 'button', 'aria-pressed': one, onClick: () => onPick(p.from, p.to, unit) } : {})}
              className={`ov-day${one ? ' sel' : ''}${inRange ? ' in' : ''}${onPick ? '' : ' still'}`} title={tip(p)}>
              <span className="w">{p.partial ? `This ${word}` : unit === 'week' ? 'Week of' : p.from.slice(0, 4)}</span>
              <span className="n">{unit === 'week' ? monDay(p.from) : MON[Number(p.from.slice(5, 7)) - 1]}</span>
              {lines(p).map((l, i) => <span key={i} className="o">{l}</span>)}
              <span className={`c ${p.change === null ? '' : p.change >= 0 ? 'chg-up' : 'chg-down'}`}>{p.change === null ? '—' : arrow(p.change)}</span>
              <span className={`ov-day-bar ${b ? `z-${b}` : 'z-none'}`}/>
            </Tag>);
        })}
      </div>) : <div className="muted small">No figures for these {word}s yet.</div>}
    </div>);
}

/** The hover text's change part for a period from groupStrip: against the whole period before, or, for the unfinished
 * one, its complete days against the same days before. `fmt` formats the compared figure. */
export function changeText(p, word, fmt) {
    if (p.change === null) return p.partial ? ' (no complete day to compare yet)' : '';
    const c = p.compared;
    return c ? `; its first ${c.days} complete ${c.days === 1 ? 'day' : 'days'} (${fmt(c.now)}) ${arrow(p.change)} vs the same days of the ${word} before (${fmt(p.base)})`
        : `, ${arrow(p.change)} vs the ${word} before (${fmt(p.base)})`;
}
export const periodName = (p, unit) => (unit === 'week' ? `Week of ${monDay(p.from)}` : `${MON[Number(p.from.slice(5, 7)) - 1]} ${p.from.slice(0, 4)}`);

/* ------------------------------------------------------------------ orders */
/** Orders for the chosen days, and the last 7 days as columns of blocks (one block per `unit` orders). */
export function OrdersCard({ block, days }) {
    const last = days.slice(-7);
    const max = Math.max(1, ...last.map((d) => d.orders || 0));
    const unit = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].find((u) => max / u <= 10) ?? Math.ceil(max / 10);
    return (<section className="card ov-card" aria-labelledby="ov-orders">
      <div className="ov-card-head"><h2 id="ov-orders">Orders <InfoMark text={`Orders placed in the chosen days. The blocks are the last ${last.length} days, the last one dark; 1 block is about ${fmtInt(unit)} ${unit === 1 ? 'order' : 'orders'}.`}/></h2></div>
      <div className="ov-orders">
        <div>
          <div className="ov-big num">{block?.value === null || block?.value === undefined ? '—' : <CountUp value={fmtInt(block.value)}/>}</div>
          <div style={{ marginTop: 8 }}><ChangeChip block={block}/></div>
          {changeOf(block) !== null ? <div className="muted xs" style={{ marginTop: 4 }}>{block.baseline_label}</div> : null}
        </div>
        <div>
          <div className="ov-blocks" aria-label={`Orders per day, last ${last.length} days`}>
            {last.map((d, i) => (<div key={d.date} className={`ov-bcol${i === last.length - 1 ? ' now' : ''}`} title={`${weekday(d.date)} ${fmtDay(d.date)}: ${fmtInt(d.orders)} orders`}>
              {Array.from({ length: Math.round((d.orders || 0) / unit) }, (_, j) => <span key={j} className="ov-blk" style={{ animationDelay: `${i * 40 + j * 25}ms` }}/>)}
            </div>))}
          </div>
          <div className="ov-bdays">{last.map((d) => <span key={d.date}>{weekday(d.date).slice(0, 1)}</span>)}</div>
        </div>
      </div>
    </section>);
}

/* ------------------------------------------------------------------ conversion gauge */
/**
 * Conversion on a half-circle: the outer arc shows the store's own bands over recent weeks (below usual, usual,
 * strong), the inner arc the chosen days' rate, and a tick the average. Below: revenue, average order and, for
 * complete days, revenue per session.
 */
export function GaugeCard({ value, scale, single, revenue, aov, perVisit }) {
    const cx = 160, cy = 170, R = 136, r = 112;
    const t = (v) => (scale ? Math.max(0, Math.min(1, (v - scale.lo) / (scale.hi - scale.lo || 1))) : 0);
    const pt = (rad, tt) => { const a = Math.PI * (1 - tt); return [cx + rad * Math.cos(a), cy - rad * Math.sin(a)]; };
    const arc = (rad, t0, t1) => { const a = pt(rad, t0), b = pt(rad, t1); return `M${a[0].toFixed(2)},${a[1].toFixed(2)} A${rad},${rad} 0 0 1 ${b[0].toFixed(2)},${b[1].toFixed(2)}`; };
    const has = value !== null && value !== undefined;
    const gap = 0.012;
    const k = has ? pt(r, t(value)) : null;
    const a1 = scale ? pt(R - 13, t(scale.avg)) : null, a2 = scale ? pt(R + 13, t(scale.avg)) : null;
    // Owner 2026-11-24: no sentences under the rate; only say why there is no rate (today is not complete yet).
    const note = has ? null : 'Shopify reports visits for complete days only, so today has no conversion yet.';
    return (<div className="ov-halo">
      <section className="card ov-card" aria-labelledby="ov-conv">
        <div className="ov-card-head"><h2 id="ov-conv" className="serif ov-serif">Store conversion</h2></div>
        <div className="ov-gauge">
          <svg viewBox="0 0 320 190" role="img" aria-label={has ? `Conversion ${pct(value)}${scale ? `; recent average ${pct(scale.avg)}` : ''}` : 'Conversion not available yet'}>
            {scale ? (<>
              <path d={arc(R, 0, t(scale.low) - gap)} className="ov-zone z-low"/>
              <path d={arc(R, t(scale.low) + gap, t(scale.high) - gap)} className="ov-zone z-mid butt"/>
              <path d={arc(R, t(scale.high) + gap, 1)} className="ov-zone z-high"/>
            </>) : <path d={arc(R, 0, 1)} className="ov-zone z-none"/>}
            <path d={arc(r, 0, 1)} className="ov-track"/>
            {has && t(value) > 0.005 ? <path d={arc(r, 0, t(value))} className="ov-prog"/> : null}
            {a1 ? <line x1={a1[0]} y1={a1[1]} x2={a2[0]} y2={a2[1]} className="ov-avg-tick"/> : null}
            {k ? <circle cx={k[0]} cy={k[1]} r="7" className="ov-knob"/> : null}
          </svg>
          {k ? <span className="ov-gchip" style={{ left: `${(k[0] / 320) * 100}%`, top: `${(k[1] / 190) * 100}%` }}><span className="dot"/>{single ? 'This day' : 'Chosen days'}</span> : null}
          <div className="ov-gmid">
            <div className="ov-big num" style={{ fontSize: 38 }}>{has ? <CountUp value={pct(value)}/> : '—'}</div>
          </div>
        </div>
        {scale ? <div className="ov-gends"><span>{pct(scale.lo, 1)}</span><span>┃ average {pct(scale.avg)}</span><span>{pct(scale.hi, 1)}</span></div> : null}
        {scale ? (<div className="row" style={{ justifyContent: 'center', gap: 6, marginTop: 10 }}>
          <span className="lane-chip lane-due" title={`Under ${pct(scale.low)}`}>Below usual</span>
          <span className="lane-chip lane-event" title={`${pct(scale.low)} to ${pct(scale.high)}`}>Usual</span>
          <span className="lane-chip lane-live" title={`${pct(scale.high)} or more`}>Strong</span>
        </div>) : null}
        {note ? <p className="muted small" style={{ textAlign: 'center', margin: '10px 0 0' }}>{note}</p> : null}
        <div className="ov-wells">
          <div className="ov-well"><span className="lbl">Revenue</span><b className="num">{revenue?.value === null || revenue?.value === undefined ? '—' : <CountUp value={money(revenue.value, 'USD', 0)}/>}</b><ChangeChip block={revenue}/></div>
          <div className="ov-well"><span className="lbl">Average order</span><b className="num">{aov?.value === null || aov?.value === undefined ? '—' : <CountUp value={money(aov.value)}/>}</b><ChangeChip block={aov}/></div>
          {perVisit?.value !== null && perVisit?.value !== undefined ? (<div className="ov-well wide" title="Revenue ÷ visits, complete days only">
            <span className="lbl">Revenue per session</span><b className="num"><CountUp value={money(perVisit.value)}/></b><ChangeChip block={perVisit}/></div>) : null}
        </div>
      </section>
    </div>);
}

/* ------------------------------------------------------------------ visits by day */
/** Visits per day as bars coloured by how well each day converted; pointing at a bar shows the day's figures. */
export function VisitsCard({ trend, total, baseTotal, scale, from, to }) {
    // Picking several days (or a week or month tile) shows exactly those days; 14D / 28D still show the days ending
    // on the last chosen day (owner, 7 Dec 2026).
    const chosen = from && to && from < to;
    const [span, setSpan] = useState(chosen ? 'chosen' : 14);
    const [hover, setHover] = useState(null);
    const rows = span === 'chosen' ? trend.filter((r) => r.date >= from && r.date <= to) : trend.slice(-span);
    const spans = [...(chosen ? [{ key: 'chosen', label: `${rangeDays(from, to)}D`, title: 'The chosen days' }] : []), { key: 14, label: '14D' }, { key: 28, label: '28D' }];
    const max = Math.max(1, ...rows.map((r) => r.sessions || 0));
    let busiest = 0;
    rows.forEach((r, i) => { if ((r.sessions || 0) > (rows[busiest]?.sessions || 0)) busiest = i; });
    const show = hover ?? (rows.length ? busiest : null);
    const s = show !== null ? rows[show] : null;
    const ch = total?.sessions !== undefined && baseTotal?.sessions ? ((total.sessions - baseTotal.sessions) / baseTotal.sessions) * 100 : null;
    return (<section className="card ov-card" aria-labelledby="ov-visits">
      <div className="ov-card-head">
        <h2 id="ov-visits">Sessions by day <InfoMark text="Store sessions from every channel, complete days only. Colour: the day's conversion rate."/></h2>
        <Seg label="Days shown" options={spans} value={span} onChange={(v) => { setSpan(v); setHover(null); }}/>
      </div>
      <div className="row" style={{ gap: 6, marginBottom: 4 }}>
        <span className="ov-big num" style={{ fontSize: 26 }}>{total?.sessions !== undefined ? <CountUp value={fmtInt(total.sessions)}/> : '—'}</span>
        <ChangeChip v={ch}/>
      </div>
      {rows.length ? (<>
        <div className="ov-vbars" onMouseLeave={() => setHover(null)}>
          {rows.map((r, i) => (<span key={r.date} className={`ov-vbar z-${conversionBand(r.conversion_rate, scale) ?? 'none'}${i === show ? ' on' : ''}`}
            style={{ height: `${((r.sessions || 0) / max) * 100}%` }} onMouseEnter={() => setHover(i)}/>))}
          {s ? (<div className="ov-vtip" style={tipSide(((show + 0.5) / rows.length) * 100)}>
            <b>{weekday(s.date)} {fmtDay(s.date)}</b>
            {fmtInt(s.sessions)} sessions{hover === null ? ', the busiest day' : ''}<br/>Conversion rate {pct(s.conversion_rate)} · {fmtInt(s.completed_checkout)} orders
          </div>) : null}
        </div>
        <div className="ov-vdays">{rows.map((r, i) => <span key={r.date}>{rows.length <= 14 || (rows.length - 1 - i) % 4 === 0 ? weekday(r.date).slice(0, 1) : ''}</span>)}</div>
      </>) : <div className="muted small">No complete day in this range yet.</div>}
    </section>);
}

/* ------------------------------------------------------------------ side tiles (above Orders and Visits) */
const MONEY_PARTS = [
    { key: 'net', name: 'Net sales', color: 'var(--info)' },
    { key: 'returns', name: 'Returns', color: '#eaa39a' },
    { key: 'discounts', name: 'Discounts', color: 'var(--saffron)' },
];

/** Total sales for the chosen days against the comparison, and a ring of where the gross sales went (net sales,
 * returns, discounts), from the Sales tab's breakdown. */
export function SalesTile({ q, onOpen }) {
    const d = q.data;
    const row = (k) => d?.rows?.find((r) => r.key === k);
    const total = row('total');
    const gross = row('gross')?.value || 0;
    const parts = MONEY_PARTS.map((m) => ({ ...m, value: Math.max(0, row(m.key)?.value || 0) }));
    const C = 2 * Math.PI * 46;
    let at = 0;
    const arcs = gross ? parts.filter((x) => x.value).map((x) => {
        const len = (x.value / gross) * C;
        const a = { ...x, dash: `${Math.max(len - 2, 0.5)} ${C}`, off: -at };
        at += len;
        return a;
    }) : [];
    const tax = row('tax')?.value || 0;
    return (<section className="card ov-card ov-tile" aria-labelledby="ov-sales-tile">
      <div className="ov-card-head"><h2 id="ov-sales-tile" className="serif ov-serif">Sales</h2>{d ? <span className="muted xs">{d.baseline_label}</span> : null}</div>
      {q.error ? <ExplainedError error={q.error} onRetry={q.reload}/> : !total ? <div className="muted small">No sales figures for these days.</div> : (<>
        <div className="row" style={{ gap: 8 }}>
          <span className="ov-big num" style={{ fontSize: 28 }}><CountUp value={money(total.value, 'USD', 0)}/></span>
          {total.too_early ? <span className="muted xs">too early to compare</span> : <ChangeChip v={total.change_pct ?? null}/>}
        </div>
        <div className="muted xs">total sales · net {money(row('net')?.value ?? 0, 'USD', 0)}{tax ? ` + tax ${money(tax, 'USD', 0)}` : ''}{row('shipping')?.value ? ` + shipping ${money(row('shipping').value, 'USD', 0)}` : ''}</div>
        {gross ? (<div className="ov-money">
          <svg viewBox="0 0 120 120" role="img" aria-label={`Of ${money(gross, 'USD', 0)} gross sales: ${parts.map((x) => `${x.name.toLowerCase()} ${pct((x.value / gross) * 100, 0)}`).join(', ')}`}>
            <circle cx="60" cy="60" r="46" fill="none" stroke="var(--line-2)" strokeWidth="16"/>
            {arcs.map((a, i) => <circle key={a.key} className="ring-arc" style={{ animationDelay: `${i * 70}ms` }} cx="60" cy="60" r="46" fill="none" stroke={a.color} strokeWidth="16"
              strokeDasharray={a.dash} strokeDashoffset={a.off} transform="rotate(-90 60 60)"><title>{`${a.name}: ${money(a.value, 'USD', 0)}`}</title></circle>)}
            <text x="60" y="56" textAnchor="middle" className="ov-money-sub">gross</text>
            <text x="60" y="73" textAnchor="middle" className="ov-money-num">{money(gross, 'USD', 0)}</text>
          </svg>
          <div className="ov-money-lg">{parts.map((x) => (<div key={x.key}><i style={{ background: x.color }}/><span>{x.name}</span><b className="num">{pct((x.value / gross) * 100, 1)}</b></div>))}</div>
        </div>) : null}
        <button type="button" className="link-btn ov-tile-link" onClick={onOpen}>Where the gross sales went · Sales tab →</button>
      </>)}
    </section>);
}

/** Mobile page speed (LCP, INP, CLS at the 75th percentile, each with its share of good page loads as a ring, named in
 * plain words: owner, 11 Dec 2026) and site search, for the latest days Shopify has published: it publishes them 1-2 days late, so this tile always reads
 * the 7 days ending two days ago, whatever range the page shows. */
export function HealthTile({ q, onOpen }) {
    const d = q.data;
    const devices = d?.devices ?? {};
    const name = devices.Mobile ? 'Mobile' : Object.keys(devices)[0];
    const dev = name ? devices[name] : null;
    const ratings = dev ? VITALS.map((v) => dev[v.key]?.rating).filter(Boolean) : [];
    const worst = ratings.includes('poor') ? 'poor' : ratings.includes('needs_improvement') ? 'needs_improvement' : ratings.length ? 'good' : null;
    const R = 2 * Math.PI * 26;
    const sr = d?.search;
    return (<section className="card ov-card ov-tile" aria-labelledby="ov-health-tile">
      <div className="ov-card-head"><h2 id="ov-health-tile" className="serif ov-serif">Site health <InfoMark text="How fast the store is on phones for most visits (3 in 4 are at least this fast). Page shows: until the main photo or headline is on screen. Reacts to a tap: how long a tap takes to answer. Page jumps: how much the page moves while loading. Each ring is the share of visits Google rates good; its colour is the rating. Shopify publishes these 1-2 days late, so the tile shows the 7 days ending two days ago. (Google's names: LCP, INP, CLS.)"/></h2>
        {worst ? <span className={`lane-chip ${RATING[worst].lane}`}>{worst === 'good' ? 'All good' : RATING[worst].label}</span> : null}</div>
      {q.error ? <ExplainedError error={q.error} onRetry={q.reload}/> : !d ? null : !dev || !d.speed_available ? (
        <div className="muted small">{d.late_note || 'Shopify has no page speed figures for these days yet.'}</div>
      ) : (<>
        <div className="muted xs">{name === 'Mobile' ? 'Speed on phones' : `${name} page speed`} · {fmtDay(d.from)} – {fmtDay(d.to)}</div>
        <div className="ov-vitals">
          {VITALS.map((v) => {
              const m = dev[v.key] ?? {};
              const share = m.good_share ?? 0;
              const r = RATING[m.rating];
              const tone = m.rating === 'good' ? 'var(--z-high)' : m.rating === 'poor' ? 'var(--z-low)' : 'var(--z-mid)';
              return (<div key={v.key} title={v.help}>
                <svg viewBox="0 0 64 64" role="img" aria-label={`${v.label}: ${plainVital(v.key, m.p75, m.rating)}, ${pct(share, 0)} of visits good`}>
                  <circle cx="32" cy="32" r="26" fill="none" stroke="var(--line-2)" strokeWidth="7"/>
                  <circle className="ring-arc" cx="32" cy="32" r="26" fill="none" stroke={tone} strokeWidth="7" strokeLinecap="round"
                    strokeDasharray={`${(R * share) / 100} ${R}`} transform="rotate(-90 32 32)"/>
                  <text x="32" y="36" textAnchor="middle" className="ov-vital-pct">{pct(share, 0)}</text>
                </svg>
                <span className="k">{v.short}<span className="v num">{plainVital(v.key, m.p75, m.rating)}</span></span>
                {r ? <span className="sr-only">{r.label}</span> : null}
              </div>);
          })}
        </div>
        {sr && sr.share_of_sessions ? (<div className="ov-search" title={`${pct(sr.share_of_sessions, 1)} of visits used site search`}>
          {sr.searcher_conversion_rate !== null ? <>Shoppers who searched: <b className="num">{pct(sr.searcher_conversion_rate)}</b> bought · others {pct(sr.non_searcher_conversion_rate)}</> : 'Shoppers who searched made no order yet'}</div>) : null}
      </>)}
      <button type="button" className="link-btn ov-tile-link" onClick={onOpen}>Site health →</button>
    </section>);
}

/* ------------------------------------------------------------------ journey */
// Meta Ads names (owner, 17 Dec 2026: "easy language, same as Meta ads"); the share under each is of the step before.
const STEPS = [
    { k: 'v', label: 'Sessions', lane: 'lane-research', value: (t) => t.sessions, prev: () => null },
    { k: 'c', label: 'Add to cart', lane: 'lane-draft', value: (t) => t.added_to_cart, prev: (t) => t.sessions, of: 'of sessions' },
    { k: 'k', label: 'Checkout', lane: 'lane-event', value: (t) => t.reached_checkout, prev: (t) => t.added_to_cart, of: 'of carts' },
    { k: 'p', label: 'Purchases', lane: 'lane-live', value: (t) => t.completed_checkout, prev: (t) => t.reached_checkout, of: 'of checkouts' },
];

/** The share of the step before as a percentage with one decimal ("7.5%"), as the bar shows it. */
export const stepShare = (v, p) => (p ? pct(Math.max(0, Math.min(1, v / p)) * 100, 1) : null);

/** What the journey's figures are, behind its info mark. */
const JOURNEY_INFO = "Shopify's figures for all visitors. Ads Manager counts only visitors from ads, so its numbers are different. Each %: the share of the step before. Impressions: Google search and Meta ad showings; came to store: Google clicks and Meta landing page views, out of impressions.";
/** The shopper journey (30 Dec 2026: "clean and structured"): the answer in one line, then a box per step,
 * every box with the same four lines (name, count, share with its bar, one short note) so they line up. Red marks only the
 * step that loses the most people. With `seen` (/api/cro/journey-seen) an Impressions box comes first, dashed because it
 * is before the store; how it splits between Google and Meta is behind the title's info mark. `actions` is the "See full
 * funnel" link. `sub` makes it Home's small one (owner, 19 Dec 2026): that line under the title, and only a name, a count
 * and a share in each block. No visits: nothing is shown. */
export function JourneyCard({ t, seen, actions, sub }) {
    if (!t || !t.sessions) return null;
    const small = !!sub;
    const five = seen?.on ? ' five' : '';
    const head = (<div className="ov-card-head" style={{ flexWrap: 'wrap', marginBottom: small ? 4 : undefined }}><h2 id="ov-journey">Shopper journey <InfoMark text={JOURNEY_INFO + (seen?.on ? ` ${seenDetail(seen)}` : '')}/></h2>{actions}</div>);
    if (small)
        return (<section className="card ov-card" aria-labelledby="ov-journey">
          {head}
          <p className="muted ov-journey-sub">{sub}{seen ? ` · ${seen.sources.map((x) => seenSourceText(x, seen)).join(' · ')}` : ''}</p>
          <div className={`ov-steps${five}`} role="list">
            {seen?.on ? <SmallStep label="Impressions" lane="lane-research" count={seenCount(seen)} share={seenShare(seen)} of="came to store"/> : null}
            {STEPS.map((s) => <SmallStep key={s.k} label={s.label} lane={s.lane} count={fmtInt(s.value(t))} share={stepShare(s.value(t), s.prev(t))} of={s.of}/>)}
          </div>
        </section>);
    const answer = journeyAnswer(t);
    return (<section className="card ov-card ov-journey" aria-labelledby="ov-journey">
      {head}
      <p className="ov-journey-answer">{answer.text}{answer.loss ? <> <b>{answer.loss}</b></> : null}</p>
      <div className="ov-steps-wrap">
        <div className={`ov-steps${five}`} role="list">
          {seen?.on ? <Step className=" before" label="Impressions" count={seenCount(seen)} share={seenShare(seen)} width={seen.click_rate} of="came to store" note={seenNote(seen)}/> : null}
          {STEPS.map((s) => {
              const v = s.value(t), p = s.prev(t);
              return (<Step key={s.k} className={s.k === answer.worst ? ' worst' : ''} label={s.label} count={fmtInt(v)}
                share={s.k === 'v' ? '100%' : stepShare(v, p)} width={s.k === 'v' ? 100 : p ? (v / p) * 100 : 0} of={s.of ?? 'of visits'}
                note={s.k === 'p' ? `${pct(t.conversion_rate)} of all visits` : `${fmtInt(answer.left[s.k])} left`}/>);
          })}
        </div>
      </div>
    </section>);
}

/** One box of the journey: always the same four lines; a share that cannot be worked out is a dash with an empty bar, so
 *  the lines still match the boxes beside it. */
function Step({ className, label, count, share, width, of, note }) {
    return (<div className={`ov-step${className}`} role="listitem">
      <span className="ov-step-name">{label}</span>
      <b className="num"><CountUp value={count}/></b>
      <span className="ov-step-pct"><b className="num">{share ?? '—'}</b> {of}</span>
      <span className="ov-step-bar" aria-hidden="true"><span style={{ width: `${Math.max(0, Math.min(100, width ?? 0))}%` }}/></span>
      <span className="ov-step-note">{note}</span>
    </div>);
}

/** One block of Home's small journey: a name, a count and a share. */
function SmallStep({ label, lane, count, share, of }) {
    return (<div className="ov-step" role="listitem">
      <span className={`lane-chip ${lane}`}>{label}</span>
      <span className="ov-step-top"><b className="num"><CountUp value={count}/></b>{share ? <span className="ov-step-pct"><b className="num">{share}</b> {of}</span> : null}</span>
    </div>);
}

/* The Impressions step: Google search and Meta ad showings on the chosen days, and the share that visited the store
 * (search clicks, ad landing page views). Google's figures come a few days late, so on "Yesterday" Google is "late",
 * never 0. */
const notInYet = (x, s) => x.key === 'search' && x.read && s.search_to && !x.impressions;
/** One source in a few words for the card ("Google late", "Meta 10.8K"); `full` gives the info mark's longer words
 *  ("Google (blog pages) not in yet"). */
export const seenSourceText = (x, s, full = false) => {
    const name = x.key === 'ads' ? 'Meta' : full && s.search_pages !== 'all' ? 'Google (blog pages)' : 'Google';
    if (!x.read) return `${name} not read`;
    if (notInYet(x, s)) return `${name} ${full ? 'not in yet' : 'late'}`;
    return `${name} ${fmtCompact(x.impressions)}`;
};
/** The info mark's words: each source in full, then up to which day Google has come in when it stops early. */
export const seenDetail = (s) => {
    const googleRead = s.sources.some((x) => x.key === 'search' && x.read);
    const late = s.search_to && googleRead ? ` Google comes 2-3 days late: in up to ${fmtDay(s.search_to)}.` : '';
    return `${s.sources.map((x) => seenSourceText(x, s, true)).join(' · ')}.${late}`;
};
/** The step's count: '—' when no source gave a figure (each not read, or Google not in yet), never a 0 that reads as
 *  "the store was not shown anywhere". */
export const seenCount = (s) => (s.sources.some((x) => x.read && !notInYet(x, s)) ? fmtInt(s.impressions) : '—');

/** The share of showings that led to a visit ("3.3%"), or null when it could not be worked out. */
const seenShare = (s) => (s.click_rate !== null ? pct(s.click_rate, 1) : null);
/** The box's note: "Before the store", or which source its count is still missing ("Google late"). */
export const seenNote = (s) => s.sources.filter((x) => !x.read || notInYet(x, s)).map((x) => seenSourceText(x, s)).join(' · ') || 'Before the store';

/* ------------------------------------------------------------------ top pages */
/** A change in points, signed and with one decimal ("+7.7 points"); '' when there is none to give. */
const pointsText = (v) => (v === null || v === undefined || Number.isNaN(v) ? '' : `${v > 0 ? '+' : ''}${Number(v).toFixed(1)} points`);
const BOUNCE_TEXT = { fontSize: 15 };
/** A landing page as people know it: the store's front page is "Homepage", not a bare "/" (owner, 17 Dec 2026). */
export const pageName = (path) => (path === '/' ? 'Homepage' : path);
/** "13 Dec" for one day, "16 Nov – 13 Dec" for more. */
const daysText = (from, to) => (from === to ? fmtDay(from) : `${fmtDay(from)} – ${fmtDay(to)}`);

/** The two lists of the Top pages table, with the answer's field each one shows. */
const PAGE_LISTS = [{ key: 'top', label: 'Most visited' }, { key: 'best', label: 'Best converting' }];
const PAGE_HEAD = { ...BOUNCE_TEXT, textAlign: 'right' };
const PAGE_NUM = { ...PAGE_HEAD, whiteSpace: 'nowrap' };
/** A change in points as a short green or red figure ("+0.4 pts"); a dash when there is none to give. */
const ChangeText = ({ v }) => (v === null || v === undefined ? <span className="muted">—</span>
    : <span style={{ color: v > 0 ? 'var(--ok)' : v < 0 ? 'var(--crit)' : 'var(--muted)' }}>{v > 0 ? '+' : ''}{Number(v).toFixed(1)}<span className="ov-pts"> pts</span></span>);

/**
 * Top pages (owner, 19 Dec 2026: one table in place of the "Bounce rate" and "Best pages now" cards): the five landing
 * pages with the most visits, or the five whose visitors bought most often (only pages with enough visits, chosen by the
 * server), with the same figures for both, and the store's bounce rate against the comparison above them. From
 * /api/cro/landing-bounce (two of the Landing pages tab's Shopify reads, shared with it), no request of its own.
 * On a phone each page's address has its own line above its figures (.ov-pages in globals.css).
 * Error strategy: the reports failing shows here with a Retry; the days before failing shows the pages without changes.
 */
export function TopPagesCard({ q, to, onOpen }) {
    const [list, setList] = useState('top');
    if (q.error) return <ExplainedError error={q.error} onRetry={q.reload}/>;
    const d = q.data;
    if (!d || !d.top?.length) return null;
    const a = d.all ?? {};
    const change = pointsText(a.bounce_change_pts);
    const rows = d[list] ?? [];
    return (<section className="card ov-card" aria-labelledby="ov-top-pages">
      <div className="ov-card-head" style={{ flexWrap: 'wrap' }}>
        <h2 id="ov-top-pages">Top pages <InfoMark text={`The pages where visitors land, complete days only. ${d.bounce_definition} Change: the conversion rate against the days before, in points. ▲ in red: bounce rate up ${d.bounce_flag_pts}+ points. Best converting: pages with at least ${fmtInt(d.min_sessions)} sessions.`}/></h2>
        <Seg label="Which pages" options={PAGE_LISTS} value={list} onChange={setList}/></div>
      {d.window && d.window.to !== to ? <p className="muted" style={{ ...BOUNCE_TEXT, margin: '0 0 8px' }}>{daysText(d.window.from, d.window.to)}{d.window.base_from ? ` vs ${daysText(d.window.base_from, d.window.base_to)}` : ''}</p> : null}
      {d.errors?.pages_prev ? <p style={{ ...BOUNCE_TEXT, margin: '0 0 8px' }}>No change shown: Shopify did not answer. Try again in a minute.</p> : null}
      <p style={{ ...BOUNCE_TEXT, margin: '0 0 10px' }}>
        Store bounce rate <b style={{ fontSize: 22 }}>{pct(a.bounce_rate, 1)}</b>
        {a.previous_bounce_rate !== null && a.previous_bounce_rate !== undefined ? <span className="muted"> · Before {pct(a.previous_bounce_rate, 1)}{change ? ` · ${change}` : ''}</span> : null}
      </p>
      {rows.length ? (<table className="ov-pages">
        <thead><tr>
          <th style={{ ...PAGE_HEAD, textAlign: 'left' }}>Page</th>
          <th style={PAGE_HEAD}>Sessions</th><th style={PAGE_HEAD}>Bounce rate</th><th style={PAGE_HEAD}>Add to cart rate</th><th style={PAGE_HEAD}>Conv. rate</th><th style={PAGE_HEAD}>Change</th>
        </tr></thead>
        <tbody>{rows.map((p) => (<tr key={p.path}>
          <td className="ov-page-path" style={BOUNCE_TEXT} title={p.path}>{pageName(p.path)}</td>
          <td className="num" style={PAGE_NUM}>{fmtInt(p.sessions)}</td>
          <td className={`num${p.bounce_flag ? ' down' : ''}`} style={PAGE_NUM} title={p.bounce_flag ? `Bounce ${pointsText(p.bounce_change_pts)}` : undefined}>{p.bounce_flag ? '▲' : ''}{pct(p.bounce_rate, 1)}</td>
          <td className="num" style={PAGE_NUM}>{pct(p.added_to_cart_rate, 1)}</td>
          <td className="num strong" style={PAGE_NUM}>{pct(p.conversion_rate, 1)}</td>
          <td className="num" style={PAGE_NUM}><ChangeText v={p.conversion_change_pts}/></td>
        </tr>))}</tbody>
      </table>) : <p style={{ ...BOUNCE_TEXT, margin: 0 }}>No page has {fmtInt(d.min_sessions)} sessions and a purchase in these days yet.</p>}
      {d.rose_count ? (<p style={{ ...BOUNCE_TEXT, margin: '12px 0 0' }}>
        <b>Bounce up {d.bounce_flag_pts}+ points:</b>{' '}
        {d.rose.map((p) => `${pageName(p.path)} (${pointsText(p.bounce_change_pts)})`).join(', ')}{d.rose_count > d.rose.length ? ` and ${d.rose_count - d.rose.length} more` : ''}
      </p>) : null}
      <button type="button" className="link-btn ov-tile-link" style={{ fontSize: 15 }} onClick={onOpen}>All landing pages →</button>
    </section>);
}

/* ------------------------------------------------------------------ best hours */
/** When people buy, as a graph (owner, 30 Dec 2026; it was a weekday by hour grid): one bar per hour of the day over the
 * last 28 complete days in store time, coloured against the average (the dashed line), with the best and the worst time
 * above it. Pointing at an hour shows its figures. */
export function HoursCard({ q }) {
    const [pick, setPick] = useState('all');
    const [hover, setHover] = useState(null);
    if (q.error) return <ExplainedError error={q.error} onRetry={q.reload}/>;
    const d = q.data;
    if (!d) return null;
    const byOrders = d.metric === 'orders';
    const { average, hours } = hourRows(d, HOUR_DAYS.find((x) => x.key === pick).days);
    const text = (v) => (byOrders ? `${readableCount(v)} orders` : pct(v, 1));
    const max = Math.max(average, ...hours.map((h) => h.value ?? 0)) || 1;
    const times = [{ key: 'best', label: 'Best time', at: hourTime(hours, 1) }, { key: 'worst', label: 'Worst time', at: hourTime(hours, -1) }].filter((x) => x.at);
    const span = (x) => `${fmtHour(x.from)}–${fmtHour(x.to)}`;
    const s = hover === null ? null : hours[hover];
    const info = `Last ${d.days} complete days, store time. ${byOrders ? 'Orders placed in each hour; for the best and worst time, orders per hour.' : 'Conversion rate in each hour: orders out of 100 sessions. An hour with too few sessions has no bar.'} Around average: within 15% of it.`;
    return (<section className="card ov-card ov-hours-card" aria-labelledby="ov-hours">
      <div className="ov-card-head" style={{ flexWrap: 'wrap' }}><h2 id="ov-hours">Best hours to sell <InfoMark text={info}/></h2>
        <Seg label="Which days" options={HOUR_DAYS} value={pick} onChange={(v) => { setPick(v); setHover(null); }}/></div>
      {d.note ? <div className="muted xs" style={{ marginBottom: 8 }}>{d.note}</div> : null}
      {times.length ? (<>
        <div className="hr-times">{times.map((x) => (<div key={x.key} className={`hr-time ${x.key}`}>
          <span>{x.label}</span><b className="num">{span(x.at)}</b><span className="num">{text(x.at.value)}{byOrders ? ' an hour' : ' buy'}</span></div>))}</div>
        <div className="hr-plot" role="img" onMouseLeave={() => setHover(null)}
          aria-label={`${byOrders ? 'Orders' : 'Conversion rate'} by hour of the day. ${times.map((x) => `${x.label} ${span(x.at)}, ${text(x.at.value)}`).join('. ')}. Average ${text(average)}.`}>
          <div className="hr-bars">
            {hours.map((h) => (<span key={h.hour} className={`hr-col${hover === h.hour ? ' on' : ''}`} onMouseEnter={() => setHover(h.hour)}>
              <span className={`hr-bar z-${h.band ?? 'none'}`} style={{ height: `${((h.value ?? 0) / max) * 100}%` }}/></span>))}
            <span className="hr-avg" style={{ bottom: `${(average / max) * 100}%` }}/>
            {s ? (<div className="ov-vtip" style={tipSide(((hover + 0.5) / 24) * 100)}>
              <b>{fmtHour(s.hour)}–{fmtHour((s.hour + 1) % 24)}</b>
              {byOrders ? `${fmtInt(s.orders)} orders` : <>{s.value === null ? 'Too few sessions for a rate' : `Conversion rate ${pct(s.value)}`}<br/>{fmtInt(s.orders)} orders · {fmtInt(s.sessions)} sessions</>}
            </div>) : null}
          </div>
          <span className="hr-avg-name" style={{ bottom: `${(average / max) * 100}%` }}>average<br/><b className="num">{byOrders ? readableCount(average) : pct(average, 1)}</b></span>
        </div>
        <div className="hr-axis">{hours.map((h) => <span key={h.hour}>{h.hour % 3 === 0 ? h.hour : ''}</span>)}</div>
        <div className="hr-key"><span><i className="z-high"/>Above average</span><span><i className="z-mid"/>Average</span><span><i className="z-low"/>Below average</span></div>
      </>) : <div className="muted small">Too few sessions to compare the hours yet.</div>}
    </section>);
}
/** A count with one decimal only when it has one: 12, 3.5. */
const readableCount = (v) => String(Math.round(v * 10) / 10);

/* ------------------------------------------------------------------ order value and channels */
/** Average order value by day (against the days before) and sales by sales channel, from Shopify's sales report. */
export function TrendsRow({ q }) {
    if (q.error) return <ExplainedError error={q.error} onRetry={q.reload}/>;
    const d = q.data;
    if (!d) return null;
    const prev = d.previous_aov.map((r, i) => ({ ...r, date: d.aov[i]?.date ?? r.date }));
    return (<section className="card ov-card" aria-labelledby="ov-aov">
      <div className="ov-card-head"><h2 id="ov-aov">Average order and channels <InfoMark text="Shopify's average order value per day (gross sales less discounts, per order), and total sales by sales channel."/></h2></div>
      {d.aov.length > 1 ? <LineChart ariaLabel="Average order value by day" height={170} yFormat={(v) => money(v, 'USD', 0)}
        series={[seriesOf(d.aov, 'aov', 'aov', 'Average order', 'var(--info)'), ...(prev.length ? [seriesOf(prev, 'aov', 'prev', 'Days before', 'var(--line)')] : [])]}/>
        : <div className="muted small">Needs at least two days.</div>}
      <div className="small strong mt-8">Sales by channel</div>
      <BarList format={(v) => money(v, 'USD', 0)} rows={d.channels.map((c) => ({ key: c.label, label: readable(c.label), value: c.total_sales, extra: `${pct(c.share_pct, 0)} · ${fmtInt(c.orders)} orders` }))}/>
    </section>);
}
