'use client';
/* CRO Site health in plain words (owner, 10 Dec 2026; docs/plans/cro-site-health.md): how fast the store is for real
 * visits on phones and computers side by side (phones first), our figures against Google's benchmark and the
 * competitors (owner, 18 Dec 2026; docs/plans/cro-speed-benchmark.md), and Google's daily lab test of the busiest pages with the fixes it suggests, and (owner, 16 Dec 2026; docs/plans/cro-tap-checks.md)
 * how fast phones react to a tap and what to fix. Every figure and rating comes from /api/cro/site-health (modules/cro/site_health.py,
 * speed_tests.py, speed_benchmark.py and tap_checks.py); the words come from lib/speed.js. */
import { useState } from 'react';
import { fmtDate, fmtInt } from '../lib/format';
import { pct } from '../lib/cro';
import { DEVICES, FIELD_KEYS, LAB_KEYS, MEASURES, RATING, SCORE_WORDS, benchAdvice, benchAnswer, benchFigure, bestNames, changeText, fixText, fmtMeasure, goodIs, judgeFrom, limitText, placeText, rivalsText, tapFigures, tapHow, tapIntro, tapSteps } from '../lib/speed';
import { InfoMark } from './croOverview';
import { LineChart } from './charts';
import { Card } from './ui';

const TEXT = { fontSize: 15 };   // the smallest text people read here (owner: big fonts)

/** One measurement row: plain words, the good limit, Google's name and what it means for shoppers, then one cell per device. On phones
 * only the plain words, the limit and the figures show (owner, 11 Dec 2026: fewer words, no LCP / CLS jargon). */
function SpeedRows({ keys, cells, limits }) {
    return (<div className="speed-rows">
      <div className="speed-row head" aria-hidden="true"><span/>{DEVICES.map((d) => <span key={d.key} className="cro-cap">{d.label}</span>)}</div>
      {keys.map((k) => (<div key={k} className="speed-row">
        <div className="speed-what">
          <div className="strong">{MEASURES[k].label} <InfoMark text={`${MEASURES[k].name}. ${MEASURES[k].shoppers}`}/></div>
          {limitText(k, limits) ? <div style={TEXT}>{limitText(k, limits)}</div> : null}
        </div>
        {DEVICES.map((d) => <SpeedCell key={d.key} k={k} device={d.label} m={cells[d.key]?.[k]}/>)}
      </div>))}
    </div>);
}

/** One device's figure for one measurement: the value, Google's rating as a word on its colour, and the detail. */
function SpeedCell({ k, device, m }) {
    if (m?.p75 === null || m?.p75 === undefined) return <div className="speed-cell"><span className="dev">{device}</span><span className="muted small">No figure</span></div>;
    const r = RATING[m.rating];
    const change = changeText(k, m.change);
    return (<div className="speed-cell">
      <span className="dev">{device}</span>
      <span className="v num">{fmtMeasure(k, m.p75)}</span>
      {r ? <span className={`lane-chip ${r.lane}`}>{r.label}</span> : null}
      {m.good_share !== null && m.good_share !== undefined ? <span className="xs muted">{pct(m.good_share, 0)} good<span className="hide-sm"> · {pct(m.poor_share, 0)} poor</span></span> : null}
      {change ? <span className={`xs ${m.change > 0 ? 'down' : m.change < 0 ? 'up' : 'muted'}`}>{change}</span> : null}
    </div>);
}

/** Shopify's real visits for the range, phones and computers side by side, with the median beside the 75th percentile. */
export function RealVisits({ devices, limits }) {
    const cells = Object.fromEntries(DEVICES.map((d) => [d.key, devices?.[d.shopify]]));
    const loads = DEVICES.map((d) => (cells[d.key] ? `${d.label.toLowerCase()} ${fmtInt(cells[d.key].page_loads)}` : null)).filter(Boolean).join(' · ');
    const medians = DEVICES.map((d) => (cells[d.key]?.lcp_median ? `${fmtMeasure('lcp', cells[d.key].lcp_median)} on ${d.label.toLowerCase()}` : null)).filter(Boolean);
    const info = `Real page loads recorded by Shopify: what 3 in 4 page loads get or better. "92% good" means 92% of page loads were within Google's good limit.${loads ? ` Page loads: ${loads}.` : ''}${medians.length ? ` A typical page load (the middle one): main content shows in ${medians.join(' and ')}.` : ''}`;
    return (<Card className="span-12" title={<>Store speed for shoppers <InfoMark text={info}/></>}>
      {loads ? <SpeedRows keys={FIELD_KEYS} cells={cells} limits={limits}/> : <div className="muted small">No page speed for these days yet</div>}
    </Card>);
}

/* ------------------------------------------------------------------ "Us against the benchmark"
 * Owner, 18 Dec 2026 (docs/plans/cro-speed-benchmark.md): our figures from Google's Chrome UX Report (real Chrome visits,
 * the same as Search Console), Google's good limit, the best compared competitor and our place. It took the place of the
 * "Google Chrome report" card, which had the same figures without a benchmark. */
export function Benchmark({ b, limits, onPage }) {
    if (!b) return null;
    const rivals = b.competitors > 0;
    const main = b.rows.filter((r) => r.main);
    const extra = b.rows.filter((r) => !r.main);
    const info = `Google's own record of real Chrome page loads on the whole store: what 3 in 4 page loads get or better. "86% good" means 86% of page loads were within the good limit.${rivalsText(b, fmtDate)} "Store speed for shoppers" below can differ a little: Shopify counts every browser.`;
    return (<Card className="span-12" title={<>Us against the benchmark <InfoMark text={info}/></>}
      sub={b.period ? `${fmtDate(b.period.from)} – ${fmtDate(b.period.to)}` : 'Google’s last 28 days'}>
      <p className="strong" style={{ margin: '0 0 8px', fontSize: 17 }}>{benchAnswer(b, limits)}</p>
      {b.rows.length ? (<table className="bench">
        <thead><tr><th scope="col">What is measured</th><th scope="col">Us</th><th scope="col">Good is</th>
          {rivals ? <><th scope="col">Best competitor</th><th scope="col">Our place</th></> : null}<th scope="col">Result</th></tr></thead>
        {DEVICES.map((d) => <BenchGroup key={d.key} title={d.label} rows={main.filter((r) => r.device === d.key)} limits={limits} rivals={rivals} onPage={onPage}/>)}
        <BenchGroup title={rivals ? 'Also measured, not compared with competitors' : 'Also measured'} rows={extra} limits={limits} rivals={rivals} named/>
      </table>) : null}
      {b.competitors === 0 ? <div className="muted mt-8" style={TEXT}>No competitor is ticked &ldquo;compare speed&rdquo; on Competitors, so only Google&rsquo;s benchmark shows.</div> : null}
      {b.no_data.length && b.rows.length ? <div className="muted mt-8" style={TEXT}>Google has too few Chrome page loads on {b.no_data.map((k) => DEVICES.find((d) => d.key === k).label.toLowerCase()).join(' and ')} to show figures.</div> : null}
    </Card>);
}

/** One device's figures under its heading; `named` puts the device in each row, for the group that mixes both. */
function BenchGroup({ title, rows, limits, rivals, onPage, named }) {
    if (!rows.length) return null;
    const cols = rivals ? 6 : 4;
    return (<tbody>
      <tr className="bench-group"><th scope="rowgroup" colSpan={cols}>{title}</th></tr>
      {rows.map((r) => <BenchRow key={`${r.device}-${r.key}`} r={r} limits={limits} rivals={rivals} onPage={onPage}
        name={named ? `${DEVICES.find((d) => d.key === r.device).label}: ${MEASURES[r.key].label.toLowerCase()}` : MEASURES[r.key].label}/>)}
    </tbody>);
}

/** One figure against its benchmark. On a phone each cell shows its own heading (data-label) and the row is a block. */
function BenchRow({ r, name, limits, rivals, onPage }) {
    const rate = RATING[r.rating];
    const advice = benchAdvice(r, onPage);
    const none = <span className="muted">No figure</span>;
    return (<tr>
      <th scope="row"><span title={MEASURES[r.key].name}>{name}</span>{advice ? <span className="bench-do">{advice}</span> : null}</th>
      <td data-label="Us">{r.us === null ? <span className="muted">Google has too few page loads</span> : <span className="bench-us num">{benchFigure(r.key, r.us)}</span>}
        {r.good_share !== null ? <span className="muted">{pct(r.good_share, 0)} good</span> : null}</td>
      <td data-label="Good is" className="num">{goodIs(r.key, limits)}</td>
      {rivals ? (<>
        <td data-label="Best competitor" className={r.main ? '' : 'bench-none'}>{!r.main ? <span className="muted">—</span> : r.best === null ? none : <><span className="num">{benchFigure(r.key, r.best)}</span><span className="muted">{bestNames(r.best_names)}</span></>}</td>
        <td data-label="Our place" className={placeText(r) ? '' : 'bench-none'}>{placeText(r) || <span className="muted">—</span>}</td>
      </>) : null}
      <td data-label="Result" className={rate ? '' : 'bench-none'}>{rate ? <span className={`lane-chip ${rate.lane}`} style={TEXT}>{rate.label}</span> : <span className="muted">—</span>}</td>
    </tr>);
}

/** Why a device has no fixes, in plain words; Google's own message stays in the tooltip and the server log. */
function notTested(t) {
    if (!t) return 'Not tested.';
    if (t.status === 'did_not_finish') return 'Google could not finish this test within 3 minutes. It is tried again tomorrow.';
    if (t.status !== 'ok') return 'Google could not test this page. It is tried again tomorrow.';
    return 'Google lists no fix.';
}

/** A lab score as a number on its rating's colour, with the word for it. */
function ScoreChip({ t }) {
    if (!t) return <span className="muted small">Not tested</span>;
    if (t.status === 'did_not_finish') return <span className="lane-chip plain" title={t.message ?? ''}>Did not finish</span>;
    if (t.status !== 'ok' || t.score === null) return <span className="lane-chip plain" title={t.message ?? ''}>Test failed</span>;
    const r = RATING[t.rating];
    return <span className={`lane-chip ${r?.lane ?? 'plain'}`}><span className="num strong">{t.score}</span> {SCORE_WORDS[t.rating] ?? ''}</span>;
}

/** Google's lab test of the homepage and the busiest landing pages, once a day; a page opens to its timings and fixes.
 * On phones a row shows the page, its phone score and the biggest fix; the computer score is in the opened page. */
export function LabTests({ lab, limits }) {
    const [open, setOpen] = useState(null);
    if (!lab) return null;
    return (<Card className="span-12" title={<>Google lab test, busiest pages <InfoMark text="Google's score out of 100, on a phone and a computer. Scores move a few points from day to day; the real page loads above are what shoppers get."/></>} flush
      sub={`Tested ${fmtDate(lab.tested_on)}`}>
      <div className="lab-rows">
        <div className="lab-row head" aria-hidden="true"><span className="cro-cap">Page</span>{DEVICES.map((d) => <span key={d.key} className="cro-cap">{d.label}</span>)}<span className="cro-cap">Biggest fix on phones</span></div>
        {lab.pages.map((p) => {
            const phone = p.devices.mobile;
            const isOpen = open === p.path;
            return (<div key={p.path} className={`lab-row${isOpen ? ' open' : ''}`}>
              <button type="button" className="lab-page" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : p.path)}>
                <span className="ellipsis strong" title={p.path}>{p.path === '/' ? 'Homepage' : p.path}</span>
              </button>
              {DEVICES.map((d) => <span key={d.key} className={`lab-score${d.key === 'mobile' ? '' : ' hide-sm'}`}><span className="dev">{d.label}</span><ScoreChip t={p.devices[d.key]}/></span>)}
              <span className="small lab-fix">{phone?.fixes?.length ? fixText(phone.fixes[0]) : <span className="muted">{notTested(phone)}</span>}</span>
              {isOpen ? <LabDetail page={p} limits={limits}/> : null}
            </div>);
        })}
      </div>
    </Card>);
}

/** One page's lab timings and up to three fixes per device. */
function LabDetail({ page, limits }) {
    return (<div className="lab-detail layout-grid">
      {DEVICES.map((d) => {
          const t = page.devices[d.key];
          return (<div key={d.key} className="span-6">
            <div className="cro-cap">{d.label}</div>
            {t?.status === 'ok' ? (<>
              <ul className="lab-times">{LAB_KEYS.filter((k) => t.metrics[k] !== undefined).map((k) => {
                  const r = RATING[t.ratings?.[k]];
                  return <li key={k}><span>{MEASURES[k].label} <span className="num strong">{fmtMeasure(k, t.metrics[k])}</span></span>
                    {r ? <span className={`lane-chip ${r.lane}`}>{r.label}</span> : null}<span className="muted xs hide-sm">{MEASURES[k].name}{limitText(k, limits) ? '' : ' · lab only, no Google limit'}</span></li>;
              })}</ul>
              {t.fixes.length ? (<><div className="small strong mt-8">What Google suggests</div><ol className="lab-fixes">{t.fixes.map((f) => <li key={f.id} className="small">{fixText(f)}</li>)}</ol></>) : <div className="muted small mt-8">Google lists no fix.</div>}
            </>) : <div className="muted small" title={t?.message ?? ''}>{notTested(t)}</div>}
          </div>);
      })}
    </div>);
}

/* ------------------------------------------------------------------ how fast phones react to a tap
 * Owner, 16 Dec 2026 (docs/plans/cro-tap-checks.md): what makes our pages slow to react to a tap on phones and what to
 * fix; since 25 Dec 2026 as three big figures and up to four steps, with the full wording under "How to do it". Red
 * items are also Action plan cards (Assign, Done, Change log). Flowmerce only reads the stores: the team makes every
 * change in Shopify, Meta Events Manager or Google Tag Manager. */
const TAP_INFO = 'Google\'s figure from real shoppers using Chrome on phones, over 28 days: 3 in 4 times a tap was answered within this time.';

export function TapChecks({ tap }) {
    if (!tap) return null;
    const { title, boxes } = tapFigures(tap);
    const steps = tapSteps(tap.items);
    return (<>
      <Card className="span-12 tap" title={<>{title} <InfoMark text={TAP_INFO}/></>}>
        {boxes.length ? (<div className="tap-boxes">{boxes.map((b) => (<div key={b.label} className={`tap-box ${b.tone}`}>
          <div>{b.label}</div><div className="tap-big">{b.value}</div></div>))}</div>) : <p>Google has no figure for the store yet.</p>}
        {steps.length ? <p>{tapIntro(tap, steps)}</p>
          : <p>{tap.passed.length ? 'Nothing slowing the pages was found in what was checked.' : 'Nothing has been checked yet.'}</p>}
        {steps.map((s, i) => <TapStep key={s.key} n={i + 1} step={s}/>)}
        {tap.not_checked.length ? <p className="muted">{tap.not_checked.length} {tap.not_checked.length === 1 ? 'check' : 'checks'} could not run (see Updates for why).</p> : null}
        <TapDetails tap={tap}/>
      </Card>
      <TapTools tap={tap}/>
      <TapTrend tap={tap}/>
    </>);
}

const CanWait = () => <span className="lane-chip lane-event tap-wait">Can wait</span>;

/** One step: what to do, then the things to do it to. "Load later" shows each app's time as a bar. */
function TapStep({ n, step }) {
    const slowest = Math.max(...step.rows.map((r) => r.ms ?? 0));
    return (<section className="tap-step">
      <h3><span className="tap-n">{n}</span>{step.title}</h3>
      {step.note ? <p>{step.note} <span className="muted">Who: {[...new Set(step.rows.flatMap((r) => r.who))].join(', ')}</span></p> : null}
      <ul>{step.rows.map((r) => (step.key === 'later' ? (<li key={r.key} className="tap-bar">
        <span>{r.title}{r.wait ? <> <CanWait/></> : null}</span>
        <span className="tap-track" aria-hidden="true"><span style={{ width: `${Math.round((r.ms / slowest) * 100)}%` }}/></span>
        <span className="tap-ms">{fmtInt(r.ms)} ms</span>
      </li>) : (<li key={r.key}>
        <div><div className="tap-what">{r.title}{r.wait ? <> <CanWait/></> : null}</div><div>{r.lines.join(' ')}</div></div>
        <span className="tap-who">{r.who.join(', ')}</span>
      </li>)))}</ul>
    </section>);
}

/** For whoever makes the change: one box per check with what to do, where, who and what it was found on; then what
 * passed, what could not be checked and how recent the facts are. */
function TapDetails({ tap }) {
    const when = [tap.lab_day ? `Google's lab test of ${fmtDate(tap.lab_day)} (${tap.pages.length} phone ${tap.pages.length === 1 ? 'page' : 'pages'})` : null,
        tap.home_day ? `our homepage read on ${fmtDate(tap.home_day)}` : null].filter(Boolean);
    return (<details className="tap-how">
      <summary>How to do it</summary>
      <div className="tap-cards">{tapHow(tap.items).map((b) => (<section key={b.key} className={`tap-card ${b.timed.length > 2 ? 'wide' : ''}`}>
        <h3>{b.title}</h3>
        <dl>
          <dt>Do this</dt><dd className="tap-do">{b.fix}</dd>
          <dt>Where</dt><dd>{b.where}</dd>
          <dt>Who</dt><dd>{b.who.join(', ')}</dd>
          <dt>Found</dt><dd>
            {b.found.map((f, n) => <div key={n}>{f}</div>)}
            {b.timed.length ? <div className="tap-times">{b.timed.map((t) => <div key={t.name}><b>{t.name}: {fmtInt(t.ms)} ms of phone time</b><div>on {t.page}</div></div>)}</div> : null}
          </dd>
        </dl>
      </section>))}</div>
      {tap.passed.length ? <p>Passed: {tap.passed.join(', ')}.</p> : null}
      {tap.not_checked.length ? <p>Not checked: {tap.not_checked.join(', ')}.</p> : null}
      {when.length ? <p>From {when.join(' and ')}.</p> : null}
      <p>The urgent ones are also on the Action plan, to assign and mark Done. Flowmerce never changes the store.</p>
    </details>);
}

const TOOLS_SHOWN = 12;
const TREND_HEIGHT = 250;   // about the tool table's height beside it, so neither card leaves a gap

/** The tools on our phone pages, heaviest first, at their worst tested page; the ones we need are marked. */
function TapTools({ tap }) {
    return (<Card className="span-6" title={<>What runs on our phone pages <InfoMark text="Phone processor time and download size per tool in Google's lab test, at its worst page."/></>} flush>
      {tap.tools.length ? (<div className="table-wrap"><table className="t compact">
        <thead><tr><th>Tool</th><th className="r">Phone time</th><th className="r hide-sm">Download</th></tr></thead>
        <tbody>{tap.tools.slice(0, TOOLS_SHOWN).map((t) => (<tr key={t.name}>
          <td><span className="strong">{t.name}</span>{t.needed ? <span className="lane-chip plain xs" style={{ marginLeft: 6 }}>Needed by us</span> : null}</td>
          <td className="r num">{fmtInt(t.ms)} ms</td><td className="r num hide-sm">{fmtInt(t.kb)} KB</td>
        </tr>))}</tbody>
      </table></div>) : <div className="muted small pad-x">No lab test is saved yet.</div>}
    </Card>);
}

/** Google's daily phone tap figure over 8 weeks against its 200 ms limit, with the days fixes were marked Done. */
function TapTrend({ tap }) {
    const series = [{ key: 'inp', label: 'Reacts to a tap', color: 'var(--info)', points: tap.trend.map((p) => ({ x: p.day, y: p.inp })) }];
    return (<Card className="span-6" title={<>Phone tap response by day <InfoMark text={`3 in 4 phone visits, Google's 28-day figure. Dashed line: good is ${tap.goal} ms or less.`}/></>}>
      {tap.trend.length > 1 ? <LineChart ariaLabel="Phone tap response by day" height={TREND_HEIGHT} yFormat={(v) => `${Math.round(v)} ms`} extremes="low"
        refLine={{ y: tap.goal, label: `Good: ${tap.goal} ms` }} series={series}/> : <div className="muted small">Google&rsquo;s daily figure shows here once two days are stored.</div>}
      {tap.done.length ? (<ul className="act-facts small mt-8">{tap.done.map((m) => (<li key={m.key}>
        Marked done {fmtDate(m.day)}: <span className="strong">{m.subject}</span> <span className="muted">· judge it from {fmtDate(judgeFrom(m.day))}</span>
      </li>))}</ul>) : null}
    </Card>);
}

