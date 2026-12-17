'use client';
/* CRO Page attention (owner, managers' meeting of 10 Dec 2026; docs/plans/cro-journey.md parts 1 and 2): how visitors
 * behave on each landing page in Microsoft Clarity's figures (quick backs, rage and dead clicks, script errors, scroll
 * and time on page), worst first, per device, and buttons that open the page in Clarity. Every figure comes from
 * /api/cro/page-attention (modules/cro/attention.py), built from the Clarity rows already stored each day: no call to
 * Clarity. The words come from lib/cro.js. */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDate, fmtInt } from '../lib/format';
import { ATTENTION_DEVICES, ATTENTION_PROBLEMS, attentionRows, pageAddress, secondsText, shareText } from '../lib/cro';
import { CroEmpty, CroGate, Seg } from './cro';
import { InfoMark } from './croOverview';
import { Notice } from './notices';
import { Card } from './ui';

const NOTE_TITLE = { clarity: 'Page attention not shown.', links: 'Open in Clarity not set up.' };

/** CRO > Page attention (its own sidebar page since 11 Dec 2026; it was Landing pages > 7): one request, when opened. */
export function PageAttention({ brand }) {
    const q = useApi(`/cro/page-attention${qs({ brand })}`);
    const [device, setDevice] = useState('all');
    return (<CroGate query={q}>
      {(d) => (<>
        {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
        {d.pages.length ? (<Card title={<>Page attention <InfoMark text={`From Microsoft Clarity. Pages with at least ${d.min_visits} Clarity sessions, worst first on the device picked by the share of sessions with a quick back, rage click or dead click. Script errors mostly come from apps and tracking tags, so they do not rank a page. Whether Clarity's time on page is per session is not documented by Microsoft; it is shown as per session.`}/></>} flush
          sub={`Clarity · ${fmtDate(d.from)} – ${fmtDate(d.to)} · worst first`}
          actions={<Seg label="Device" options={ATTENTION_DEVICES} value={device} onChange={setDevice}/>}>
          <div className="table-wrap"><table className="t compact sticky-first">
            <thead><tr>
              <th>Page</th><th className="r">Sessions</th>
              {ATTENTION_PROBLEMS.map((p) => <th key={p.key} className={`r${p.key === 'script_errors' ? ' hide-sm' : ''}`} title={p.help}>{p.label}</th>)}
              <th className="r" title="How far down the page visitors scrolled, on average">Scroll depth</th>
              <th className="r hide-sm" title="Clarity's time on the page per session, and the part of it spent active">Time on page</th>
              {d.clarity ? <th>Clarity</th> : null}
            </tr></thead>
            <tbody>{attentionRows(d.pages, device, d.min_visits).map(({ path, f, few }) => {
                return (<tr key={path} className={few ? 'muted' : undefined}>
                  <td><b>{path}</b>{few ? <div className="muted xs">Too few sessions on this device to rank</div> : null}</td>
                  <td className="r num">{f.visits ? fmtInt(f.visits) : '—'}</td>
                  {ATTENTION_PROBLEMS.map((x) => <td key={x.key} className={`r num${x.key === 'script_errors' ? ' hide-sm' : ''}`}>{few ? '—' : shareText(f.problems[x.key]?.rate)}</td>)}
                  <td className="r num">{f.scroll === null ? '—' : `${Math.round(f.scroll)}%`}</td>
                  <td className="r num hide-sm">{secondsText(f.time_s)}{f.active_s !== null ? <div className="muted xs">{secondsText(f.active_s)} active</div> : null}</td>
                  {d.clarity ? <td><ClarityLinks links={d.clarity} home={d.home} path={path}/></td> : null}
                </tr>);
            })}</tbody>
          </table></div>
          <div className="muted xs" style={{ padding: '8px 16px 12px' }}>
            {`${fmtInt(d.too_few)} quieter page${d.too_few === 1 ? '' : 's'} not ranked${d.more ? `, and ${fmtInt(d.more)} more past the first ${d.pages.length}` : ''}`}
          </div>
        </Card>) : <CroEmpty icon="inbox" title="No page attention yet">Shows once Clarity has a few days stored. The reason is under Updates.</CroEmpty>}
      </>)}
    </CroGate>);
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
      {copied ? <span className="muted xs">Address copied</span> : null}
    </span>);
}
