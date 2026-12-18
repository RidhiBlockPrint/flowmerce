'use client';
/* Ads > Checks (team feedback, 12 Dec 2026): every live Meta ad and every new ABO ad set checked for set-up mistakes:
 * the page its link opens against the product its name names, its offer and codes against the live offer and the
 * store's live codes, and a new ad set's budget against the $20 a day the team starts at. Point 7 (owner, same day):
 * ads built but not live yet get the same checks ("Not live yet"), plus a vertical version, page loads, a video and
 * still mix and enough ads in each scaling campaign and ad set, and a new ad per product line. Wrong ones first, then
 * by the money spent on them. Once the team fixes an ad in Ads Manager it moves to "Clear" on the next read. With
 * ADS_CHECK_FIX on (owner, 17 Dec 2026; docs/plans/ads-check-fixed.md), people with Full access to Ads can also "Mark
 * fixed" (the row waits under Clear until the next Meta read, and comes back if Meta still finds it), take a mark back
 * ("Not fixed") and, on the live copy, "Read again now" one ad from Meta. One request when the page opens
 * (/api/ads/checks); the buttons send one each, only when pressed. A part the server could not check is under Updates.
 * Errors: a mark or read that fails says why in a toast (it names the ad) and the list stays as it was. */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { CHECK_KIND, CHECK_LEVEL, CHECK_TONE, usd } from '../lib/ads';
import { useChangeable } from '../lib/app';
import { fmtDate, fmtDateTime } from '../lib/format';
import { Seg } from './cro';
import { AdsGate } from './ads';
import { useToast } from './overlays';
import { Button, Card, Paged, Pill } from './ui';
import { Notice } from './notices';

// The owner's list length (2 Dec 2026): 15 rows a page.
const ROWS = 15;

/** `part` comes from a link (a Set-up check card on Today): the list it is in, "fix" or "look". */
export function AdsChecksTab({ brand, part = null }) {
    const q = useApi(`/ads/checks${qs({ brand })}`);
    const [show, setShow] = useState(part === 'look' ? 'look' : 'fix');
    useEffect(() => { if (part === 'look' || part === 'fix') setShow(part); }, [part]);
    const actions = useCheckActions(brand, q);
    const changeable = useChangeable('ads');
    return (<AdsGate query={q}>
      {(d) => {
          const fix = d.problems.filter((p) => p.severity === 'fix');
          const look = d.problems.filter((p) => p.severity === 'look');
          const marked = d.marked ?? [];
          const fixOn = Boolean(d.fix?.on && changeable);
          const parts = [{ key: 'fix', label: `To fix (${fix.length})` }, { key: 'look', label: `To look at (${look.length})` },
              { key: 'clear', label: `Clear (${d.clear.length + marked.length})` }];
          const tools = fixOn ? { ...actions, rereads: (p) => Boolean(d.fix.reread && p.ad_id && d.fix.reread_checks.includes(p.check)) } : null;
          return (<>
            {d.notes.map((n) => <Notice key={n} tone="warn" title="Part of Checks could not be done.">{n}</Notice>)}
            <div className={`callout ${fix.length ? 'warn' : 'ok'}`}><span className="small">
              <b>{fix.length ? `${fix.length} set-up mistake${fix.length === 1 ? '' : 's'} to fix.` : 'No set-up mistakes found.'}</b>{' '}
              {d.checked_ads} live ads and {d.planned_ads} not live yet checked (catalogue ads left out) up to {fmtDate(d.as_of)}: the page
              each opens, its offer and codes{d.claims_checked ? ', its claims against Ads › Rules' : ''}, a vertical version and page loads; scaling ad sets with at least {d.rule.scale_set_min_ads} ads,
              videos and stills; a new ad per product line every {d.rule.fresh_ad_days} days; new ABO ad sets at
              most {usd(d.rule.new_ad_set_max_budget)} a day. Fixed ads move to Clear on the next read{fixOn ? ', or at once with Mark fixed' : ''}.
            </span></div>
            <Card flush title="Set-up checks" actions={<Seg label="Show" size="" options={parts} value={show} onChange={setShow}/>}>
              {show === 'clear' ? <><MarkedTable rows={marked} tools={tools}/><ClearTable rows={d.clear}/></>
                  : <ProblemTable key={show} rows={show === 'fix' ? fix : look} tools={tools}/>}
            </Card>
          </>);
      }}
    </AdsGate>);
}

/** Mark fixed, Not fixed and Read again now: one request each, the button busy meanwhile, the list read again after. */
function useCheckActions(brand, q) {
    const toast = useToast();
    const [busy, setBusy] = useState(null);   // the id of the problem or ad being sent
    // Busy until the list is read again, so a problem cannot be sent twice meanwhile (tester review, 18 Dec 2026).
    useEffect(() => setBusy(null), [q.data]);
    const send = async (key, path, body, said) => {
        setBusy(key);
        try {
            const out = await api.post(`/ads/checks/${path}${qs({ brand })}`, body);
            toast.ok(said(out));
            q.reload();
        } catch (e) {
            toast.error(e);
            setBusy(null);
        }
    };
    return {
        busy,
        markFixed: (p) => send(p.id, 'fixed', { id: p.id, fixed: true },
            () => `“${p.name}” marked fixed. It moves back here if the next Meta read still finds the problem.`),
        markNotFixed: (p) => send(p.id, 'fixed', { id: p.id, fixed: false }, () => `“${p.name}” is back on the list.`),
        readAgain: (p) => send(p.ad_id, 'read-again', { ad_id: p.ad_id }, (out) => (out.still.length
            ? `Read again: “${out.name}” still has ${out.still.length === 1 ? 'this problem' : `${out.still.length} problems`}.`
            : `Read again: “${out.name}” passes now.`)),
    };
}

function ProblemTable({ rows, tools }) {
    if (!rows.length) return <div className="muted small" style={{ padding: '12px 16px' }}>Nothing here.</div>;
    return (<Paged rows={rows} size={ROWS}>
      {(page) => (<div className="table-wrap"><table className="t compact">
        <thead><tr><th>Check</th><th>Ad or ad set</th><th>Problem</th><th className="hide-sm">What to do</th><th className="r">Spent, 7 days</th>
          {tools ? <th className="r">Fixed it?</th> : null}</tr></thead>
        <tbody>{page.map((p) => (<tr key={p.id}>
          <td><Pill tone={CHECK_TONE[p.severity]}>{CHECK_KIND[p.check]}</Pill>
            {p.planned ? <div className="mt-4"><Pill tone="info">Not live yet</Pill></div> : null}</td>
          <td className="title-cell" style={{ maxWidth: 320 }}><span className="ttl" title={p.name}>{p.name}</span>
            <span className="sub" title={p.where}>{CHECK_LEVEL[p.level] ?? ''}{p.where}</span></td>
          <td className="small" style={{ minWidth: 220 }}>{p.problem}
            {p.link ? <div className="muted xs" style={{ wordBreak: 'break-all' }}>{p.link}</div> : null}
            {/* On a phone the What to do column is hidden, so it goes under the problem (tester review, 18 Dec 2026). */}
            <div className="only-sm muted xs mt-4"><b>What to do:</b> {p.fix}</div>
            {p.still_found ? <div className="xs mt-4"><Pill tone="warn">Still found</Pill> after {p.still_found.by} marked it fixed
              on {fmtDateTime(p.still_found.at)}.</div> : null}</td>
          <td className="small muted hide-sm" style={{ minWidth: 180 }}>{p.fix}</td>
          <td className="r">{usd(p.spend_7d)}</td>
          {tools ? <td className="r"><FixButtons p={p} tools={tools}/></td> : null}
        </tr>))}</tbody>
      </table></div>)}
    </Paged>);
}

function FixButtons({ p, tools }) {
    return (<div className="row-wrap gap-4" style={{ justifyContent: 'flex-end' }}>
      <Button size="sm" disabled={tools.busy !== null} loading={tools.busy === p.id} onClick={() => tools.markFixed(p)}
        title="Fixed in Ads Manager: move it to Clear now; it comes back if the next Meta read still finds it">Mark fixed</Button>
      <ReadAgain p={p} tools={tools}/>
    </div>);
}

function ReadAgain({ p, tools }) {
    if (!tools.rereads(p)) return null;
    return (<Button size="sm" variant="ghost" icon="refresh" disabled={tools.busy !== null} loading={tools.busy === p.ad_id}
      onClick={() => tools.readAgain(p)} title="Read this ad from Meta now and check it again">Read again</Button>);
}

/** Problems marked fixed, waiting for the next Meta read to confirm them (ADS_CHECK_FIX). */
function MarkedTable({ rows, tools }) {
    if (!rows.length) return null;
    return (<div className="table-wrap"><table className="t compact">
      <thead><tr><th>Marked fixed, waiting for Meta to confirm ({rows.length})</th><th>Problem</th><th>Marked</th>
        {tools ? <th className="r"/> : null}</tr></thead>
      <tbody>{rows.map((p) => (<tr key={p.id}>
        <td className="title-cell" style={{ maxWidth: 320 }}><span className="ttl" title={p.name}>{p.name}</span>
          <span className="sub" title={p.where}>{CHECK_KIND[p.check]} · {CHECK_LEVEL[p.level] ?? ''}{p.where}</span></td>
        <td className="small" style={{ minWidth: 220 }}>{p.problem}</td>
        <td className="small muted">{p.marked.by}, {fmtDateTime(p.marked.at)}</td>
        {tools ? <td className="r"><div className="row-wrap gap-4" style={{ justifyContent: 'flex-end' }}>
          <Button size="sm" variant="ghost" disabled={tools.busy !== null} loading={tools.busy === p.id}
            onClick={() => tools.markNotFixed(p)} title="Not fixed after all: put it back on the list">Not fixed</Button>
          <ReadAgain p={p} tools={tools}/>
        </div></td> : null}
      </tr>))}</tbody>
    </table></div>);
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
