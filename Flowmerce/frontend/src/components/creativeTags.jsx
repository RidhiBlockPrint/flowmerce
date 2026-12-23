'use client';
/* Creative Strategist, what it monitors: winners and losers by tag (on Insights), the Ad tags tab, the
 * Product context tab and the rules / season calendar. Every figure comes from /api/creative; Claude only
 * suggests tags and a person confirms or corrects them (a manual edit is never changed by Claude again). */
import { useEffect, useMemo, useRef, useState } from 'react';
import { api, qs, useApi, useApiOr, useBatch } from '../lib/api';
import { useApp } from '../lib/app';
import { withBase } from '../lib/base';
import { addDays, fmtDay, fmtInt, timeAgo } from '../lib/format';
import { fmtMoney } from '../lib/shipping';
import { Button, Card, Empty, ErrorState, Field, LoadingBlock, Pill, Tabs } from './ui';
import { Dialog, useToast } from './overlays';
import { MadeByAll, MadeByCell, useSignedIn } from './creativeMakers';
import { noTeamText } from '../lib/creators';

export const DIMENSIONS = [
    { key: 'hook_type', label: 'Hook' },
    { key: 'visual_style', label: 'Visual' },
    { key: 'format', label: 'Format' },
    { key: 'print', label: 'Print' },
    { key: 'color', label: 'Color' },
    { key: 'category', label: 'Category' },
    { key: 'season', label: 'Season' },
    { key: 'collection', label: 'Collection' },
    { key: 'product', label: 'Product' },
    // Only while CREATIVE_TAG_DETAILS is on (owner, 22 Dec 2026): the answer then has these groups.
    { key: 'product_type', label: 'Product type' },
    { key: 'offer', label: 'Offer' },
    { key: 'audience', label: 'Audience' },
];

const SPECIAL = {
    ugc_person: 'UGC / person', stripe_check: 'Stripe / check', yellow_mustard: 'Yellow / mustard', white_cream: 'White / cream',
    beige_natural: 'Beige / natural', indigo_blue: 'Indigo / blue', animal_bird: 'Animal / bird', botanical_leaf: 'Botanical / leaf',
    offer_discount: 'Offer / discount', problem_solution: 'Problem → solution', before_after: 'Before / after', all_season: 'All season',
    untagged: 'Not tagged yet', rsa: 'Search ad (RSA)', ugc: 'UGC',
    new_home: 'Bride or new home', buy_one_get_one: 'Buy one, get one', gift_or_bundle: 'Gift or bundle',
};
/** "craft_story" -> "Craft story". */
export function tagLabel(v) {
    if (v === null || v === undefined || v === '') return '—';
    if (SPECIAL[v]) return SPECIAL[v];
    const s = String(v).replace(/[_-]+/g, ' ');
    return s.charAt(0).toUpperCase() + s.slice(1);
}

const VERDICT = {
    winner: { label: 'Winner', tone: 'ok' },
    average: { label: 'Average', tone: 'info' },
    loser: { label: 'Loser', tone: 'crit' },
    faded: { label: 'Faded', tone: 'warn' },   // Winners only: lost in these dates, sold well before them
    insufficient_data: { label: 'Not enough data', tone: 'neutral' },
};
/** A group's name. Ads tagged "other" are not a finding, so while the tag details are on they are called unclear. */
const groupLabel = (g, dim) => (g.verdict === 'unclear' && g.value === 'other' ? 'Not tagged clearly'
    : dim === 'product_type' && g.value === 'untagged' ? 'Not known'
    : (dim === 'product' || dim === 'collection') && g.value !== 'untagged' ? g.value : tagLabel(g.value));
export function VerdictPill({ verdict }) {
    const v = VERDICT[verdict] ?? { label: verdict, tone: 'neutral' };
    return <Pill tone={v.tone} dot>{v.label}</Pill>;
}
function SourcePill({ source, confirmed }) {
    if (!source) return <Pill tone="warn">Not tagged</Pill>;
    if (source === 'manual') return <Pill tone="info">Manual</Pill>;
    return confirmed ? <Pill tone="ok">AI · confirmed</Pill> : <Pill tone="warn" title="Suggested by Claude, not reviewed yet">AI · review</Pill>;
}

const money = (currency) => (v) => (v === null || v === undefined ? '—' : fmtMoney(v, currency || 'USD'));
const pct = (v) => (v === null || v === undefined ? '—' : `${v}%`);
const roas = (v) => (v === null || v === undefined ? '—' : `${v}x`);

export function Thumb({ src, alt }) {
    const box = { width: 40, height: 40, borderRadius: 8, flexShrink: 0, background: 'var(--surface-3)', border: '1px solid var(--line-2)', display: 'block' };
    // eslint-disable-next-line @next/next/no-img-element
    return src ? <img src={src} alt={alt || ''} loading="lazy" referrerPolicy="no-referrer" style={{ ...box, objectFit: 'cover' }}/> : <span style={box} aria-hidden/>;
}

const PAGE_SIZE = 15;   // owner, 2 Dec 2026: 15 rows a page, then Previous / Next
const TOP_GROUPS = 10;

/** One page of `rows` at a time; goes back to page 1 whenever the filtered list changes. */
export function usePaged(rows, size = PAGE_SIZE) {
    const [page, setPage] = useState(0);
    const pages = Math.max(1, Math.ceil(rows.length / size));
    useEffect(() => { setPage(0); }, [rows]);
    const current = Math.min(page, pages - 1);
    return { page: current, pages, setPage, items: rows.slice(current * size, current * size + size),
        from: rows.length ? current * size + 1 : 0, to: Math.min(rows.length, current * size + size), total: rows.length };
}

/** "1–15 of 706" with previous / next, shown under a long table. */
export function Pager({ pg, noun }) {
    if (pg.pages <= 1) return null;
    return (<div className="card-foot row" style={{ justifyContent: 'space-between' }}>
      <span className="small muted">{fmtInt(pg.from)}–{fmtInt(pg.to)} of {fmtInt(pg.total)} {noun}</span>
      <span className="row" style={{ gap: 8 }}>
        <Button size="sm" variant="ghost" icon="chevronLeft" disabled={pg.page === 0} onClick={() => pg.setPage(pg.page - 1)}>Previous</Button>
        <span className="small muted">Page {pg.page + 1} of {pg.pages}</span>
        <Button size="sm" variant="ghost" disabled={pg.page >= pg.pages - 1} onClick={() => pg.setPage(pg.page + 1)}>Next</Button>
      </span>
    </div>);
}

/** Tells the app frame (Shell.jsx) to count again what is left to tag. */
export const tagsChanged = () => window.dispatchEvent(new Event('flowmerce:tags'));

/** Run an action with a busy flag; toast the result or the error; then call onDone. */
function useAction(onDone) {
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    const run = async (key, fn, message) => {
        setBusy(key);
        try {
            const res = await fn();
            const text = typeof message === 'function' ? message(res) : message;
            if (text) toast.ok(text);
            if (res?.failed?.length) toast.error(`${res.failed.length} could not be tagged: ${res.failed[0].error}`);
            onDone?.(res);
            return res;
        }
        catch (e) {
            toast.error(e);
            return null;
        }
        finally {
            setBusy(null);
        }
    };
    return { busy, run };
}

/** Edit dialog for tags. `fields`: [{ key, label, options }]; a field without options is free text. */
function TagDialog({ title, sub, fields, initial, onSave, onClose }) {
    const [values, setValues] = useState(() => Object.fromEntries(fields.map((f) => [f.key, initial?.[f.key] ?? ''])));
    const [saving, setSaving] = useState(false);
    const toast = useToast();
    const save = async () => {
        const changed = Object.fromEntries(fields.filter((f) => values[f.key] !== '' && values[f.key] !== (initial?.[f.key] ?? '')).map((f) => [f.key, values[f.key]]));
        setSaving(true);
        try {
            await onSave(Object.keys(changed).length ? changed : { confirmed: true }, values);
            toast.ok(Object.keys(changed).length ? 'Saved. Claude will not change these tags again.' : 'Confirmed.');
            onClose();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setSaving(false);
        }
    };
    return (<Dialog title={title} sub={sub} onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={saving} onClick={save}>Save</Button>
      </>}>
      <div className="form-grid">
        {fields.map((f) => (<Field key={f.key} label={f.label} full={!f.options}>
            {f.options ? (<select className="select" aria-label={f.label} value={values[f.key]} onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}>
                <option value="">—</option>
                {f.options.map((o) => (Array.isArray(o) ? <option key={o[0]} value={o[0]}>{o[1]}</option> : <option key={o} value={o}>{tagLabel(o)}</option>))}
              </select>) : (<input className="input" aria-label={f.label} value={values[f.key]} maxLength={300} onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}/>)}
          </Field>))}
      </div>
      <p className="small muted mt-12">Saving without changes confirms the current tags.</p>
    </Dialog>);
}

/* ------------------------------------------------------------------ Insights: what wins and loses */
export function WhatWinsSection({ brand, range, q: given, rules }) {
    const q = useApiOr(given, `/creative/patterns${qs({ brand, from: range.from, to: range.to })}`);
    const [dim, setDim] = useState('hook_type');
    const [allGroups, setAllGroups] = useState(false);
    useEffect(() => { setAllGroups(false); }, [dim]);
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={4}/>;
    const d = q.data;
    const m = money(d.currency);
    const groups = d.dimensions[dim] ?? [];
    const shownGroups = allGroups ? groups : groups.slice(0, TOP_GROUPS);
    return (<>
      <div className="stat-row mb-16">
        {['winner', 'average', 'loser', 'insufficient_data'].map((v) => (<a key={v} href={withBase(`/creative${qs({ tab: 'tags', store: brand, verdict: v })}`)} className="stat">
            <div className="v">{fmtInt(d.verdicts[v])}</div><div className="l"><VerdictPill verdict={v}/></div>
          </a>))}
        <a href={withBase(`/creative${qs({ tab: 'tags', store: brand, show: 'untagged' })}`)} className="stat"><div className="v">{fmtInt(d.untagged)}</div><div className="l">Ads without tags</div></a>
      </div>
      <div className="grid cols-2 mb-16">
        <AdList title="Top winners" sub={`${d.minPurchases}+ purchases at ROAS ${roas(d.rule.target_roas)} or more, best seller first, one ad per creative`} ads={d.topWinners} m={m} empty={`No ad has ${d.minPurchases} purchases at ROAS ${roas(d.rule.target_roas)} or more in these dates.`}/>
        <AdList title="Biggest losers" sub={`ROAS below ${roas(d.rule.breakeven_roas)}, most spend first`} ads={d.topLosers} m={m} empty="No ad is below break-even with enough spend."/>
      </div>
      <Card flush title="What wins and loses" sub={`Ads grouped by each tag. A group's verdict uses the same rules as a single ad: at least ${m(d.rule.min_spend)} spend and ${fmtInt(d.rule.min_impressions)} impressions, and ${d.minPurchases}+ purchases to win. Hook: watched 25% ÷ times shown. Hold: ThruPlays ÷ times shown, “—” when not measured on every day.`}
        foot={groups.length > TOP_GROUPS ? <Button size="sm" variant="ghost" icon={allGroups ? 'arrowUp' : 'arrowDown'} onClick={() => setAllGroups(!allGroups)}>{allGroups ? `Show top ${TOP_GROUPS}` : `Show all ${fmtInt(groups.length)}`}</Button> : null}>
        <div style={{ padding: '0 16px' }}><Tabs tabs={DIMENSIONS.filter((x) => d.dimensions[x.key])} value={dim} onChange={setDim}/></div>
        {!groups.length ? <Empty icon="analytics" title="No data yet">No ads delivered in this period.</Empty> : (<div className="table-wrap"><table className="t compact">
            <thead><tr><th>{DIMENSIONS.find((x) => x.key === dim)?.label}</th><th className="r">Ads</th><th>Win / avg / lose / too little</th><th className="r">Spend</th><th className="r">ROAS</th><th className="r">CPA</th><th className="r">CTR</th><th className="r">Hook</th><th className="r">Hold</th><th>Verdict</th></tr></thead>
            <tbody>{shownGroups.map((g) => (<tr key={g.value}>
                <td className="title-cell"><span className="ttl">{groupLabel(g, dim)}</span></td>
                <td className="r">{fmtInt(g.ads)}</td>
                <td className="small nowrap"><span style={{ color: 'var(--ok)' }}>{g.winners}</span> / {g.average} / <span style={{ color: 'var(--crit)' }}>{g.losers}</span> / <span className="faint">{g.insufficient}</span></td>
                <td className="r">{m(g.sums.spend)}</td>
                <td className="r"><b>{roas(g.rates.roas)}</b></td>
                <td className="r">{m(g.rates.cpa)}</td>
                <td className="r">{pct(g.rates.ctr)}</td>
                <td className="r">{pct(g.rates.hookRate)}</td>
                <td className="r">{pct(g.rates.holdRate)}</td>
                <td>{g.verdict === 'unclear' ? <span className="faint">—</span> : <VerdictPill verdict={g.verdict}/>}</td>
              </tr>))}</tbody>
          </table></div>)}
      </Card>
      <div className="mt-16"><RulesCards brand={brand} onSaved={q.reload} q={rules} seasonByMade={!!d.fixFirst}/></div>
    </>);
}

function AdList({ title, sub, ads, m, empty }) {
    return (<Card flush title={title} sub={sub}>
      {!ads.length ? <Empty icon="inbox" title="None yet">{empty}</Empty> : (<div className="table-wrap"><table className="t compact"><tbody>
          {ads.map((a) => (<tr key={a.adId}>
              <td style={{ width: 52 }}><Thumb src={a.thumbnailUrl} alt={a.name}/></td>
              <td><b>{a.name}</b><div className="faint xs">{tagLabel(a.tags.hook_type)} · {tagLabel(a.tags.visual_style)} · {tagLabel(a.tags.format)}</div></td>
              <td className="r nowrap"><b>{roas(a.rates.roas)}</b><div className="faint xs">{fmtInt(a.sums.purchases)} purchases</div><div className="faint xs">{m(a.sums.spend)}</div></td>
            </tr>))}
        </tbody></table></div>)}
    </Card>);
}

const RULE_FIELDS = [
    ['min_impressions', 'Minimum impressions to judge an ad', ''],
    ['breakeven_roas', 'Loser below ROAS of', 'Usually your break-even ROAS.'],
];

/** The two limits Ads and Creative share (owner, 22 Dec 2026): shown here, changed on Ads > Rules only. */
function SharedLimits({ rule, currency, brand }) {
    const spend = currency ? money(currency)(rule.min_spend) : `${fmtInt(rule.min_spend)} (ad account currency)`;
    return (<p className="small mb-12">An ad is judged after <b>{spend}</b> of spend and wins at ROAS <b>{roas(rule.target_roas)}</b> or more. <a href={withBase(`/ads${qs({ tab: 'rules', brand })}`)}>Change on Ads &gt; Rules</a></p>);
}

function RulesCards({ brand, onSaved, q: given, seasonByMade }) {
    const q = useApiOr(given, `/creative/rules${qs({ brand })}`);
    const [rule, setRule] = useState(null);
    const [cal, setCal] = useState([]);
    useEffect(() => { if (q.data) { setRule(q.data.rule); setCal(q.data.seasons); } }, [q.data]);
    // From the page's batch, one reload brings the rules and what wins again together.
    const { busy, run } = useAction(() => { q.reload(); if (!given) onSaved?.(); });
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data || !rule) return null;
    const demo = q.data.source === 'demo';
    return (<div className="grid cols-2">
      <Card title="Winner and loser rules" sub={demo ? 'Defaults; editable once an ad account is connected.' : undefined}
        foot={<Button size="sm" variant="primary" icon="check" disabled={demo} loading={busy === 'rule'} onClick={() => run('rule', () => api.put(`/creative/rules${qs({ brand })}`, Object.fromEntries(RULE_FIELDS.map(([k]) => [k, Number(rule[k])]))), 'Rules saved.')}>Save rules</Button>}>
        <SharedLimits rule={rule} currency={q.data.currency} brand={brand}/>
        <div className="form-grid">
          {RULE_FIELDS.map(([k, label, hint]) => (<Field key={k} label={label} hint={hint}>
              <input className="input" type="number" min="0" step="any" value={rule[k] ?? ''} disabled={demo} onChange={(e) => setRule({ ...rule, [k]: e.target.value })}/>
            </Field>))}
        </div>
      </Card>
      <Card title="Season calendar" sub={`An ad's season is the season of ${seasonByMade ? 'the day it was made in Meta' : 'its first day with impressions'}. Dates are MM-DD; a range may wrap past New Year.`}
        foot={<Button size="sm" variant="primary" icon="check" disabled={demo} loading={busy === 'seasons'} onClick={() => run('seasons', () => api.put(`/creative/seasons${qs({ brand })}`, { seasons: cal }), 'Season calendar saved.')}>Save seasons</Button>}>
        <table className="t compact"><thead><tr><th>Season</th><th>From</th><th>To</th></tr></thead><tbody>
          {cal.map((s, i) => (<tr key={s.season}>
              <td><Pill>{tagLabel(s.season)}</Pill></td>
              {['start', 'end'].map((k) => (<td key={k}><input className="input sm" style={{ width: 72 }} value={s[k]} disabled={demo} aria-label={`${s.season} ${k}`}
                  onChange={(e) => setCal(cal.map((r, j) => (j === i ? { ...r, [k]: e.target.value } : r)))}/></td>))}
            </tr>))}
        </tbody></table>
      </Card>
    </div>);
}

/* ------------------------------------------------------------------ Ad tags tab */
/** The viewer's own calendar day of a moment, YYYY-MM-DD. */
const localDay = (at) => new Date(at).toLocaleDateString('en-CA');

/** The ads made in Meta in the last days, by name under the day they were made (the viewer's own day): today and
 * yesterday always, older days on request. A click opens the ad's tags. */
function NewAdsCard({ data, busy, onTag, onOpen }) {
    const { ads, days, untagged, readAt, readOk } = data;
    const [older, setOlder] = useState(false);
    const today = localDay(Date.now());
    const stale = !readOk || (readAt && Date.now() - new Date(readAt) > 6 * 3600e3);   // it is read about every hour
    const byDay = { [today]: [], [addDays(today, -1)]: [] };
    for (const a of ads) (byDay[localDay(a.createdAt)] ??= []).push(a);
    const list = Object.keys(byDay).sort().reverse();
    // Today and yesterday, and when both are empty also the last day that had new ads.
    const open = Math.max(2, list.findIndex((day) => byDay[day].length) + 1);
    const name = (day) => (day === today ? 'Today' : day === addDays(today, -1) ? 'Yesterday' : fmtDay(day));
    return (<Card flush className="mb-16" title="New ads" sub={<>{`Made in Meta in the last ${days} days: ${fmtInt(ads.length)}, ${fmtInt(untagged)} not tagged yet. `}
          {readAt ? <span style={stale ? { color: 'var(--warn)' } : undefined}>{readOk ? `Meta last read ${timeAgo(readAt)}.` : `The last read of Meta failed (${timeAgo(readAt)}).`}{stale ? ' Newer ads may be missing.' : ''}</span> : null}</>}
      actions={untagged ? <Button size="sm" variant="primary" icon="sparkle" loading={busy} onClick={onTag}>Tag {Math.min(untagged, 50)} new with Claude</Button> : null}
      foot={list.length > open ? <Button size="sm" variant="ghost" icon={older ? 'arrowUp' : 'arrowDown'} onClick={() => setOlder(!older)}>{older ? 'Hide older days' : `Show older days (${list.length - open})`}</Button> : null}>
      {list.slice(0, older ? undefined : open).map((day) => (<div key={day} className="new-ads-day">
          <div><b>{name(day)}</b><div className="faint xs">{byDay[day].length ? `${fmtInt(byDay[day].length)} new` : fmtDay(day)}</div></div>
          <div className="new-ads-list">
            {byDay[day].length ? byDay[day].map((a) => (<button key={a.adId} type="button" className="new-ad" title={a.name} onClick={() => onOpen(a)}>
                <Thumb src={a.thumbnailUrl} alt=""/>
                <span className="new-ad-name">{a.name}</span>
                <SourcePill source={a.tags.source} confirmed={a.tags.confirmed}/>
              </button>)) : <span className="small muted">No new ads.</span>}
          </div>
        </div>))}
    </Card>);
}

/** What a person settles for a creative (backend taxonomy.OWN_AD_FIELDS), and which word list each uses. */
const SETTLE = [['hook_type', 'Hook type'], ['visual_style', 'Visual style'], ['print', 'Print'], ['color', 'Color'],
    ['category', 'Category'], ['offer', 'Offer'], ['audience', 'Audience']];
const FIX_PAGE = 5;
const PRODUCTS_SHOWN = 6;

/** The creatives to check first (owner, 22 Dec 2026; CREATIVE_TAG_DETAILS): the biggest spenders nobody has settled,
 * then any whose copies disagree. One save settles every copy. */
function FixFirstCard({ brand, fix, tax, products, m, disabled, onSaved }) {
    const [settled, setSettled] = useState({});   // saved here: off the list at once, before everything is read again
    useEffect(() => { setSettled({}); }, [fix]);
    const left = useMemo(() => fix.creatives.filter((c) => !settled[c.adId]), [fix, settled]);
    const [page, setPage] = useState(0);
    const pages = Math.max(1, Math.ceil(left.length / FIX_PAGE));
    const at = Math.min(page, pages - 1);
    const pg = { page: at, pages, setPage, from: at * FIX_PAGE + 1, to: Math.min(left.length, (at + 1) * FIX_PAGE), total: left.length };
    return (<Card flush className="mb-16" title="Fix first"
      sub={`The ${fmtInt(fix.top)} creatives with the most spend in these dates: ${fmtInt(fix.done)} checked by a person. Other creatives are added when their copies have different tags.`}>
      {!left.length ? <Empty icon="check" title="All checked">Nothing to fix in these dates.</Empty>
          : left.slice(at * FIX_PAGE, (at + 1) * FIX_PAGE).map((c) => (<CreativeToFix key={c.adId} brand={brand} c={c} tax={tax} products={products} m={m} disabled={disabled}
              onSaved={() => { setSettled((s) => ({ ...s, [c.adId]: true })); onSaved(); }}/>))}
      <Pager pg={pg} noun="creatives"/>
    </Card>);
}

/** One creative: its picture and words beside the tags to settle. A tag that is unclear, or on which its copies
 * disagree, starts empty, so somebody has to choose it. */
function CreativeToFix({ brand, c, tax, products, m, disabled, onSaved }) {
    const toast = useToast();
    const [tags, setTags] = useState(() => Object.fromEntries([...SETTLE.map(([k]) => k), 'product_handle'].map((k) => [k, c.tags[k] ?? ''])));
    const [saving, setSaving] = useState(false);
    const missing = SETTLE.filter(([k]) => !tags[k]).map(([, label]) => label);
    const copies = c.copies;
    const save = async () => {
        setSaving(true);
        try {
            const r = await api.patch(`/creative/tags/${encodeURIComponent(c.adId)}${qs({ brand })}`, tags);
            toast.ok(`Saved for ${r.saved} ${r.saved === 1 ? 'ad' : 'ads'}.`);
            onSaved();
        }
        catch (e) {
            toast.error(e);
            setSaving(false);
        }
    };
    return (<section aria-label={c.name} style={{ display: 'flex', flexWrap: 'wrap', gap: 16, padding: 16, borderTop: '1px solid var(--line-2)' }}>
      <b style={{ flex: '1 0 100%', overflowWrap: 'anywhere' }}>{c.name}</b>
      <div style={{ flex: '1 1 220px', maxWidth: 320, minWidth: 0 }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {c.thumbnailUrl ? <img src={c.thumbnailUrl} alt={`Ad: ${c.name}`} loading="lazy" referrerPolicy="no-referrer" style={{ width: '100%', maxHeight: 320, objectFit: 'contain', borderRadius: 10, background: 'var(--surface-3)', display: 'block' }}/>
            : <div className="small muted">No picture from Meta.</div>}
        <div className="small muted mt-4">{m(c.spend)} spend · ROAS {roas(c.roas)} · {fmtInt(c.purchases)} purchases · {c.productType ?? 'Product type not known'}{copies > 1 ? <span title={c.names.join('\n')}> · {fmtInt(copies)} copies</span> : null}</div>
        {c.headline || c.primaryText ? <p className="small mt-4" style={{ overflowWrap: 'anywhere' }}>{c.headline ? <b>{c.headline} </b> : null}{(c.primaryText ?? '').slice(0, 180)}</p> : null}
      </div>
      <div style={{ flex: '3 1 300px', minWidth: 0 }}>
        <div className="form-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))' }}>
          {SETTLE.map(([k, label]) => (<Field key={k} label={label} hint={c.disagree[k] ? `Copies say: ${c.disagree[k].map(tagLabel).join(', ')}` : undefined}>
              <select className="select" aria-label={label} value={tags[k]} disabled={disabled} onChange={(e) => setTags({ ...tags, [k]: e.target.value })}>
                <option value="">Choose…</option>
                {(tax[k] ?? []).map((v) => <option key={v} value={v}>{tagLabel(v)}</option>)}
              </select>
            </Field>))}
          <ProductChoice products={products} value={tags.product_handle} disabled={disabled} disagree={c.disagree.product_handle} onChange={(v) => setTags({ ...tags, product_handle: v })}/>
        </div>
        <div className="row-wrap mt-12">
          <Button size="sm" variant="primary" icon="check" loading={saving} disabled={disabled || missing.length > 0} onClick={save}>{copies > 1 ? `Save for all ${copies} copies` : 'Save'}</Button>
          {missing.length ? <span className="small muted">Still to choose: {missing.join(', ')}</span> : null}
        </div>
      </div>
    </section>);
}

/** The one product an ad shows, found by its title; none when it shows a range. */
function ProductChoice({ products, value, disabled, disagree, onChange }) {
    const [search, setSearch] = useState('');
    const titleOf = (handle) => products.find((p) => p.handle === handle)?.title ?? handle;
    const words = search.toLowerCase().split(/\s+/).filter(Boolean);
    const found = words.length ? products.filter((p) => words.every((w) => p.title.toLowerCase().includes(w))).slice(0, PRODUCTS_SHOWN) : [];
    const hint = disagree ? `Copies say: ${disagree.map((h) => (h ? titleOf(h) : 'a range')).join(', ')}` : 'Leave empty when the ad shows a range or several products.';
    return (<Field label="Product" full hint={hint}>
      {value ? (<div className="row-wrap"><Pill tone="info">{titleOf(value)}</Pill><Button size="sm" variant="ghost" disabled={disabled} onClick={() => onChange('')}>Remove</Button></div>)
          : (<><input className="input" type="search" aria-label="Search products" placeholder="Search products by name" value={search} disabled={disabled} onChange={(e) => setSearch(e.target.value)}/>
              {words.length ? (<div className="row-wrap mt-4">{found.map((p) => (<Button key={p.handle} size="sm" onClick={() => { onChange(p.handle); setSearch(''); }}>{p.title}</Button>))}
                {!found.length ? <span className="small muted">No product with these words.</span> : null}</div>) : null}</>)}
    </Field>);
}

const AD_STATES = [['', 'All'], ['new', 'New'], ['untagged', 'Not tagged'], ['review', 'To review']];

export function AdTagsTab({ brand, range, verdict, show, setFilter }) {
    // One request for the tab (GET /api/batch, the "Light pages" rule); "Tag all" keeps its own, as it is asked
    // again while tagging runs.
    // Made by (owner, 14 Dec 2026) rides in the same request while CREATIVE_CREATORS is on.
    const { me } = useApp();
    const makersOn = !(me.pagesOff ?? []).includes('creativeCreators');
    const signedIn = useSignedIn();
    const { q, fresh, tax, productList, makers } = useBatch({
        q: `/creative/patterns${qs({ brand, from: range.from, to: range.to })}`,
        fresh: `/creative/new-ads${qs({ brand })}`,
        tax: '/creative/taxonomy',
        productList: `/creative/products${qs({ brand })}`,
        makers: makersOn ? `/creative/makers${qs({ brand })}` : null,
    });
    const [search, setSearch] = useState('');
    const [maker, setMaker] = useState('');
    const [savedMakers, setSavedMakers] = useState({});   // saves made here, shown without reading everything again
    useEffect(() => { setSavedMakers({}); }, [brand, makers.data]);
    const madeBy = useMemo(() => ({ ...(makers.data?.madeBy ?? {}), ...savedMakers }), [makers.data, savedMakers]);
    const people = makers.data?.people ?? [];
    const saveMakers = (patch) => setSavedMakers((m) => ({ ...m, ...patch }));
    // The column and filter show once there is someone to pick (or a maker saved before someone left the team).
    const showMakers = makersOn && (people.length > 0 || Object.values(madeBy).some(Boolean));
    const [editing, setEditing] = useState(null);
    const [varying, setVarying] = useState(null);
    const changed = () => { q.reload(); tagsChanged(); };
    const { busy, run } = useAction(changed);
    // The ads that delivered in the period, and after them the new ones that have not delivered yet.
    const { all, made, states } = useMemo(() => {
        const delivered = q.data?.ads ?? [];
        const ids = new Set(delivered.map((a) => a.adId));
        const list = [...delivered, ...(fresh.data?.ads ?? []).filter((a) => !ids.has(a.adId))];
        const when = new Map((fresh.data?.ads ?? []).map((a) => [a.adId, a.createdAt]));
        return { all: list, made: when, states: {
            '': list,
            new: list.filter((a) => when.has(a.adId)),
            untagged: list.filter((a) => !a.tags.source),
            review: list.filter((a) => a.tags.source === 'ai' && !a.tags.confirmed && a.verdict !== 'insufficient_data'),
        } };
    }, [q.data, fresh.data]);
    const review = show === 'review';
    const rows = useMemo(() => (states[show] ?? all).filter((a) => (!verdict || a.verdict === verdict)
        && (!maker || (maker === 'none' ? !madeBy[a.adId] : madeBy[a.adId] === maker))
        && (!search || `${a.name} ${a.headline ?? ''} ${a.primaryText ?? ''}`.toLowerCase().includes(search.toLowerCase()))), [all, states, show, verdict, search, maker, madeBy]);
    const pg = usePaged(rows);
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={8}/>;
    const d = q.data;
    const m = money(d.currency);
    const demo = d.source === 'demo';
    const details = !!d.fixFirst;   // CREATIVE_TAG_DETAILS: copies share their tags and one save covers them all
    // Claude's unconfirmed tags, highest spend first; the server picks the old ones among them.
    const again = rows.filter((a) => a.tags.source === 'ai' && !a.tags.confirmed)
        .sort((a, b) => b.sums.spend - a.sums.spend).map((a) => a.adId);
    const tagNewest = (key, limit) => run(key, () => api.post(`/creative/tags/run${qs({ brand })}`, { limit }), (r) => `Claude tagged ${r.tagged} ads; ${r.untaggedLeft} left.`);
    return (<>
      {details && productList.error ? <div className="callout warn mb-12"><div>Products could not be read, so tags cannot be saved now. Reload the page to try again. {productList.error.message}</div></div> : null}
      {details && !demo && tax.data ? <FixFirstCard brand={brand} fix={d.fixFirst} tax={tax.data} products={productList.data?.products ?? []} m={m}
        disabled={!productList.data} onSaved={changed}/> : null}
      {fresh.data && !demo ? <NewAdsCard data={fresh.data} busy={busy === 'tagNew'}
        onTag={() => tagNewest('tagNew', Math.min(fresh.data.untagged, 50))} onOpen={setEditing}/> : null}
      {fresh.error ? <div className="callout warn mb-12"><div>New ads could not be read: {fresh.error.message}</div></div> : null}
      <div className="toolbar">
        <div className="seg sm" role="group" aria-label="Which ads">
          {AD_STATES.map(([k, l]) => (<button key={k} type="button" aria-pressed={show === k} onClick={() => setFilter({ show: k, review: '' })}
              title={k === 'review' ? "Claude's tags on ads with enough spend to be judged; small ads do not change any decision" : undefined}>{l} · {fmtInt(states[k].length)}</button>))}
        </div>
        <select className="select sm" style={{ width: 'auto' }} value={verdict} onChange={(e) => setFilter({ verdict: e.target.value })} aria-label="Verdict">
          <option value="">All verdicts</option>
          {Object.entries(VERDICT).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
        {showMakers ? (<select className="select sm" style={{ width: 'auto' }} value={maker} onChange={(e) => setMaker(e.target.value)} aria-label="Made by">
          <option value="">Anyone made it</option>
          <option value="none">Made by: not set</option>
          {people.map((p) => <option key={p.id} value={p.id}>Made by {p.name}</option>)}
        </select>) : null}
        <input className="input sm" style={{ width: 240 }} placeholder="Search name or copy" value={search} onChange={(e) => setSearch(e.target.value)}/>
        <span className="small muted" style={{ marginLeft: 'auto' }}>{rows.length} ads</span>
        {makersOn && people.length && !demo ? <MadeByAll brand={brand} adIds={rows.map((a) => a.adId)} people={people} onSaved={saveMakers}/> : null}
        {review && rows.length && !demo ? <Button size="sm" icon="check" loading={busy === 'confirmAds'}
          onClick={() => { if (window.confirm(`Confirm Claude's tags on all ${rows.length} ads shown${details ? ' and their copies' : ''}?`)) run('confirmAds', () => api.post(`/creative/tags/confirm${qs({ brand })}`, { adIds: rows.map((a) => a.adId) }), (r) => `Confirmed ${r.confirmed} ads.`); }}>Confirm all {fmtInt(rows.length)} shown</Button> : null}
        <Button size="sm" icon="sparkle" variant="primary" disabled={demo || !states.untagged.length} loading={busy === 'tag'}
          onClick={() => tagNewest('tag', 20)}>Tag 20 with Claude</Button>
        <TagAllButton brand={brand} kind="ads" disabled={demo} onDone={q.reload}/>
        <Button size="sm" icon="sparkle" disabled={demo || !again.length} loading={busy === 'retag'}
          title="Claude looks again at 20 of the ads shown, highest spend first, whose tags it made before it could see their picture and text. Tags you set or confirmed stay."
          onClick={() => run('retag', () => api.post(`/creative/tags/run${qs({ brand })}`, { retag: true, limit: 20, adIds: again }),
            (r) => (r.tagged || r.failed.length ? `Claude re-tagged ${r.tagged} ads${r.failed.length ? `, ${r.failed.length} failed` : ''}; ${r.oldLeft} old ones left.` : 'No old tags left to redo in these ads.'))}>Re-tag 20</Button>
      </div>
      {demo ? <div className="callout info mb-12"><div>Sample ads: tags can be set once an ad account is connected.</div></div> : null}
      {makers.error ? <div className="callout warn mb-12"><div>Made by could not be read: {makers.error.message}</div></div> : null}
      {makersOn && makers.data && !people.length && !demo ? <p className="small muted mb-12">{noTeamText(signedIn)}</p> : null}
      <div className="card flush"><div className="table-wrap"><table className="t compact">
        <thead><tr><th/><th>Ad</th>{showMakers ? <th>Made by</th> : null}<th>Hook</th><th>Visual</th><th>Format</th><th>Print / color</th><th>Category · product</th><th>Collection · season</th><th className="r">Spend</th><th className="r">ROAS</th><th className="r">CTR</th><th>Verdict</th><th>Tags</th><th/></tr></thead>
        <tbody>{pg.items.map((a) => (<tr key={a.adId} className={demo ? undefined : 'clickable'} onClick={demo ? undefined : () => setEditing(a)}>
            <td style={{ width: 52 }}><Thumb src={a.thumbnailUrl} alt={a.name}/></td>
            <td className="title-cell"><span className="ttl" title={a.name}>{made.has(a.adId) ? <Pill tone="accent" title={`Made in Meta on ${fmtDay(made.get(a.adId))}`}>New · {fmtDay(made.get(a.adId))}</Pill> : null} {a.name}</span><span className="sub" title={a.primaryText ?? ''}>{a.tags.hook_text ? `“${a.tags.hook_text}”` : (a.headline || a.primaryText || '')}</span></td>
            {showMakers ? <td onClick={(e) => e.stopPropagation()}><MadeByCell brand={brand} adId={a.adId} people={people} madeBy={madeBy[a.adId]} onSaved={saveMakers} disabled={demo || !makers.data}/></td> : null}
            <td className="small nowrap">{tagLabel(a.tags.hook_type)}{a.tags.offer ? <div className="faint xs">{tagLabel(a.tags.offer)}</div> : null}{a.tags.audience ? <div className="faint xs">For: {tagLabel(a.tags.audience)}</div> : null}</td>
            <td className="small nowrap">{tagLabel(a.tags.visual_style)}</td>
            <td className="small nowrap">{tagLabel(a.tags.format)}</td>
            <td className="small nowrap">{tagLabel(a.tags.print)} · {tagLabel(a.tags.color)}</td>
            <td className="small">{a.tags.product_type ?? tagLabel(a.tags.category)}<div className="faint xs">{a.productTitle ?? 'Range / not known'}</div></td>
            <td className="small">{a.collectionTitle ?? a.tags.collection ?? <span className="faint">No collection link</span>}<div className="faint xs">{tagLabel(a.tags.season)}</div></td>
            <td className="r">{m(a.sums.spend)}</td>
            <td className="r"><b>{roas(a.rates.roas)}</b></td>
            <td className="r">{pct(a.rates.ctr)}</td>
            <td><VerdictPill verdict={a.verdict}/></td>
            <td><SourcePill source={a.tags.source} confirmed={a.tags.confirmed}/></td>
            <td onClick={(e) => e.stopPropagation()}>{a.verdict === 'winner' && !demo
                ? <Button size="sm" variant="ghost" icon="sparkle" onClick={() => setVarying(a)}>Variations</Button> : null}</td>
          </tr>))}</tbody>
      </table></div>
      {!rows.length ? <Empty icon="image" title="No ads match">{all.length ? 'Change the filters or the period.' : 'No ads delivered in this period.'}</Empty> : null}
      <Pager pg={pg} noun="ads"/>
      </div>
      {editing && tax.data && (!details || productList.data) ? (<AdTagDialog brand={brand} editing={editing} details={details} tax={tax.data} products={productList.data?.products ?? []}
          onClose={() => setEditing(null)} onSaved={changed}/>) : null}
      {varying ? <AdVariationsDialog brand={brand} ad={varying} onClose={() => setVarying(null)}/> : null}
    </>);
}

/** The box that edits one ad's tags. `details` (CREATIVE_TAG_DETAILS): every tag is sent, and saved for all copies, so
 *  the product is only the one a person or Claude stored, never the guess from the ad's link: empty can mean "a range". */
function AdTagDialog({ brand, editing, details, tax, products, onClose, onSaved }) {
    const initial = { ...editing.tags, product_handle: (details ? editing.tags.product_handle : editing.tags.product) ?? '' };
    return (<TagDialog title="Ad tags" sub={details ? `${editing.name} · saved for all its copies` : editing.name} initial={initial} onClose={onClose}
      onSave={async (body, all) => { await api.patch(`/creative/tags/${encodeURIComponent(editing.adId)}${qs({ brand })}`, details ? all : body); onSaved(); }}
      fields={[
        { key: 'hook_type', label: 'Hook type', options: tax.hook_type },
        { key: 'visual_style', label: 'Visual style', options: tax.visual_style },
        { key: 'print', label: 'Print', options: tax.print },
        { key: 'color', label: 'Color', options: tax.color },
        { key: 'category', label: 'Category', options: tax.category },
        ...(details ? [{ key: 'offer', label: 'Offer', options: tax.offer }, { key: 'audience', label: 'Audience', options: tax.audience }] : []),
        { key: 'product_handle', label: 'Product (only if the ad shows one)', options: products.map((x) => [x.handle, x.title]) },
        { key: 'hook_text', label: 'Hook (opening line)' },
      ]}/>);
}

/** The same box for a page that has not read the tag lists and products (Winners): read when it opens. */
export function EditAdTags({ brand, ad, details, onClose, onSaved }) {
    const { tax, productList } = useBatch({ tax: '/creative/taxonomy', productList: `/creative/products${qs({ brand })}` });
    const error = tax.error ?? productList.error;
    if (tax.data && productList.data)
        return <AdTagDialog brand={brand} editing={ad} details={details} tax={tax.data} products={productList.data.products ?? []} onClose={onClose} onSaved={onSaved}/>;
    return (<Dialog title="Ad tags" sub={ad.name} onClose={onClose}>
      {error ? <ErrorState error={error} onRetry={tax.reload}/> : <LoadingBlock rows={4}/>}
    </Dialog>);
}

/** Claude's variations of one winning ad: one variable changes, the rest is kept. Each can be saved
 * as a concept (and from there get a designer brief). */
function AdVariationsDialog({ brand, ad, onClose }) {
    const toast = useToast();
    const [state, setState] = useState({ loading: true, data: null, error: null });
    const [saved, setSaved] = useState({});
    useEffect(() => {
        let gone = false;
        api.post(`/creative/ads/${encodeURIComponent(ad.adId)}/variations${qs({ brand })}`)
            .then((data) => { if (!gone) setState({ loading: false, data, error: null }); })
            .catch((error) => { if (!gone) setState({ loading: false, data: null, error }); });
        return () => { gone = true; };
    }, [brand, ad.adId]);
    const save = async (v, i) => {
        setSaved((s) => ({ ...s, [i]: 'saving' }));
        try {
            await api.post(`/creative/concepts${qs({ brand })}`, {
                title: v.label, hook: v.hook, angle: v.what_changed, message: v.why, origin: 'ai',
                evidence: [`Variation of the winning ad "${ad.name}" (ROAS ${ad.rates.roas ?? '—'}x); changes the ${state.data.variable} only.`],
            });
            setSaved((s) => ({ ...s, [i]: 'saved' }));
        }
        catch (e) {
            toast.error(e);
            setSaved((s) => ({ ...s, [i]: null }));
        }
    };
    const d = state.data;
    return (<Dialog title="Variations from a winning ad" sub={ad.name} onClose={onClose} wide footer={<Button variant="ghost" onClick={onClose}>Close</Button>}>
      {state.loading ? <LoadingBlock rows={4}/> : state.error ? <ErrorState error={state.error}/> : (<div className="col" style={{ gap: 12 }}>
          <div className="small"><b>Keep the same:</b> {d.kept} <span className="faint">(changing only: {tagLabel(d.variable)})</span></div>
          {d.variations.map((v, i) => (<Card key={i} flush className="pad-sm" title={v.label}
              actions={saved[i] === 'saved' ? <Pill tone="ok">Saved to Concepts</Pill>
                  : <Button size="sm" variant="ghost" icon="star" loading={saved[i] === 'saving'} onClick={() => save(v, i)}>Save to Concepts</Button>}>
              <div className="small"><b>Hook:</b> &ldquo;{v.hook}&rdquo;</div>
              <div className="small mt-4"><b>What changes:</b> {v.what_changed}</div>
              <div className="small faint mt-4">{v.why}</div>
            </Card>))}
          {d.cost_usd ? <div className="faint xs">Claude cost: ${Number(d.cost_usd).toFixed(2)}</div> : null}
        </div>)}
    </Dialog>);
}

/* ------------------------------------------------------------------ Product context tab */
/** Under a product's category or season: what the rule check says, when it disagrees with Claude. */
function ruleHint(p, key, value) {
    const want = p.rule?.[key];
    if (p.source !== 'ai' || p.confirmed || !want || want === value) return null;
    return <div className="xs" style={{ color: 'var(--warn)' }} title="From the Shopify product type or title">Rule: {tagLabel(want)}</div>;
}

export function ProductsTab({ brand }) {
    // One request for the tab (GET /api/batch, the "Light pages" rule); "Tag all" keeps its own, as it is asked
    // again while tagging runs.
    const { q, rules, tax } = useBatch({
        q: `/creative/products${qs({ brand })}`,
        rules: `/creative/rules${qs({ brand })}`,
        tax: '/creative/taxonomy',
    });
    const [status, setStatus] = useState('all');
    const [category, setCategory] = useState('');
    const [print, setPrint] = useState('');
    const [search, setSearch] = useState('');
    const [editing, setEditing] = useState(null);
    const changed = () => { q.reload(); tagsChanged(); };
    const { busy, run } = useAction(changed);
    const all = q.data?.products ?? [];
    const counts = useMemo(() => ({
        all: all.length,
        untagged: all.filter((p) => !p.source).length,
        review: all.filter((p) => p.source === 'ai' && !p.confirmed).length,
        done: all.filter((p) => p.source && (p.confirmed || p.source === 'manual')).length,
    }), [all]);
    const rows = useMemo(() => all.filter((p) => (status === 'all'
        || (status === 'untagged' && !p.source)
        || (status === 'review' && p.source === 'ai' && !p.confirmed)
        || (status === 'done' && p.source && (p.confirmed || p.source === 'manual')))
        && (!category || p.category === category) && (!print || p.print === print)
        && (!search || `${p.title} ${p.product_type}`.toLowerCase().includes(search.toLowerCase()))), [all, status, category, print, search]);
    const pg = usePaged(rows);
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={8}/>;
    const demo = rules.data?.source === 'demo';
    const untagged = counts.untagged;
    return (<>
      <div className="toolbar">
        <div className="seg sm" role="group" aria-label="Tag status">
          {[['all', 'All'], ['untagged', 'Not tagged'], ['review', 'To review'], ['done', 'Confirmed']].map(([k, l]) => (
            <button key={k} type="button" aria-pressed={status === k} onClick={() => setStatus(k)}>{l} · {fmtInt(counts[k])}</button>))}
        </div>
        <select className="select sm" style={{ width: 'auto' }} value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
          <option value="">All categories</option>
          {(tax.data?.category ?? []).map((c) => <option key={c} value={c}>{tagLabel(c)}</option>)}
        </select>
        <select className="select sm" style={{ width: 'auto' }} value={print} onChange={(e) => setPrint(e.target.value)} aria-label="Print">
          <option value="">All prints</option>
          {(tax.data?.print ?? []).map((c) => <option key={c} value={c}>{tagLabel(c)}</option>)}
        </select>
        <input className="input sm" style={{ width: 220 }} placeholder="Search title or type" value={search} onChange={(e) => setSearch(e.target.value)}/>
      </div>
      <div className="toolbar">
        <span className="small muted">{fmtInt(rows.length)} products</span>
        <span style={{ marginLeft: 'auto' }}/>
        <Button size="sm" icon="refresh" disabled={demo} loading={busy === 'sync'} onClick={() => run('sync', () => api.post(`/creative/products/sync${qs({ brand })}`), (r) => (r.collectionsError ? `Read ${r.products} products. ${r.collectionsError}` : `Read ${r.products} products and ${r.collections ?? 0} collections from Shopify.`))}>Sync from Shopify</Button>
        <Button size="sm" icon="sparkle" variant="primary" disabled={demo || !untagged} loading={busy === 'tag'} onClick={() => run('tag', () => api.post(`/creative/products/tag${qs({ brand })}`, { limit: 20 }), (r) => `Claude tagged ${r.tagged} products; ${r.untaggedLeft} left.`)}>Tag 20 with Claude</Button>
        <TagAllButton brand={brand} kind="products" disabled={demo} onDone={q.reload}/>
      </div>
      {counts.review && !demo ? (<div className="callout info mb-12 row-wrap" style={{ alignItems: 'center', gap: 10 }}>
          <div style={{ flex: '1 1 320px' }}><b>{fmtInt(counts.review)} products wait for review.</b> Most need no one: the rule check confirms the ones whose Shopify type or title says the same as Claude (free, no Claude call).</div>
          <Button size="sm" icon="check" variant="primary" loading={busy === 'rules'} onClick={() => run('rules', () => api.post(`/creative/products/auto-confirm${qs({ brand })}`), (r) => `Confirmed ${r.confirmed} products the rules agree with; ${r.needReview} left to review.`)}>Check with rules</Button>
          <Button size="sm" icon="sparkle" loading={busy === 'apply'} onClick={() => { if (window.confirm('Where the rules know the category and Claude chose another, use the category from the rules (e.g. Christmas stocking: Accessories)?')) run('apply', () => api.post(`/creative/products/apply-rules${qs({ brand })}`), (r) => `The rules set the category of ${r.changed} products.`); }}>Use the rules for the rest</Button>
          {status === 'review' && rows.length ? <Button size="sm" variant="ghost" loading={busy === 'confirmAll'} onClick={() => { if (window.confirm(`Confirm Claude's tags on all ${rows.length} products shown, as they are?`)) run('confirmAll', () => api.post(`/creative/products/confirm${qs({ brand })}`, { handles: rows.map((x) => x.handle) }), (r) => `Confirmed ${r.confirmed} products.`); }}>Confirm all {fmtInt(rows.length)} shown</Button> : null}
        </div>) : null}
      {demo ? <div className="callout info mb-12"><div>Product context is read from Shopify once an ad account is connected; the page is showing sample data.</div></div> : null}
      <div className="card flush"><div className="table-wrap"><table className="t compact">
        <thead><tr><th/><th>Product</th><th>Print</th><th>Color</th><th>Category</th><th>Season fit</th><th>Tags</th><th/></tr></thead>
        <tbody>{pg.items.map((p) => (<tr key={p.handle} className="clickable" onClick={() => setEditing(p)}>
            <td style={{ width: 52 }}><Thumb src={p.image_url} alt={p.title}/></td>
            <td className="title-cell"><span className="ttl" title={p.title}>{p.title}</span><span className="sub">{p.product_type || p.handle}</span></td>
            <td className="small nowrap">{tagLabel(p.print)}</td>
            <td className="small nowrap">{tagLabel(p.color)}</td>
            <td className="small nowrap">{tagLabel(p.category)}{ruleHint(p, 'category', p.category)}</td>
            <td className="small nowrap">{tagLabel(p.season_fit)}{ruleHint(p, 'season', p.season_fit)}</td>
            <td><SourcePill source={p.source} confirmed={p.confirmed}/></td>
            <td onClick={(e) => e.stopPropagation()}>{p.source === 'ai' && !p.confirmed ? <Button size="sm" variant="ghost" icon="check" loading={busy === p.handle}
                onClick={() => run(p.handle, () => api.patch(`/creative/products/${encodeURIComponent(p.handle)}${qs({ brand })}`, { confirmed: true }), 'Confirmed.')}>Confirm</Button> : null}</td>
          </tr>))}</tbody>
      </table></div>
      {!rows.length ? <Empty icon="sheet" title="No products here">{q.data.products?.length ? 'Change the filter.' : demo ? 'Shown once an ad account is connected.' : 'Sync products from Shopify to see them here.'}</Empty> : null}
      <Pager pg={pg} noun="products"/>
      </div>
      {editing && tax.data ? (<TagDialog title="Product attributes" sub={editing.title} initial={editing} onClose={() => setEditing(null)}
          onSave={async (body) => { await api.patch(`/creative/products/${encodeURIComponent(editing.handle)}${qs({ brand })}`, body); changed(); }}
          fields={[
            { key: 'print', label: 'Print', options: tax.data.print },
            { key: 'color', label: 'Color', options: tax.data.color },
            { key: 'category', label: 'Category', options: tax.data.category },
            { key: 'season_fit', label: 'Season fit', options: tax.data.season_fit },
          ]}/>) : null}
    </>);
}

/** Tag every untagged product or ad in the background. Shows progress while it runs; stops by itself
 * at this week's Claude limit (start again next week to continue). Reloads the list when it finishes. */
function TagAllButton({ brand, kind, disabled, onDone }) {
    const state = useApi(`/creative/tag-all${qs({ brand })}`);
    const toast = useToast();
    const [starting, setStarting] = useState(false);
    const job = state.data?.[kind] ?? { status: 'idle' };
    const running = job.status === 'running';
    const was = useRef(job.status);
    useEffect(() => {
        if (!running) return undefined;
        const timer = setInterval(() => { state.reload(); onDone?.(); }, 5000);
        return () => clearInterval(timer);
    }, [running]); // eslint-disable-line react-hooks/exhaustive-deps
    useEffect(() => {
        if (was.current === 'running' && job.status !== 'running') {
            onDone?.();
            tagsChanged();
            if (job.message) (job.status === 'done' ? toast.ok : toast.info)(job.message);
        }
        was.current = job.status;
    }, [job.status]); // eslint-disable-line react-hooks/exhaustive-deps
    const start = async () => {
        setStarting(true);
        try {
            await api.post(`/creative/tag-all${qs({ brand, kind })}`);
            state.reload();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setStarting(false);
        }
    };
    const label = kind === 'ads' ? 'ads' : 'products';
    return (<span className="row" style={{ gap: 8 }}>
      <Button size="sm" icon="sparkle" disabled={disabled} loading={starting || running} onClick={start}
        title={`Tags every untagged ${label} in the background, 3 at a time, until none is left or this week's Claude limit is reached.`}>
        {running ? 'Tagging all…' : 'Tag all with Claude'}
      </Button>
      {running ? <span className="small muted">{fmtInt(job.tagged)} done{job.failed ? `, ${job.failed} failed` : ''}{job.left !== null && job.left !== undefined ? `, ${fmtInt(job.left)} left` : ''}</span> : null}
      {!running && job.status === 'stopped' ? <span className="small" style={{ color: 'var(--warn)' }} title={job.message ?? ''}>Stopped at this week’s Claude limit ({fmtInt(job.tagged)} done). Start again on Monday.</span> : null}
      {!running && job.status === 'failed' ? <span className="small" style={{ color: 'var(--crit)' }}>{job.message}</span> : null}
    </span>);
}
