'use client';
/* CRO Site health in plain words (owner, 10 Dec 2026; docs/plans/cro-site-health.md): how fast the store is for real
 * visits on phones and computers side by side (phones first), Google's report of real Chrome visitors, and Google's
 * daily lab test of the busiest pages with the fixes it suggests. Every figure and rating comes from
 * /api/cro/site-health (modules/cro/site_health.py and speed_tests.py); the words come from lib/speed.js. */
import { useState } from 'react';
import { fmtDate, fmtInt } from '../lib/format';
import { pct } from '../lib/cro';
import { DEVICES, FIELD_KEYS, LAB_KEYS, MEASURES, RATING, SCORE_WORDS, changeText, fixText, fmtMeasure, limitText } from '../lib/speed';
import { InfoMark } from './croOverview';
import { Card } from './ui';

/** One measurement row: plain words, Google's name and what it means for shoppers, then one cell per device. On phones
 * only the plain words and the figures show (owner, 11 Dec 2026: fewer words, no LCP / CLS jargon). */
function SpeedRows({ keys, cells, limits, shoppers = true }) {
    return (<div className="speed-rows">
      <div className="speed-row head" aria-hidden="true"><span/>{DEVICES.map((d) => <span key={d.key} className="cro-cap">{d.label}</span>)}</div>
      {keys.map((k) => (<div key={k} className="speed-row">
        <div className="speed-what">
          <div className="strong">{MEASURES[k].label}</div>
          <div className="muted xs hide-sm">{MEASURES[k].name}{limitText(k, limits) ? ` · ${limitText(k, limits)}` : ''}</div>
          {shoppers ? <div className="small hide-sm">{MEASURES[k].shoppers}</div> : null}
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
      {m.good_share !== null && m.good_share !== undefined ? <span className="xs muted">{pct(m.good_share, 0)} of page loads good<span className="hide-sm"> · {pct(m.poor_share, 0)} poor</span></span> : null}
      {change ? <span className={`xs ${m.change > 0 ? 'down' : m.change < 0 ? 'up' : 'muted'}`}>{change}</span> : null}
    </div>);
}

/** Shopify's real visits for the range, phones and computers side by side, with the median beside the 75th percentile. */
export function RealVisits({ devices, limits }) {
    const cells = Object.fromEntries(DEVICES.map((d) => [d.key, devices?.[d.shopify]]));
    const loads = DEVICES.map((d) => (cells[d.key] ? `${d.label.toLowerCase()} ${fmtInt(cells[d.key].page_loads)}` : null)).filter(Boolean).join(' · ');
    const medians = DEVICES.map((d) => (cells[d.key]?.lcp_median ? `${fmtMeasure('lcp', cells[d.key].lcp_median)} on ${d.label.toLowerCase()}` : null)).filter(Boolean);
    const info = `Real page loads recorded by Shopify: what 3 in 4 page loads get or better.${loads ? ` Page loads: ${loads}.` : ''}${medians.length ? ` A typical page load (the middle one): main content shows in ${medians.join(' and ')}.` : ''}`;
    return (<Card className="span-12" title={<>Store speed for shoppers <InfoMark text={info}/></>} sub="3 in 4 page loads get this or better">
      {loads ? <SpeedRows keys={FIELD_KEYS} cells={cells} limits={limits}/> : <div className="muted small">No page speed for these days yet</div>}
    </Card>);
}

/** Google's Chrome UX Report for the whole store: real Chrome visits over Google's last 28 days. */
export function VisitorReport({ field, limits }) {
    if (!field) return null;
    const cells = Object.fromEntries(DEVICES.map((d) => [d.key, field[d.key]?.status === 'ok' ? field[d.key] : null]));
    const period = DEVICES.map((d) => field[d.key]?.period).find(Boolean);
    const none = DEVICES.filter((d) => field[d.key]?.status === 'no_data').map((d) => d.label.toLowerCase());
    return (<Card className="span-12" title={<>Google Chrome report <InfoMark text="Google's own record of real Chrome page loads on the whole store: the same figures as Search Console."/></>}
      sub={period ? `${fmtDate(period.from)} – ${fmtDate(period.to)}` : 'Google’s last 28 days'}>
      <SpeedRows keys={FIELD_KEYS} cells={cells} limits={limits} shoppers={false}/>
      {none.length ? <div className="muted small mt-8">Too few Chrome page loads on {none.join(' and ')}</div> : null}
    </Card>);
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
      sub={`Tested ${fmtDate(lab.tested_on)} · tap a page for details`}>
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
