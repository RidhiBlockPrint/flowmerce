'use client';
/* CRO Page attention (owner, managers' meeting of 10 Dec 2026; docs/plans/cro-journey.md parts 1 and 2): how visitors
 * behave on each landing page in Microsoft Clarity's figures (quick backs, rage and dead clicks, script errors, scroll
 * and time on page), worst first, per device, and buttons that open the page in Clarity. Every figure comes from
 * /api/cro/page-attention (modules/cro/attention.py), built from the Clarity rows already stored each day: no call to
 * Clarity. The words come from lib/cro.js.
 * Got worse / Got better (manager's request, 17 Dec 2026; docs/plans/cro-attention-changes.md): the picked days (the
 * last week when the page opens; any days since 25 Dec 2026) against the days compared with, judged by the server; a filter, each figure's move under it, a Result column and "Changed <day>" for
 * pages the team marked in the change log. Text is 15px (owner: big fonts). Under a page that got worse or better, a
 * line says why in plain words: which figure moved, the likely cause from the change log and what to do (owner,
 * 17 Dec 2026; lib/cro.js attentionWhy). */
import { Fragment, useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDate, fmtInt } from '../lib/format';
import { ATTENTION_DEVICES, ATTENTION_PROBLEMS, CLARITY_FIRST, attentionFilters, attentionRows, attentionWhy, changedText, compareLine, moveTone, pageAddress, pointsText, secondsMove, secondsText, shareText, verdictText } from '../lib/cro';
import { CroEmpty, CroGate, Seg } from './cro';
import { InfoMark } from './croOverview';
import { Notice } from './notices';
import { Card } from './ui';

const NOTE_TITLE = { clarity: 'Page attention not shown.', links: 'Open in Clarity not set up.', changes: 'Changed pages not marked.' };
const TEXT = { fontSize: 15 };
const SMALL = { fontSize: 15, color: 'var(--ink-2)' };
const PILL = { fontSize: 15, height: 'auto', padding: '3px 10px' };
const DEVICE_WORD = { all: 'any device', mobile: 'phones', desktop: 'computers', tablet: 'tablets' };

/** CRO > Page attention (its own sidebar page since 11 Dec 2026; it was Landing pages > 7): one request, when opened
 * and when other days are picked. `rq` is the date range and comparison of the bar above (views/Cro.jsx). */
export function PageAttention({ rq }) {
    const q = useApi(`/cro/page-attention${qs(rq)}`);
    const [device, setDevice] = useState('all');
    const [filter, setFilter] = useState('all');
    return (<CroGate query={q}>
      {(d) => {
        const on = Boolean(d.compare?.on);
        const shown = on ? filter : 'all';
        const rows = attentionRows(d.pages, device, d.min_visits, shown);
        const line = compareLine(d.compare);
        return (<>
        {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
        {d.pages.length ? (<Card title={<>Page attention <InfoMark text={`From Microsoft Clarity. Pages with at least ${d.min_visits} Clarity sessions, worst first on the device picked by the share of sessions with a quick back, rage click or dead click. Script errors mostly come from apps and tracking tags, so they do not rank a page. Whether Clarity's time on page is per session is not documented by Microsoft; it is shown as per session.`}/></>} flush
          sub={`Clarity · ${fmtDate(d.from)} – ${fmtDate(d.to)} · worst first`}
          actions={<div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
            {on ? <Seg label="Change" options={attentionFilters(d.counts, device, d.pages.length)} value={filter} onChange={setFilter}/> : null}
            <Seg label="Device" options={ATTENTION_DEVICES} value={device} onChange={setDevice}/>
          </div>}>
          {line ? <p style={{ ...SMALL, margin: 0, padding: '10px 16px', lineHeight: 1.6 }}>{line}</p> : null}
          {rows.length ? (<div className="table-wrap"><table className="t compact sticky-first" style={TEXT}>
            <thead><tr>
              <th style={TEXT}>Page</th><th className="r" style={TEXT}>Sessions</th>
              {ATTENTION_PROBLEMS.map((p) => <th key={p.key} className={`r${p.key === 'script_errors' ? ' hide-sm' : ''}`} style={TEXT} title={p.help}>{p.label}</th>)}
              <th className="r" style={TEXT} title="How far down the page visitors scrolled, on average">Scroll depth</th>
              <th className="r hide-sm" style={TEXT} title="Clarity's time on the page per session, and the part of it spent active">Time on page</th>
              {on ? <th style={TEXT}>Result</th> : null}
              {d.clarity ? <th style={TEXT}>Clarity</th> : null}
            </tr></thead>
            <tbody>{rows.map((row) => {
                const { path, f, before, change, few, fewerNow } = row;
                const result = verdictText(change, fewerNow);
                const marked = changedText(d.changed, path);
                const why = attentionWhy(row, d.changed?.[path], device, d.compare);
                return (<Fragment key={path}><tr>
                  <td style={few ? SMALL : TEXT}><b>{path}</b>
                    {marked ? <div style={{ marginTop: 4 }}><span className="pill info" style={PILL}>{marked}</span></div> : null}
                    {few && !on ? <div style={SMALL}>Too few sessions on this device to rank</div> : null}</td>
                  <td className="r num" style={TEXT}>{f.visits ? fmtInt(f.visits) : '—'}{before ? <Move text={before.visits ? `was ${fmtInt(before.visits)}` : null}/> : null}</td>
                  {ATTENTION_PROBLEMS.map((x) => <td key={x.key} className={`r num${x.key === 'script_errors' ? ' hide-sm' : ''}`} style={few ? SMALL : TEXT}>
                    {few ? '—' : shareText(f.problems[x.key]?.rate)}
                    {before && !few && x.key !== 'script_errors' ? <Move text={pointsText(f.problems[x.key]?.rate, before.problems[x.key]?.rate)} tone={moveTone(change?.problems?.[x.key])}/> : null}
                  </td>)}
                  <td className="r num" style={TEXT}>{f.scroll === null ? '—' : `${Math.round(f.scroll)}%`}
                    {before ? <Move text={pointsText(f.scroll === null ? null : f.scroll / 100, before.scroll === null ? null : before.scroll / 100)}/> : null}</td>
                  <td className="r num hide-sm" style={TEXT}>{secondsText(f.time_s)}
                    {f.active_s !== null ? <div style={SMALL}>{secondsText(f.active_s)} active</div> : null}
                    {before ? <Move text={secondsMove(f.time_s, before.time_s)}/> : null}</td>
                  {on ? <td style={TEXT}>{result.tone ? <span className={`pill ${result.tone}`} style={PILL}>{result.text}</span> : <span style={SMALL}>{result.text}</span>}</td> : null}
                  {d.clarity ? <td style={TEXT}><ClarityLinks links={d.clarity} home={d.home} path={path}/></td> : null}
                </tr>{why ? <tr><td colSpan={ATTENTION_PROBLEMS.length + 4 + (on ? 1 : 0) + (d.clarity ? 1 : 0)} style={{ paddingTop: 0 }}><Why why={why} worse={change.verdict === 'worse'}/></td></tr> : null}</Fragment>);
            })}</tbody>
          </table></div>) : <p style={{ ...TEXT, margin: 0, padding: '12px 16px' }}>{`No page got ${shown === 'worse' ? 'worse' : 'better'} on ${DEVICE_WORD[device]} beyond chance in these dates.`}</p>}
          <div style={{ ...SMALL, padding: '8px 16px 12px' }}>
            {`${fmtInt(d.too_few)} quieter page${d.too_few === 1 ? '' : 's'} not ranked${d.more ? `, and ${fmtInt(d.more)} more past the first ${d.pages.length}` : ''}`}
          </div>
        </Card>) : <CroEmpty icon="inbox" title="Too little data">No page has enough Clarity visits in these dates. Pick more days. Clarity&rsquo;s figures start on {fmtDate(CLARITY_FIRST)}.</CroEmpty>}
        </>);
      }}
    </CroGate>);
}

/** Why a page got worse or better, under its row: kept in view while the table scrolls sideways, one line each. */
function Why({ why, worse }) {
    return (<div style={{ position: 'sticky', left: 12, maxWidth: 'min(820px, calc(100vw - 64px))', padding: '12px 14px', borderRadius: 8,
        background: 'var(--surface-2)', borderLeft: `3px solid ${worse ? 'var(--crit)' : 'var(--ok)'}`, fontSize: 15, lineHeight: 1.6, color: 'var(--ink)', whiteSpace: 'normal' }}>
      <div style={{ fontWeight: 700, marginBottom: 4 }}>{why.title}</div>
      {why.lines.map(([label, text]) => <div key={label} style={{ marginTop: 4 }}><b>{label}:</b> {text}</div>)}
    </div>);
}

/** One figure's move against the days compared with, under it ("▲ 5 pts"); nothing without one. */
function Move({ text, tone = 'var(--ink-2)' }) {
    return text ? <div style={{ fontSize: 15, color: tone, fontWeight: tone === 'var(--ink-2)' ? 400 : 650 }}>{text}</div> : null;
}

/**
 * Open heatmap / Watch recordings for one page. Clarity documents no link that opens one page's heatmap or recordings
 * (checked 11 Dec 2026), so the link opens the project's page and the page's address is copied for Clarity's URL box.
 */
export function ClarityLinks({ links, home, path }) {
    const [copied, setCopied] = useState(false);
    if (!links) return null;
    const address = pageAddress(home, path);
    const copy = () => {
        navigator.clipboard?.writeText(address).then(() => setCopied(true), () => setCopied(false));
    };
    const tip = `Opens Clarity in a new tab and copies ${address}: paste it into Clarity's URL filter and pick the device.`;
    return (<span className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
      <a className="link-btn" href={links.heatmaps} target="_blank" rel="noopener noreferrer" title={tip} onClick={copy}>Open heatmap</a>
      <a className="link-btn" href={links.recordings} target="_blank" rel="noopener noreferrer" title={tip} onClick={copy}>Watch recordings</a>
      {copied ? <span style={{ fontSize: 15, color: 'var(--ink-2)' }}>Address copied</span> : null}
    </span>);
}
