'use client';
/* CRO "Drop points" (owner, 7-8 Dec 2026): where visitors drop between being seen and buying, shown as step cards on
 * top and a page grid below (docs/plans/cro-drop-points.md section 5). Every figure and every "worse than usual" mark
 * comes from /api/cro/drop-points (modules/cro/drop_funnel.py); this file only lays it out. Words as Meta Ads says them
 * (owner, 17 Dec 2026): each card a name, one number, one short line and its verdict; the rest behind its info mark. */
import { fmtInt } from '../lib/format';
import { DROP_STATE, DROP_STEPS, DROP_VERDICT, DROP_WITNESSES, MEASURE_LABEL, VOTE_LABEL, lostText, measureText, ordersVsUsual, pct, seenSources, stakeText, stepInfo } from '../lib/cro';
import { Button, Card } from './ui';
import { Icon } from './Icon';
import { InfoMark } from './croOverview';

const STEP_KEYS = Object.keys(DROP_STEPS);

/** The funnel as cards: Seen, Visits, then one card per step, the step furthest below its usual outlined. */
export function StepCards({ funnel, searchPages, seenNotes }) {
    const lines = seenSources(searchPages).filter((l) => funnel.seen?.[l.key]);
    // Seen takes two columns only when both sources have figures, so no card is left half empty.
    return (<div className={`drop-steps${lines.length === 2 ? ' seen-wide' : ''}`}>
      <SeenCard seen={funnel.seen} lines={lines} notes={seenNotes ?? []}/>
      <VisitsCard v={funnel.visits} industry={funnel.industry?.visits}/>
      {funnel.steps.map((s) => <StepCard key={s.key} s={s} worst={s.key === funnel.worst} industry={funnel.industry?.[s.key]}/>)}
    </div>);
}

function StepCard({ s, worst, industry }) {
    const step = DROP_STEPS[s.key];
    const state = DROP_STATE[s.state] ?? DROP_STATE.usual;
    const lost = lostText(s.lost, step.unit);
    return (<div className={`cro-vital drop-step ${state.tint}${worst ? ' drop-worst' : ''}`}>
      <div className="top"><span>{step.label} <InfoMark text={stepInfo(step.of, pct(s.last_year_rate, 1), s.key, industry)}/></span>{worst ? <span className="lane-chip poor">Biggest drop</span> : null}</div>
      <span className="v num">{pct(s.rate, 1)}</span>
      <span className="s">{fmtInt(s.count)} {step.unit} · Usual {pct(s.usual_rate, 1)}</span>
      <span className={`s strong${s.state === 'worse' ? ' down' : s.state === 'better' ? ' up' : ''}`}>{lost ?? state.label}</span>
    </div>);
}

function VisitsCard({ v, industry }) {
    return (<div className="cro-vital drop-step">
      <div className="top"><span>Sessions <InfoMark text={stepInfo(`Visits to the store, ${fmtInt(v.per_day)} a day`, `${fmtInt(v.last_year_per_day)} a day`, 'visits', industry)}/></span></div>
      <span className="v num">{fmtInt(v.count)}</span>
      <span className="s">Usual {fmtInt(v.usual_per_day)} a day</span>
    </div>);
}

/** Impressions: Google search and Meta ad showings and the share that came to the store (search clicks, ad
 *  landing page views); a source without figures gets one short line (seenGaps in lib/cro.js). */
function SeenCard({ seen, lines, notes }) {
    const info = 'Impressions count showings, not people. Came to store: Google search clicks out of impressions; for Meta, landing page views out of impressions (lower than the CTR in Ads Manager, which counts clicks).'
        + (lines.length ? ` Same days last year: ${lines.map((l) => `${l.label} ${pct(seen[l.key].last_year_rate, 2)}`).join(', ')}.` : '');
    return (<div className="cro-vital drop-step drop-seen">
      <div className="top"><span>Impressions <InfoMark text={info}/></span></div>
      {lines.length ? (<div className="drop-seen-lines">{lines.map((l) => {
          const s = seen[l.key];
          const state = DROP_STATE[s.state] ?? DROP_STATE.usual;
          return (<div key={l.key} className="drop-seen-line">
            <span className="s strong">{l.label}</span>
            <span className="num drop-seen-rate">{pct(s.rate, 2)} <span className="s">came to store</span></span>
            <span className="s">{fmtInt(s.before)} impressions · Usual {pct(s.usual_rate, 2)}</span>
            <span className={`s strong${s.state === 'worse' ? ' down' : s.state === 'better' ? ' up' : ''}`}>{lostText(s.lost, 'sessions') ?? state.label}</span>
          </div>);
      })}</div>) : null}
      {notes.map((n) => <span key={n} className="s">{n}</span>)}
    </div>);
}

const CELL_TINT = { worse: 'drop-poor', better: 'drop-good' };

/** Three small marks, one per witness (Shopify, GA4, Clarity): red worse, green better, grey as usual, hollow too little. */
function VoteMarks({ why }) {
    return (<span className="vote-marks">{Object.entries(DROP_WITNESSES).map(([k, name]) => (
      <span key={k} className={`vote-dot ${why.votes[k].vote}`} title={`${name}: ${VOTE_LABEL[why.votes[k].vote]}`} role="img" aria-label={`${name}: ${VOTE_LABEL[why.votes[k].vote]}`}/>
    ))}</span>);
}

/** The page's verdict and, for a drop point or a page to watch, its likely cause in one line. */
function WhyLine({ why }) {
    const v = DROP_VERDICT[why.verdict];
    return (<div className="drop-why-line"><VoteMarks why={why}/><span className="s strong">{v.label}</span>
      {why.cause ? <span className="s muted" title={`Start at: ${why.cause.look_at}`}>{why.cause.cause}</span> : null}</div>);
}

/** The Why card of the picked page: the verdict, what each of the three sources says with its figures, the likely cause with
 * where the fix starts, and the money at stake. `why` is the page row's (the whole answer, without the page's mobile speed)
 * until the card's own request brings the one that has it. */
export function WhyCard({ page, why, loading }) {
    const v = DROP_VERDICT[why.verdict];
    return (<Card title={`Why: ${page.path === '/' ? 'Homepage' : page.path}`}
      sub="Shopify, GA4 and Clarity each vote; 2 say worse = drop point" flush>
      <div className="drop-why">
        <div className="drop-why-head">
          <span className={`lane-chip ${v.tint}`}>{v.label}</span>
          <span className="s">At stake: <b>{stakeText(why.money_cents)}</b> <InfoMark text="Orders lost against the page's usual, times the store's average order."/></span>
        </div>
        <div className="drop-why-votes">{Object.entries(DROP_WITNESSES).map(([k, name]) => <Witness key={k} name={name} w={why.votes[k]}/>)}</div>
        <Cause why={why} loading={loading}/>
      </div>
    </Card>);
}

function Witness({ name, w }) {
    const figures = w.measures.filter((m) => m.now !== null || m.usual !== null);   // a measure with neither figure says nothing
    return (<div className="drop-witness">
      <div className="top"><span className="s strong">{name}</span><span className={`vote-chip ${w.vote}`}>{VOTE_LABEL[w.vote]}</span></div>
      {figures.length ? figures.map((m) => (<div key={m.key} className="drop-measure">
        <span className="s">{MEASURE_LABEL[m.key] ?? m.key}{m.votes ? '' : ' (clue)'}</span>
        <span className="s num">{measureText(m)}</span>
      </div>)) : <span className="s muted">No figures for this page yet.</span>}
      <span className="s muted">{w.days ? `${w.days} of the usual 28 days have figures` : 'No days of its own figures yet'}</span>
    </div>);
}

function Cause({ why, loading }) {
    if (why.verdict === 'disagree') return <div className="s muted">The sources disagree, so no cause is named: look at the page's recordings in Clarity before changing it.</div>;
    if (!why.cause) return <div className="s muted">No drop to explain.</div>;
    return (<div className="drop-cause">
      <span className="s"><b>{why.cause.key === 'unclear' ? 'Cause unclear' : `Likely cause: ${why.cause.cause}`}</b></span>
      <span className="s">Start at: {why.cause.look_at}</span>
      {loading ? <span className="s muted">Checking the page's mobile speed…</span> : null}
    </div>);
}

/** Landing pages worst first: each step's rate tinted against the page's own usual; picking a row shows its funnel. */
export function PageGrid({ d, picked, pickedWhy, onPick, onOffset }) {
    const ga4 = d.pages.find((p) => p.ga4)?.ga4;
    return (<Card title={<>Pages, worst first <InfoMark text={`Orders lost against each page's own usual. Votes are for these ${fmtInt(d.pages.length)} pages only. Pages under ${fmtInt(d.min_visits)} sessions are left out (${fmtInt(d.left_out)}).${ga4 ? ` GA4 has ${ga4.days} of these ${ga4.of_days} days.` : ''}`}/></>} flush
      sub="Click a page to see its funnel and why">
      <div className="table-wrap"><table className="t compact drop-grid sticky-first">
        <thead><tr>
          <th>Page</th><th className="r">Sessions</th>
          {STEP_KEYS.map((k) => <th key={k} className="r">{DROP_STEPS[k].label}</th>)}
          <th className="r">Orders vs usual</th>
          <th className="r" title="Orders lost against usual × the store's average order">At stake</th>
          <th title="Shopify, GA4, Clarity: red worse, green better, grey as usual, hollow too little data">Why</th>
          <th className="r" title="From GA4: engagement rate, people who scrolled 90% of the page, seconds engaged per session">Engaged · scrolled · time</th>
        </tr></thead>
        <tbody>{d.pages.map((p) => (<tr key={p.path} className={picked === p.path ? 'drop-picked' : undefined}>
          <td className="drop-page">
            <button type="button" className="link-btn lp-path" title={p.path} aria-pressed={picked === p.path} onClick={() => onPick(p)}>{p.path === '/' ? 'Homepage' : p.path}</button>
            <span className="lane-chip plain">{p.page_type}</span>
          </td>
          <td className="r num">{fmtInt(p.visits.count)}</td>
          {p.steps.map((s) => (<td key={s.key} className={`r lp-cell ${CELL_TINT[s.state] ?? ''}`} title={DROP_STATE[s.state]?.label}>
            <b className="num">{pct(s.rate, 1)}</b><span className="muted xs">usual {pct(s.usual_rate, 1)}</span>
          </td>))}
          <td className={`r num${p.orders_lost > 0 ? ' down' : p.orders_lost < 0 ? ' up' : ''}`}>{ordersVsUsual(p.orders_lost)}</td>
          <td className="r num nowrap">{stakeText(p.why.money_cents)}</td>
          <td className="drop-why-cell"><WhyLine why={picked === p.path && pickedWhy ? pickedWhy : p.why}/></td>
          <td className="r num nowrap">{p.ga4 ? `${pct(p.ga4.engaged_pct, 0)} · ${pct(p.ga4.scrolled_pct, 0)} · ${fmtInt(p.ga4.seconds_per_visit)} s` : '—'}</td>
        </tr>))}</tbody>
      </table></div>
      {d.total_pages > d.pages.length || d.offset > 0 ? (<div className="card-foot pager">
        <span className="muted small">{fmtInt(d.offset + 1)}–{fmtInt(d.offset + d.pages.length)} of {fmtInt(d.total_pages)}</span>
        <span className="spacer"/>
        <Button size="sm" icon="chevronLeft" disabled={d.offset === 0} onClick={() => onOffset(Math.max(0, d.offset - d.page_size))}>Previous</Button>
        <Button size="sm" disabled={d.offset + d.pages.length >= d.total_pages} onClick={() => onOffset(d.offset + d.page_size)}>Next <Icon name="chevronRight" size="sm"/></Button>
      </div>) : null}
    </Card>);
}
