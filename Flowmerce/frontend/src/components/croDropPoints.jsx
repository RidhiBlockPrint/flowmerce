'use client';
/* CRO "Drop points" (owner, 7-8 Dec 2026): where visitors drop between being seen and buying, shown as step cards on
 * top and a page grid below (docs/plans/cro-drop-points.md section 5). Every figure and every "worse than normal" mark
 * comes from /api/cro/drop-points (modules/cro/drop_funnel.py); this file only lays it out. Words as Meta Ads says them
 * (owner, 17 Dec 2026): each card a name, one number and its verdict; the rest behind its info mark. Read in 5 seconds
 * (owner, 25 Dec 2026): the answer first, each number said in counts, and "normal" for the 28 days before. When other
 * days are picked under "Compare to" every word goes through ComparedWith and says "before" instead. */
import { createContext, useContext } from 'react';
import { fmtInt } from '../lib/format';
import { DROP_STATE, DROP_STEPS, DROP_VERDICT, DROP_WITNESSES, MEASURE_LABEL, VOTE_LABEL, WITNESS_ASKS, comparedWords, fmtSpan, lostText, ordersVsUsual, pageAnswer, pct, seenSources, stakeText, stepInfo, stepText, stepsAnswer, verdictLabel, visitsText, witnessNote } from '../lib/cro';
import { Button, Card } from './ui';
import { Icon } from './Icon';
import { InfoMark } from './croOverview';

const STEP_KEYS = Object.keys(DROP_STEPS);
const NormalContext = createContext({ say: (text) => text, days: 'its 28 days before' });

/** Which days the tab compares with: `normal` when they are the 28 days before (drop_funnel.windows). */
export function ComparedWith({ periods, normal, children }) {
    const value = { say: (text) => comparedWords(text, normal), days: normal ? 'its 28 days before' : fmtSpan(periods.usual.from, periods.usual.to) };
    return <NormalContext.Provider value={value}>{children}</NormalContext.Provider>;
}
const useSay = () => useContext(NormalContext).say;

/** The answer in one sentence, then the funnel as cards: Seen, Visits and one card per step, the step furthest below
 * normal outlined. */
export function StepCards({ funnel, searchPages, seenNotes }) {
    const lines = seenSources(searchPages).filter((l) => funnel.seen?.[l.key]);
    const answer = stepsAnswer(funnel);
    const say = useSay();
    // Seen takes the full width only when both sources have figures, so no card is left half empty.
    return (<div>
      <p className={`drop-answer${answer.bad ? ' down' : ''}`}>{say(answer.text)}</p>
      <div className={`drop-steps${lines.length === 2 ? ' seen-wide' : ''}`}>
        <SeenCard seen={funnel.seen} lines={lines} notes={seenNotes ?? []}/>
        <VisitsCard v={funnel.visits} page={funnel.path} industry={funnel.industry?.visits}/>
        {funnel.steps.map((s) => <StepCard key={s.key} s={s} worst={s.key === funnel.worst} industry={funnel.industry?.[s.key]}/>)}
      </div>
    </div>);
}

/** Normal and the verdict, the last two lines of a card. */
function Against({ s, unit, digits }) {
    const say = useSay();
    return (<>
      <span className="s">{say(`Normal: ${pct(s.usual_rate, digits)}`)}</span>
      <span className={`s strong${s.state === 'worse' ? ' down' : s.state === 'better' ? ' up' : ''}`}>{say(lostText(s.lost, unit) ?? (DROP_STATE[s.state] ?? DROP_STATE.usual).label)}</span>
    </>);
}

function StepCard({ s, worst, industry }) {
    const step = DROP_STEPS[s.key];
    const state = DROP_STATE[s.state] ?? DROP_STATE.usual;
    return (<div className={`cro-vital drop-step ${state.tint}${worst ? ' drop-worst' : ''}`}>
      <div className="top"><span>{step.label} <InfoMark text={stepInfo(step.of, pct(s.last_year_rate, 1), s.key, industry)}/></span>{worst ? <span className="lane-chip poor">Biggest drop</span> : null}</div>
      <span className="v num">{pct(s.rate, 1)}</span>
      <span className="s">{stepText(s)}</span>
      <Against s={s} unit={step.unit} digits={1}/>
    </div>);
}

function VisitsCard({ v, page, industry }) {
    const t = visitsText(v);
    const say = useSay();
    return (<div className="cro-vital drop-step">
      <div className="top"><span>Sessions <InfoMark text={stepInfo(`Visits to the store, ${fmtInt(v.per_day)} a day`, `${fmtInt(v.last_year_per_day)} a day`, 'visits', industry)}/></span></div>
      <span className="v num">{fmtInt(v.count)}</span>
      <span className="s">{page ? 'visits that started on this page' : 'visits to the store'}{v.per_day && Math.round(v.per_day) !== v.count ? `, ${fmtInt(v.per_day)} a day` : ''}</span>
      <span className="s">{say(t.normal)}</span>
      {t.change ? <span className="s strong">{say(t.change)}</span> : null}
    </div>);
}

/** Impressions: Google search and Meta ad showings and the share that came to the store (search clicks, ad
 *  landing page views); a source without figures gets one short line (seenGaps in lib/cro.js). */
function SeenCard({ seen, lines, notes }) {
    const info = 'Impressions count showings, not people. Led to a visit: Google search clicks out of impressions; for Meta, landing page views out of impressions (lower than the CTR in Ads Manager, which counts clicks).'
        + (lines.length ? ` Same days last year: ${lines.map((l) => `${l.label} ${pct(seen[l.key].last_year_rate, 2)}`).join(', ')}.` : '');
    return (<div className="cro-vital drop-step drop-seen">
      <div className="top"><span>Impressions <InfoMark text={info}/></span></div>
      {lines.length ? (<div className="drop-seen-lines">{lines.map((l) => {
          const s = seen[l.key];
          return (<div key={l.key} className="drop-seen-line">
            <span className="s strong">{l.label}</span>
            <span className="num drop-seen-rate">{pct(s.rate, 2)}</span>
            <span className="s">of {fmtInt(s.before)} {l.key === 'ads' ? 'ad' : 'search'} showings led to a visit</span>
            <Against s={s} unit="visits" digits={2}/>
          </div>);
      })}</div>) : null}
      {notes.map((n) => <span key={n} className="s">{n}</span>)}
    </div>);
}

const CELL_TINT = { worse: 'drop-poor', better: 'drop-good' };

/** Three small marks, one per witness (Shopify, GA4, Clarity): red worse, green better, grey no clear change, hollow not enough data. */
function VoteMarks({ why }) {
    const say = useSay();
    return (<span className="vote-marks">{Object.entries(DROP_WITNESSES).map(([k, name]) => (
      <span key={k} className={`vote-dot ${why.votes[k].vote}`} title={say(`${name}: ${VOTE_LABEL[why.votes[k].vote]}`)} role="img" aria-label={say(`${name}: ${VOTE_LABEL[why.votes[k].vote]}`)}/>
    ))}</span>);
}

/** The page's verdict and, for a drop point or a page to watch, its likely cause in one line. */
function WhyLine({ why }) {
    const say = useSay();
    return (<div className="drop-why-line"><VoteMarks why={why}/><span className="s strong">{say(verdictLabel(why))}</span>
      {why.cause ? <span className="s muted" title={`Start at: ${why.cause.look_at}`}>{why.cause.cause}</span> : null}</div>);
}

/** The Why card of the picked page: the verdict, what each of the three sources says with its figures, the likely cause with
 * where the fix starts, and the money at stake. `why` is the page row's (the whole answer, without the page's mobile speed)
 * until the card's own request brings the one that has it. */
export function WhyCard({ page, why, loading }) {
    const v = DROP_VERDICT[why.verdict];
    const say = useSay();
    return (<Card title={`Why: ${page.path === '/' ? 'Homepage' : page.path}`}
      sub="3 tools check this page: Shopify, GA4 and Clarity" flush>
      <div className="drop-why">
        <div className="drop-why-head">
          <b className={v.tint === 'poor' ? 'down' : undefined}>{say(pageAnswer(why))}</b>
          {why.money_cents ? <span>Sales that may be lost: about <b>{stakeText(why.money_cents)}</b> <InfoMark text={say("Orders fewer than normal for this page, times the store's average order.")}/></span> : null}
        </div>
        <div className="drop-why-votes">{Object.entries(DROP_WITNESSES).map(([k, name]) => <Witness key={k} id={k} name={name} w={why.votes[k]}/>)}</div>
        <Cause why={why} loading={loading}/>
      </div>
    </Card>);
}

/** One tool: the question it answers, its verdict, then Now beside Normal for each figure. A hint is shown, not counted. */
function Witness({ id, name, w }) {
    const figures = w.measures.filter((m) => m.now !== null || m.usual !== null);   // a measure with neither figure says nothing
    const note = witnessNote(w);
    const say = useSay();
    return (<div className="drop-witness">
      <div className="top"><b>{name}: {WITNESS_ASKS[id]}</b>{id === 'clarity' ? <InfoMark text="Clarity's own names, in this order: rage clicks, dead clicks, quick backs, script errors."/> : null}</div>
      <span className={`vote-chip ${w.vote}`}>{say(VOTE_LABEL[w.vote])}</span>
      {figures.length ? (<table className="drop-now">
        <thead><tr><th scope="col">What visitors did</th><th scope="col">Now</th><th scope="col">{say('Normal')}</th></tr></thead>
        <tbody>{figures.map((m) => (<tr key={m.key}>
          <th scope="row">{MEASURE_LABEL[m.key] ?? m.key}{m.votes ? '' : <span className="muted"> (hint only)</span>}</th>
          <td className={m.vote === 'worse' ? 'down' : m.vote === 'better' ? 'up' : undefined}><b className="num">{pct(m.now, 1)}</b>{m.vote === 'worse' || m.vote === 'better' ? <div>{m.vote}</div> : null}</td>
          <td className="num">{pct(m.usual, 1)}</td>
        </tr>))}</tbody>
      </table>) : null}
      {note ? <span className="muted">{note}</span> : null}
    </div>);
}

function Cause({ why, loading }) {
    if (why.verdict === 'disagree') return <div>Watch this page's recordings in Clarity before you change it.</div>;
    if (!why.cause) return null;
    return (<div className="drop-cause">
      <b>{why.cause.key === 'unclear' ? 'Why: not clear yet' : `Likely reason: ${why.cause.cause}`}</b>
      <span>What to check first: {why.cause.look_at}</span>
      {loading ? <span className="muted">Checking the page's mobile speed…</span> : null}
    </div>);
}

/** Landing pages worst first: each step's rate tinted against the page's own normal; picking a row shows its funnel. */
export function PageGrid({ d, picked, pickedWhy, onPick, onOffset }) {
    const ga4 = d.pages.find((p) => p.ga4)?.ga4;
    const { say, days } = useContext(NormalContext);
    return (<Card title={<>Pages, worst first <InfoMark text={`Orders lost against each page's own ${say('normal')} (${days}). Votes are for these ${fmtInt(d.pages.length)} pages only. Pages under ${fmtInt(d.min_visits)} sessions are left out (${fmtInt(d.left_out)}).${ga4 ? ` GA4 has ${ga4.days} of these ${ga4.of_days} days.` : ''}`}/></>} flush
      sub="Click a page to see its funnel and why">
      <div className="table-wrap"><table className="t compact drop-grid sticky-first">
        <thead><tr>
          <th>Page</th><th className="r">Sessions</th>
          {STEP_KEYS.map((k) => <th key={k} className="r">{DROP_STEPS[k].label}</th>)}
          <th className="r">{say('Orders vs normal')}</th>
          <th className="r" title={say("Orders lost against normal × the store's average order")}>At stake</th>
          <th title="Shopify, GA4, Clarity: red worse, green better, grey no clear change, hollow not enough data">Why</th>
          <th className="r" title="From GA4: engagement rate, people who scrolled 90% of the page, seconds engaged per session">Engaged · scrolled · time</th>
        </tr></thead>
        <tbody>{d.pages.map((p) => (<tr key={p.path} className={picked === p.path ? 'drop-picked' : undefined}>
          <td className="drop-page">
            <button type="button" className="link-btn lp-path" title={p.path} aria-pressed={picked === p.path} onClick={() => onPick(p)}>{p.path === '/' ? 'Homepage' : p.path}</button>
            <span className="lane-chip plain">{p.page_type}</span>
          </td>
          <td className="r num">{fmtInt(p.visits.count)}</td>
          {p.steps.map((s) => (<td key={s.key} className={`r lp-cell ${CELL_TINT[s.state] ?? ''}`} title={say(DROP_STATE[s.state]?.label)}>
            <b className="num">{pct(s.rate, 1)}</b><span className="muted xs">{say('normal')} {pct(s.usual_rate, 1)}</span>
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
