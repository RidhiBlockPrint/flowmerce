'use client';
/* Creative Strategist > Video briefs and Static briefs (owner, 9 Dec 2026, Phase 2 of the media buyer's sheets).
 * One block per winning ad, one row per new file to make: what to KEEP, the ONE thing to CHANGE, the exact words,
 * the file name and sizes, and the team's status. One request when the page opens (/api/creative/version-briefs);
 * a save sends one PATCH for one row and updates that row in place; "Draft words" asks Claude for one winner (costs
 * money, so only on a press) and replaces that winner's block; "Write all empty rows" does that winner by winner.
 * Part B of docs/plans/ads-work-lists.md (owner, 10 Dec 2026): a winner is the creative as a whole (paused copies
 * count); each block shows its Ad ID, Ads Manager link, landing page, results with their change against the 30 days
 * before, the sheet's hook and hold rates, hooks tested and, on a press, the funnel of its creative or product (one
 * request each). "Brief this ad" puts any ad on the list by hand. Each page also gets one row from the other kind's
 * winners, and ads made for the sale a live offer version; every static row uses the live offer.
 * Errors: the briefs always show; when saving is not ready the fields are disabled and the page says why; a failed
 * save or draft shows the reason and keeps the row as it was. */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { fmtDate, fmtInt } from '../lib/format';
import { BRIEF_SORTS, FORMULA, sortBriefs } from '../lib/workFigures';
import { Change, useWriteAll } from './ads';
import { Icon } from './Icon';
import { useToast } from './overlays';
import { Button, Card, Empty, ErrorState, LoadingBlock, Paged, Pill } from './ui';
import { Notice } from './notices';
import { Money, RowFunnel, SortBy } from './workFigures';

const STATUS = [
    { key: 'todo', label: 'To do' },
    { key: 'in_progress', label: 'In progress' },
    { key: 'done', label: 'Done' },
    { key: 'uploaded', label: 'Uploaded to Meta' },
];
const WORDS = {
    approved: { tone: 'ok', label: 'Approved' },
    draft: { tone: 'warn', label: 'Draft: approve it' },
    none: { tone: 'neutral', label: 'No words yet' },
};
const x2 = (v) => (v == null ? '–' : Number(v).toFixed(2));
const pct = (v) => (v == null ? '–' : `${v}%`);

export function VersionBriefsTab({ brand, kind }) {
    const q = useApi(`/creative/version-briefs${qs({ brand, kind })}`);
    const [saved, setSaved] = useState({});
    const [blocks, setBlocks] = useState({});
    const [busy, setBusy] = useState({});
    const toast = useToast();
    const mark = (key, on) => setBusy((b) => ({ ...b, [key]: on }));
    const save = async (itemId, change) => {
        mark(itemId, true);
        try {
            const out = await api.patch(`/creative/versions/${encodeURIComponent(itemId)}${qs({ brand })}`, change);
            setSaved((s) => ({ ...s, [itemId]: out }));
            toast.ok('Saved.');
        } catch (e) {
            toast.error(e);
        } finally {
            mark(itemId, false);
        }
    };
    const draftOne = async (code) => {
        mark(`draft:${code}`, true);
        try {
            const block = await api.post(`/creative/version-briefs/${kind}/${encodeURIComponent(code)}/words${qs({ brand })}`);
            setBlocks((b) => ({ ...b, [code]: block }));
            setSaved((s) => Object.fromEntries(Object.entries(s).filter(([k]) => !k.startsWith(`${kind}:${code}-`))));
        } finally {
            mark(`draft:${code}`, false);
        }
    };
    const draft = async (code) => {
        try {
            await draftOne(code);
            toast.ok(`Claude drafted the words for ${code}: read and approve each one.`);
        } catch (e) {
            toast.error(e);
        }
    };
    const { writing, writeAll } = useWriteAll(draftOne, (n) => `Claude drafted the words for ${n} ${n === 1 ? 'winner' : 'winners'}: read and approve each one.`);
    const [by, setBy] = useState('priority');
    const pick = async (adId, on) => {
        mark(`pick:${adId}`, true);
        try {
            await api.put(`/creative/version-briefs/${kind}/picks/${encodeURIComponent(adId)}${qs({ brand, on: on ? 'true' : 'false' })}`);
            toast.ok(on ? `Ad ${adId} is on the ${kind} briefs.` : `Ad ${adId} is off the ${kind} briefs.`);
            q.reload();
        } catch (e) {
            toast.error(e);
        } finally {
            mark(`pick:${adId}`, false);
        }
    };
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    if (!d.enabled) return <Empty icon="lock" title="Switched off">{d.note}</Empty>;
    const ctx = { d, kind, brand, saved, busy, save, draft, pick, writing };
    const winners = sortBriefs(d.winners.map((w) => blocks[w.code] ?? w), by);
    const empty = winners.filter((w) => w.drafting && w.rows.some((r) => r.words_by !== 'rule' && !r.words)).map((w) => w.code);
    return (<>
      {d.saving_ready ? null : <Notice tone="warn" icon="alert" title="Saving is not ready.">{d.saving_note}</Notice>}
      <div className="callout info"><Icon name="info"/><div>
        <b>{kind === 'video' ? 'For the video editor.' : 'For the static designer.'}</b> Work top to bottom inside each winner, starting with
        order 1. Change only what a row says; everything else stays exactly like the winner. Test each new file in a new ad set in the
        testing campaign shown ({fmtInt(d.winners.length)} winners, up to {fmtDate(d.as_of)}).
        {kind === 'video' && d.usual.hook_rate != null ? ` Usual hook rate ${pct(d.usual.hook_rate)}, usual hold rate ${pct(d.usual.hold_rate)}.` : ''}
        {kind === 'static' ? (d.live_offer ? <> Every new static uses the live offer: <b>{d.live_offer}</b>.</> : <> <b>Fill in the live offer on Ads &gt; Rules first:</b> no static can be written without it.</>) : null}
        <div className="small mt-8">{d.rules_note} Claude drafting this week: ${d.cap.week_usd.toFixed(2)} of ${d.cap.limit_usd.toFixed(2)}.</div>
      </div></div>
      <div className="row-wrap" style={{ gap: 10, margin: '10px 0' }}>
        <SortBy id={`brief-sort-${kind}`} value={by} onChange={setBy} options={BRIEF_SORTS}/>
        <Button size="sm" icon="sparkle" loading={!!writing} disabled={!d.saving_ready || !d.claude_ready || !empty.length || !!writing || Object.entries(busy).some(([k, on]) => on && k.startsWith('draft:'))}
          title="Claude drafts the words of every winner with empty rows, one winner at a time (about $0.10 each), inside this week's allowance; words already there are kept."
          onClick={() => writeAll(empty)}>{writing ? `Writing ${Math.min(writing.done + 1, writing.total)} of ${writing.total}` : `Write all empty rows (${empty.length})`}</Button>
        <BriefThisAd kind={kind} busy={busy} ready={d.saving_ready} onPick={pick}/>
      </div>
      {winners.length ? (<Paged rows={winners} size={4} resetKey={`${kind}|${by}`}>
        {(page) => page.map((w) => <WinnerCard key={w.code} w={w} {...ctx}/>)}
      </Paged>) : <Empty title="No winner yet">No {kind} creative has 10+ purchases at a winning ROAS, counting its paused copies. Use &ldquo;Brief this ad&rdquo; to add one by hand.</Empty>}
    </>);
}

function WinnerCard({ w, d, kind, brand, saved, busy, save, draft, pick, writing }) {
    const r = w.results;
    const canDraft = w.drafting && d.saving_ready && d.claude_ready && !writing;
    const [funnel, setFunnel] = useState(null); // 'creative' or 'product' while open
    const title = `${w.cross ? 'From the other format' : w.sale_only ? 'Made for the sale' : `P${w.priority}`} · ${w.name}`;
    const funnelButton = (which) => (<Button size="sm" variant={funnel === which ? 'primary' : 'ghost'} aria-pressed={funnel === which}
      onClick={() => setFunnel(funnel === which ? null : which)}>{which}</Button>);
    return (<Card flush title={title}
      sub={<>{w.product ?? 'Product not linked'} · Ad ID <span className="mono">{w.ad_id}</span>{w.status && w.status !== 'ACTIVE' ? ` (${w.status.toLowerCase()})` : ''}
        {w.ads_manager ? <> · <a href={w.ads_manager} target="_blank" rel="noopener noreferrer">Open in Ads Manager</a></> : null}
        {w.landing_page ? <> · <a href={w.landing_page} target="_blank" rel="noopener noreferrer">Landing page</a></> : null}</>}
      actions={w.drafting ? (<Button size="sm" icon="sparkle" loading={!!busy[`draft:${w.code}`]} disabled={!canDraft}
        title={canDraft ? 'Claude writes the words of the rows that have none yet (about $0.10)' : d.saving_ready ? 'Claude is not set up on the server, or the page is writing' : 'Saving is not ready'}
        onClick={() => draft(w.code)}>Draft words</Button>) : null}>
      <div className="small" style={{ padding: '10px 16px', display: 'grid', gap: 4 }}>
        <div>{r.creative ? <>Creative {w.creative} with every copy: <b>{fmtInt(r.creative.purchases)}</b> purchases @ <b>{x2(r.creative.roas)}</b> · </> : null}
          this ad: lifetime {fmtInt(r.lifetime.purchases)} @ {x2(r.lifetime.roas)} · last 30 days {fmtInt(r.last_30.purchases)} @ {x2(r.last_30.roas)} <Change value={r.roas_30_change_pct}/>
          {' '}on <Money value={r.spend_30} rate={d.inr_rate} change={r.spend_30_change_pct} good="none"/> · last 7 days {fmtInt(r.last_7.purchases)} @ {x2(r.last_7.roas)}</div>
        {w.video ? (<div><span title={FORMULA.hook}>Hook rate <b>{pct(w.video.hook_rate)}</b> (usual {pct(w.video.usual_hook_rate)})</span>
          {' · '}<span title={FORMULA.hold}>hold rate <b>{pct(w.video.hold_rate)}</b> (usual {pct(w.video.usual_hold_rate)})</span>
          {w.video.avg_watch_s != null ? <span title={FORMULA.watch}> · average watch {w.video.avg_watch_s} s</span> : ''}
          {w.weak.length ? <> · <Pill tone="warn">Weak: {w.weak.join(' and ')}</Pill></> : null}</div>) : null}
        <div className="row-wrap" style={{ gap: 6, alignItems: 'center' }}><span title={FORMULA.hooks}>Hooks tested for this product: <b>{fmtInt(w.hooks_tested)}</b></span>
          <span>· Funnel, last 30 days, of the</span>{funnelButton('creative')}{funnelButton('product')}
          {w.picked ? <><Pill tone="info">Briefed by hand</Pill><Button size="sm" variant="ghost" loading={!!busy[`pick:${w.ad_id}`]} disabled={!d.saving_ready} onClick={() => pick(w.ad_id, false)}>Take off</Button></> : null}</div>
        {funnel ? <RowFunnel brand={brand} days={30} ads={w.funnel_ads[funnel]} title={funnel === 'creative' ? `${w.creative}: every copy and version` : `Every ad for ${w.product ?? 'this product'}`}/> : null}
        {w.leave ? <div>Where viewers leave: {w.leave.words}.</div> : null}
        <div>Test in: <b>{w.where_to_test.campaign ?? 'its own testing campaign'}</b> → new ad set <span className="mono">{w.where_to_test.ad_set}</span>
          {w.where_to_test.graduates_to ? <> · a winner moves to <b>{w.where_to_test.graduates_to}</b></> : null}</div>
        {w.made.length ? <div>Already in Meta: {w.made.join(', ')}.</div> : null}
        {w.warnings.map((t) => <div key={t}><Pill tone="crit">Old sale text</Pill> {t} The new versions must not copy it.</div>)}
      </div>
      <div className="table-wrap"><table className="t">
        <thead><tr><th>File</th><th>What changes (everything else: KEEP)</th><th>Exact words</th><th>Needs · sizes</th><th>Team</th></tr></thead>
        <tbody>{w.rows.map((row) => {
            const v = { ...row, ...(saved[row.item_id] ?? {}) };
            const off = !d.saving_ready || !!busy[row.item_id];
            return (<tr key={row.item_id}>
              <td className="nowrap" style={{ verticalAlign: 'top' }}><b>{row.version_id}</b><div className="sub small">Order {row.order} · {row.label}</div>
                {row.in_meta ? <Pill tone="ok">In Meta</Pill> : null}</td>
              <td className="small" style={{ minWidth: 240, verticalAlign: 'top' }}><Changes row={row} columns={d.columns}/></td>
              <td style={{ minWidth: 280, verticalAlign: 'top' }}><Words v={v} row={row} off={off} save={save}/></td>
              <td className="small" style={{ minWidth: 180, verticalAlign: 'top' }}>{row.needs}<div className="muted">{row.sizes}</div><div className="mono">{row.file_name}</div></td>
              <td style={{ verticalAlign: 'top' }}><Team v={v} itemId={row.item_id} off={off} save={save}/></td>
            </tr>);
        })}</tbody>
      </table></div>
    </Card>);
}

/** "Brief this ad": put any ad on this page by its Ad ID, winner or not (part B, decision 6). */
function BriefThisAd({ kind, busy, ready, onPick }) {
    const [adId, setAdId] = useState('');
    const id = adId.trim();
    return (<form className="row" style={{ gap: 6 }} onSubmit={(e) => { e.preventDefault(); if (id) onPick(id, true).then(() => setAdId('')); }}>
      <label className="small nowrap" htmlFor={`brief-ad-${kind}`}>Brief this ad</label>
      <input id={`brief-ad-${kind}`} className="input sm mono" inputMode="numeric" pattern="[0-9]{1,30}" maxLength={30} placeholder="Ad ID" title="The ad's ID from Ads Manager"
        value={adId} onChange={(e) => setAdId(e.target.value)} disabled={!ready}/>
      <Button size="sm" type="submit" loading={!!busy[`pick:${id}`]} disabled={!ready || !/^\d{1,30}$/.test(id)}>Add</Button>
    </form>);
}

function Changes({ row, columns }) {
    const changed = columns.filter((c) => row.cells[c.key].change);
    const notes = columns.filter((c) => !row.cells[c.key].change && row.cells[c.key].text !== 'KEEP');
    return (<>
      {changed.map((c) => <div key={c.key} style={{ marginBottom: 4 }}><Pill tone="warn">CHANGE</Pill> <b>{c.label}:</b> {row.cells[c.key].text.replace(/^CHANGE\s*[—–-]?\s*/, '')}</div>)}
      {notes.map((c) => <div key={c.key} className="muted">{c.label}: {row.cells[c.key].text}</div>)}
    </>);
}

/** The row's exact words: Flowmerce's own (fixed), or Claude's / a person's draft to edit and approve. */
function Words({ v, row, off, save }) {
    if (row.words_by === 'rule') return <div className="small">{v.words ?? '–'}</div>;
    const state = WORDS[v.words_status] ?? WORDS.none;
    const keep = (e) => { const next = e.target.value.trim(); if (next !== (v.words ?? '')) save(row.item_id, { words: next }); };
    return (<div style={{ display: 'grid', gap: 6 }}>
      <label className="sr-only" htmlFor={`w-${row.item_id}`}>Exact words for {row.version_id}</label>
      <textarea id={`w-${row.item_id}`} key={`${v.words ?? ''}|${v.words_status}`} className="textarea" rows={3} maxLength={4000}
        defaultValue={v.words ?? ''} placeholder="Press Draft words, or type them" disabled={off} onBlur={keep}/>
      <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
        <Pill tone={state.tone}>{state.label}</Pill>
        {v.words_status === 'draft' ? <Button size="sm" variant="primary" disabled={off} onClick={() => save(row.item_id, { approve: true, seen: v.updated_at })}>Approve</Button> : null}
        {v.words_status === 'approved' && v.approved_by ? <span className="muted small">by {v.approved_by}</span> : null}
      </div>
      {(v.words === row.words ? row.problems ?? [] : []).map((p) => <div key={p} className="small" style={{ color: 'var(--crit)' }}>Check: {p}</div>)}
    </div>);
}

/** Status, owner and due date: a status change saves at once; owner and date save when the field is left. */
function Team({ v, itemId, off, save }) {
    const keep = (key) => (e) => { const next = e.target.value.trim(); if (next !== (v[key] ?? '')) save(itemId, { [key]: next }); };
    return (<div style={{ display: 'grid', gap: 6, minWidth: 150 }}>
      <label className="sr-only" htmlFor={`st-${itemId}`}>Status</label>
      <select id={`st-${itemId}`} className="select sm" value={v.status} disabled={off} onChange={(e) => save(itemId, { status: e.target.value })}>
        {STATUS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
      </select>
      <label className="sr-only" htmlFor={`ow-${itemId}`}>Owner</label>
      <input id={`ow-${itemId}`} key={`ow-${v.owner ?? ''}`} className="input sm" placeholder="Who" maxLength={100} defaultValue={v.owner ?? ''} disabled={off} onBlur={keep('owner')}/>
      <label className="sr-only" htmlFor={`due-${itemId}`}>Due date</label>
      <input id={`due-${itemId}`} key={`due-${v.due_date ?? ''}`} className="input sm" type="date" defaultValue={v.due_date ?? ''} disabled={off} onBlur={keep('due_date')}/>
    </div>);
}
