'use client';
/* Ads > Checks (team feedback, 12 Dec 2026): every live Meta ad and every new ABO ad set checked for set-up mistakes:
 * the page its link opens against the product its name names, its offer and codes against the live offer and the
 * store's live codes, and a new ad set's budget against the $20 a day the team starts at. Point 7 (owner, same day):
 * ads built but not live yet get the same checks ("Not live yet"), plus a vertical version, page loads, a video and
 * still mix and enough ads in each scaling campaign and ad set, and a new ad per product line. Wrong ones first, then
 * by the money spent on them. Nothing is saved: once the team fixes an ad in Ads Manager it moves to "Clear" on the
 * next read. One request when the page opens (/api/ads/checks). A part the server could not check is under Updates. */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { CHECK_KIND, CHECK_LEVEL, CHECK_TONE, usd } from '../lib/ads';
import { fmtDate } from '../lib/format';
import { Seg } from './cro';
import { AdsGate } from './ads';
import { Card, Paged, Pill } from './ui';
import { Notice } from './notices';

// The owner's list length (2 Dec 2026): 15 rows a page.
const ROWS = 15;

export function AdsChecksTab({ brand }) {
    const q = useApi(`/ads/checks${qs({ brand })}`);
    const [show, setShow] = useState('fix');
    return (<AdsGate query={q}>
      {(d) => {
          const fix = d.problems.filter((p) => p.severity === 'fix');
          const look = d.problems.filter((p) => p.severity === 'look');
          const parts = [{ key: 'fix', label: `To fix (${fix.length})` }, { key: 'look', label: `To look at (${look.length})` },
              { key: 'clear', label: `Clear (${d.clear.length})` }];
          return (<>
            {d.notes.map((n) => <Notice key={n} tone="warn" title="Part of Checks could not be done.">{n}</Notice>)}
            <div className={`callout ${fix.length ? 'warn' : 'ok'}`}><span className="small">
              <b>{fix.length ? `${fix.length} set-up mistake${fix.length === 1 ? '' : 's'} to fix.` : 'No set-up mistakes found.'}</b>{' '}
              {d.checked_ads} live ads and {d.planned_ads} not live yet checked (catalogue ads left out) up to {fmtDate(d.as_of)}: the page
              each opens, its offer and codes{d.claims_checked ? ', its claims against Ads › Rules' : ''}, a vertical version and page loads; scaling ad sets with at least {d.rule.scale_set_min_ads} ads,
              videos and stills; a new ad per product line every {d.rule.fresh_ad_days} days; new ABO ad sets at
              most {usd(d.rule.new_ad_set_max_budget)} a day. Fixed ads move to Clear on the next read.
            </span></div>
            <Card flush title="Set-up checks" actions={<Seg label="Show" size="" options={parts} value={show} onChange={setShow}/>}>
              {show === 'clear' ? <ClearTable rows={d.clear}/> : <ProblemTable key={show} rows={show === 'fix' ? fix : look}/>}
            </Card>
          </>);
      }}
    </AdsGate>);
}

function ProblemTable({ rows }) {
    if (!rows.length) return <div className="muted small" style={{ padding: '12px 16px' }}>Nothing here.</div>;
    return (<Paged rows={rows} size={ROWS}>
      {(page) => (<div className="table-wrap"><table className="t compact">
        <thead><tr><th>Check</th><th>Ad or ad set</th><th>Problem</th><th className="hide-sm">What to do</th><th className="r">Spent, 7 days</th></tr></thead>
        <tbody>{page.map((p) => (<tr key={p.id}>
          <td><Pill tone={CHECK_TONE[p.severity]}>{CHECK_KIND[p.check]}</Pill>
            {p.planned ? <div className="mt-4"><Pill tone="info">Not live yet</Pill></div> : null}</td>
          <td className="title-cell" style={{ maxWidth: 320 }}><span className="ttl" title={p.name}>{p.name}</span>
            <span className="sub" title={p.where}>{CHECK_LEVEL[p.level] ?? ''}{p.where}</span></td>
          <td className="small" style={{ minWidth: 220 }}>{p.problem}
            {p.link ? <div className="muted xs" style={{ wordBreak: 'break-all' }}>{p.link}</div> : null}</td>
          <td className="small muted hide-sm" style={{ minWidth: 180 }}>{p.fix}</td>
          <td className="r">{usd(p.spend_7d)}</td>
        </tr>))}</tbody>
      </table></div>)}
    </Paged>);
}

function ClearTable({ rows }) {
    if (!rows.length) return <div className="muted small" style={{ padding: '12px 16px' }}>No live ad passed every check yet.</div>;
    return (<Paged rows={rows} size={ROWS}>
      {(page) => (<div className="table-wrap"><table className="t compact">
        <thead><tr><th>Ad</th><th className="r">Spent, 7 days</th></tr></thead>
        <tbody>{page.map((a) => (<tr key={a.id}>
          <td className="title-cell" style={{ maxWidth: 420 }}><span className="ttl" title={a.name}>{a.name}</span><span className="sub" title={a.where}>{a.where}</span></td>
          <td className="r">{usd(a.spend_7d)}</td>
        </tr>))}</tbody>
      </table></div>)}
    </Paged>);
}
