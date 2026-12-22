'use client';
/*
 * Instagram > Collaborations (owner, 17 Dec 2026; docs/plans/instagram-creators.md): barter gift rounds, never paid.
 * One round is one creator and one brand, from Shortlisted through reaching out, the gift, the post, rights and Closed.
 * Every stage can be dated or skipped by hand; the server works out what is due next from the team's timings and
 * days off. "Gift sent" is a date the team types (owner's decision 2A: Amazon MCF is left out). Send a gift (owner, 21 Dec
 * 2026) opens Instagram > Gift orders with the round's form, TEST ONLY: it never sets Gift sent (decision M1).
 *
 *   CollabsPage    the period's results per brand (gifts sent, posts received, code orders and net sales from the
 *                  creator's discount code, gift cost per post) and the rounds of one stage group, 15 a page (owner, 21 Dec 2026): one request.
 *   WeeklyOutreach the last eight weeks per brand (outreach, agreed, gifts sent, posted, conversion), read only when
 *                  "Show weeks" is pressed (owner, 18 Dec 2026: replaces the CPC sheet "weekly influencer status").
 *   CollabDrawer   opens over the page from ?collab=<id>: the stages, what is due next, the round's details in one
 *                  form, its code results, messages to copy, "Plan a reshare" in the calendar, and the history.
 * Code sales come from the Sync job's stored sales, never from Shopify; when they cannot be read the figures say "not
 * available" and the rest shows. Money is never added across currencies. Saves fail loudly (toast naming the creator).
 * With INSTAGRAM_NEW_LOOK on, the results show as figure tiles with two rates under them, and engagement is coloured
 * against the owner's cut-offs (docs/plans/instagram-look.md, 2.5).
 */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { useApp, useChangeable } from '../lib/app';
import { fmtDay, fmtInt } from '../lib/format';
import { IG_ROWS, personName } from '../lib/instagram';
import { useSearchParams } from '../lib/nav';
import {
    CLOSE_LABEL, GROUP_LABEL, PERIODS, centsToAmount, changedOnly, costPerPost, handleText, moneyLines, moneyText, postShareText, printsText, rateText, stageLabel, stageRows,
} from '../lib/instagramCreators';
import { resultsOn } from '../lib/instagramGiftResults';
import { giftParams, giftable } from '../lib/instagramGifts';
import { collabRates } from '../lib/instagramLook';
import { AddressLink } from './instagramGiftAddress';
import { RoundGifts } from './instagramGiftResults';
import { CREATOR_SQL, ItemHistory, ListSelect, Messages, useRecordSave } from './instagramCreators';
import { EngagementRate, useNewLook } from './instagramLook';
import { Products } from './instagramPost';
import { IgError, pageFoot, useReloadAfterPost } from './instagramWork';
import { Drawer } from './overlays';
import { BrandTag, Button, Card, Empty, ErrorState, Field, LoadingBlock, Paged, Pill } from './ui';

const GROUPS = ['', 'reaching', 'agreed', 'gifted', 'posted', 'closed'];
// One line per stage, also on a phone: name, date, then Today and Skip.
const STAGE_ROW = { display: 'grid', gridTemplateColumns: 'minmax(84px, 1fr) 150px 96px', gap: 6, alignItems: 'center' };
const FLAGS = [['disclosure_ok', 'Disclosed in the post'], ['partnership_label_ok', 'Paid partnership label on'], ['ad_code_received', 'Partnership-ad code received']];

export function CollabsPage({ brand, open }) {
    const [group, setGroup] = useState('');
    const [period, setPeriod] = useState(90);
    const [page, setPage] = useState(0);
    const q = useApi(`/instagram/creator-work/collabs${qs({ brand, group: group || undefined, period, page: page || undefined })}`);
    useReloadAfterPost(q);
    if (q.error) return <IgError error={q.error} onRetry={q.reload} file={CREATOR_SQL}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    return (<div className="layout-grid">
      <Results results={d.results} period={period} setPeriod={(p) => setPeriod(p)} open={open}/>
      <WeeklyOutreach brand={brand}/>
      <Card className="span-12" title="Gift rounds" sub={`${d.total} round${d.total === 1 ? '' : 's'}${group ? ` · ${GROUP_LABEL[group]}` : ' still open'}`}
        actions={<span className="seg sm" role="group" aria-label="Stage group">{GROUPS.map((g) => (
          <button key={g} type="button" aria-pressed={group === g} onClick={() => { setGroup(g); setPage(0); }}>{g ? GROUP_LABEL[g] : 'All open'}</button>))}</span>}
        foot={pageFoot({ page, total: d.total, size: d.page_size, onPage: setPage })}>
        {d.collabs.length ? (<div className="table-wrap"><table className="t compact">
          <thead><tr><th>Creator</th><th>For</th><th className="num">Round</th><th>Stage</th><th>Next</th><th>Owner</th></tr></thead>
          <tbody>{d.collabs.map((r) => (<tr key={r.id}>
            <td><button type="button" className="link-btn" onClick={() => open('collab', r.id)}>{handleText(r.handle)}</button></td>
            <td><BrandTag id={r.brand}/></td>
            <td className="num">{r.round}</td>
            <td><Pill>{stageLabel(r.stage, d.stages)}</Pill></td>
            <td className="small">{r.next.length ? `${r.next[0].label} ${handleText(r.handle)} · ${fmtDay(r.next[0].due_on)}` : '—'}</td>
            <td className="small">{r.owner_id ? personName(d.people, r.owner_id) : '—'}</td>
          </tr>))}</tbody>
        </table></div>) : <Empty icon="send" title="No gift rounds here">Start one from a creator&rsquo;s panel in Creators.</Empty>}
      </Card>
    </div>);
}

/** The period's four figures per brand, cost per post, and one line per creator. */
function Results({ results: r, period, setPeriod, open }) {
    const look = useNewLook();
    const { me } = useApp();
    const [, setSp] = useSearchParams();
    const toGifts = () => setSp(giftParams(window.location.search, ''));
    return (<Card className="span-12" title="Results" sub={`Gifts sent ${fmtDay(r.first)} to ${fmtDay(r.last)}. Code orders count each round's code for its window after the gift.`}
      actions={<span className="seg sm" role="group" aria-label="Period">{PERIODS.map((p) => (
        <button key={p} type="button" aria-pressed={period === p} onClick={() => setPeriod(p)}>{p} days</button>))}</span>}>
      {r.sales_available ? null : <p className="small" style={{ marginTop: 0 }}><Pill tone="warn">Not available</Pill> Code sales could not be read just now; the other figures are complete.</p>}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12 }}>
        {Object.entries(r.brands).map(([b, f]) => (<section key={b} aria-label={`${b} results`} className="col" style={{ gap: 6 }}>
          <BrandTag id={b}/>
          {look ? <LookFigures f={f} salesOn={r.sales_available}/> : (<>
            <div className="row-wrap" style={{ gap: 16 }}>
              <Figure label="Gifts sent" value={fmtInt(f.gifts)}/>
              <Figure label="Posts received" value={fmtInt(f.posts)} sub={postShareText(f)}/>
              <Figure label="Code orders" value={r.sales_available ? fmtInt(f.code_orders) : '—'}/>
              <Figure label="Code net sales" value={r.sales_available ? moneyText(f.net) : '—'}/>
            </div>
            <span className="muted small">Gift cost per post: {costPerPost(f)}{costedNote(f)}</span>
          </>)}
        </section>))}
      </div>
      {resultsOn(me) ? <p className="small" style={{ margin: '10px 0 0' }}>What gifts cost and brought in, Amazon sales included: <button type="button" className="link-btn" onClick={toGifts}>Gift orders</button></p> : null}
      {r.creators.length ? (<Paged rows={r.creators} size={IG_ROWS}>{(rows) => (<div className="table-wrap" style={{ marginTop: 12 }}><table className="t compact">
        <thead><tr><th>Creator</th><th className="num">Rounds</th><th className="num">Posts</th><th className="num" title="Likes and comments on a typical post ÷ followers">Engagement</th><th className="num">Code orders</th><th className="num">Net sales</th><th className="num">Rights given</th></tr></thead>
        <tbody>{rows.map((c) => (<tr key={c.creator_id ?? 'removed'}>
          <td>{c.creator_id ? <button type="button" className="link-btn" onClick={() => open('creator', c.creator_id)}>{handleText(c.handle)}</button> : <span className="muted">{c.label}</span>}</td>
          <td className="num">{c.rounds}</td><td className="num">{c.posts}</td><td className="num">{look ? <EngagementRate rate={c.engagement}/> : rateText(c.engagement)}</td>
          <td className="num">{r.sales_available ? fmtInt(c.code_orders) : '—'}</td>
          <td className="num">{r.sales_available ? moneyText(c.net) : '—'}</td>
          <td className="num">{c.rights_given}</td>
        </tr>))}</tbody>
      </table></div>)}</Paged>) : null}
    </Card>);
}

const costedNote = (f) => (f.costed_rounds < f.gifts ? ` (${f.costed_rounds} of ${f.gifts} gifts have a cost typed)` : '');

/** The new look (INSTAGRAM_NEW_LOOK; docs/plans/instagram-look.md, 2.5): the four figures as tiles, as on Sales, then
 * posts per gift, code orders per post and the gift cost per post. Code orders are not a share of posts, so no funnel. */
function LookFigures({ f, salesOn }) {
    const rates = collabRates(f, salesOn);
    return (<div className="ig-res">
      <div className="ig-res-figs">
        <Tile label="Gifts sent" value={fmtInt(f.gifts)}/>
        <Tile label="Posts received" value={fmtInt(f.posts)}/>
        <Tile label="Code orders" value={salesOn ? fmtInt(f.code_orders) : '—'}/>
        <Tile label="Code net sales" value={salesOn ? moneyText(f.net) : 'Not available'} lines={salesOn ? moneyLines(f.net) : undefined}/>
      </div>
      <p className="ig-res-rates">
        <span>Posts per gift <b>{rates.postsPerGift}</b></span>
        <span>Code orders per post <b>{rates.ordersPerPost}</b></span>
        <span>Gift cost per post <b>{costPerPost(f)}</b>{costedNote(f)}</span>
      </p>
    </div>);
}

/** `lines`: a sales figure in two currencies, one line each, so neither is hidden. */
function Tile({ label, value, lines = [value] }) {
    return (<div className="kpi"><span className="kpi-label">{label}</span>
      <span className={`kpi-value${value === '—' || value === 'Not available' ? ' na' : ''}`}>{lines.map((l) => <span key={l}>{l}</span>)}</span></div>);
}

/** Weekly outreach (owner, 18 Dec 2026: replaces the CPC sheet "weekly influencer status"): the last eight weeks per
 * brand, counted from the steps' dates. Read only when opened, so the page opens with no extra request. */
function WeeklyOutreach({ brand }) {
    const [shown, setShown] = useState(false);
    const q = useApi(shown ? `/instagram/creator-work/collabs/weeks${qs({ brand })}` : null);
    const toggle = <Button size="sm" variant="ghost" icon={shown ? 'chevronDown' : 'chevronRight'} onClick={() => setShown(!shown)}>{shown ? 'Hide weeks' : 'Show weeks'}</Button>;
    let body = null;
    if (shown && q.error) body = <ErrorState error={q.error} onRetry={q.reload}/>;
    else if (shown && !q.data) body = <LoadingBlock rows={4}/>;
    else if (shown) {
        body = (<>
          {q.data.read_all ? null : <p className="small" style={{ marginTop: 0 }}><Pill tone="warn">Partly counted</Pill> Only the first 2,000 recently changed rounds were read, so these counts may be low.</p>}
          {Object.entries(q.data.brands).map(([b, w]) => <OutreachWeeks key={b} brand={b} weeks={w}/>)}
        </>);
    }
    return (<Card className="span-12" title="Weekly outreach" sub="Monday to Sunday. Each step counts in the week of its date: Contacted, Agreed, Gift sent, Posted." actions={toggle}>
      {body}
    </Card>);
}

function OutreachWeeks({ brand, weeks }) {
    const line = (w, label) => (<tr key={label}>
      <td style={{ whiteSpace: 'nowrap' }}>{label}</td>
      <td className="num">{w.outreach}</td><td className="num">{w.outreach_new}</td><td className="num">{w.outreach_returning}</td>
      <td className="num">{w.agreed}</td><td className="num">{w.gifts}</td><td className="num">{w.posted}</td>
      <td className="num">{rateText(w.conversion)}</td>
    </tr>);
    return (<section aria-label={`${brand} weekly outreach`} className="col" style={{ gap: 6, marginTop: 8 }}>
      <BrandTag id={brand}/>
      <div className="table-wrap"><table className="t compact">
        <thead><tr><th>Week</th><th className="num">Outreach</th><th className="num">New</th><th className="num">Returning</th><th className="num">Agreed</th>
          <th className="num">Gifts sent</th><th className="num">Posted</th><th className="num" title="Agreed ÷ outreach in the same week">Conversion</th></tr></thead>
        <tbody>
          {weeks.weeks.map((w) => line(w, `${fmtDay(w.first)} – ${fmtDay(w.last)}`))}
          {line(weeks.total, 'All eight weeks')}
        </tbody>
      </table></div>
    </section>);
}

function Figure({ label, value, sub = '' }) {
    return (<div className="col" style={{ gap: 0 }}><span className="muted small">{label}</span><b style={{ fontSize: 20 }}>{value}</b>
      {sub ? <span className="muted small">{sub}</span> : null}</div>);
}

/** The round over the page, from the address's ?collab=. */
export function CollabDrawer({ collabId, onClose, onChanged, openCreator }) {
    const q = useApi(`/instagram/creator-work/collabs/${encodeURIComponent(collabId)}`, { remember: false });
    const r = q.data?.collab;
    return (<Drawer title={r ? `${handleText(r.handle)} · round ${r.round}` : 'Gift round'} onClose={onClose}>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={8}/>
        : <CollabBody page={q.data} onSaved={(d) => { q.setData(d); onChanged?.(); }} onReload={q.reload} openCreator={openCreator}/>}
    </Drawer>);
}

function CollabBody({ page, onSaved, onReload, openCreator }) {
    const r = page.collab;
    const canChange = useChangeable('instagram');
    const { save, saving } = useRecordSave(r, handleText(r.handle), `/instagram/creator-work/collabs/${r.id}`, onSaved, onReload);
    return (<div className="col" style={{ gap: 16, padding: '16px 18px 24px' }}>
      <div className="row-wrap" style={{ gap: 8 }}>
        <BrandTag id={r.brand}/>
        <Pill tone="info">{stageLabel(r.stage, page.stages)}</Pill>
        {r.creator_id ? <button type="button" className="link-btn" onClick={() => openCreator(r.creator_id)}>Open {handleText(r.handle)}</button> : <span className="muted">Removed creator</span>}
        {r.content_due ? <span className="small">Content due {fmtDay(r.content_due)}{r.content_due_by_hand ? ' (typed)' : ''}</span> : null}
        {r.close_outcome ? <Pill>{CLOSE_LABEL[r.close_outcome]}</Pill> : null}
        {r.archived ? <Pill tone="warn">Archived</Pill> : null}
        {canChange ? <SendGift round={r}/> : null}
      </div>
      {r.next.length ? (<ul className="col small" style={{ margin: 0, paddingLeft: 18, gap: 2 }}>
        {r.next.map((n) => <li key={n.kind}><b>{n.label} {handleText(r.handle)}</b> · {fmtDay(n.due_on)}{n.due_on < page.today ? <> <Pill tone="crit">Late</Pill></> : null}</li>)}</ul>) : null}
      <AddressLink key={r.id} round={r} link={page.address_link} onMade={(address_link) => onSaved({ ...page, address_link })} onFailed={onReload}/>
      <RoundGifts round={r} gifts={page.gifts} onChanged={() => { onSaved(page); onReload(); }}/>
      <Stages page={page} canChange={canChange} save={save} saving={saving}/>
      <CollabForm key={r.version} page={page} canChange={canChange} saving={saving === 'form'} onSave={(body) => save('form', body, { ok: `${handleText(r.handle)}: round saved.` })}/>
      <CodeResults code={r.code} hasCode={!!r.discount_code}/>
      {r.creator_id ? <Messages templates={page.templates} keys={['agreement', 'brief', 'arrival_check']}
        values={{ name: r.creator?.display_name, handle: r.handle, product: printsText(r.products), brand: r.brand }}/> : null}
      {canChange || r.reshare_post_id ? <Reshare page={page} canChange={canChange} save={save} saving={saving === 'reshare'}/> : null}
      <ItemHistory lines={page.history}/>
    </div>);
}

/** Each stage: a date, Skipped, or nothing. A typed date is saved when the box is left (typing a year changes the
 * box on every digit, so saving on each change would store year 2 first); the stage and Gift sent follow. */
function Stages({ page, canChange, save, saving }) {
    const r = page.collab;
    const mark = (key, entry, label) => save(`stage:${key}`, { stages: { [key]: entry } }, { ok: `${label} saved.` });
    // A refused date (out of range, or saved by someone else first) goes back to the stored one; the toast says why.
    const leave = async (box, s) => {
        if (box.value === s.on) return;
        if (!(await mark(s.key, box.value ? { on: box.value } : null, s.label))) box.value = s.on;
    };
    return (<section aria-label="Stages" className="col" style={{ gap: 4 }}>
      <h3 className="card-title">Stages</h3>
      {stageRows(r.stages, page.stages).map((s) => (<div key={s.key} style={STAGE_ROW}>
        <span className={s.on || s.skipped ? '' : 'muted'}>{s.label}</span>
        {s.skipped ? <span><Pill>Skipped</Pill></span>
          : <input key={`${s.key}:${s.on}`} className="input sm" type="date" aria-label={`${s.label} date`} readOnly={!canChange} disabled={saving === `stage:${s.key}`}
            defaultValue={s.on} onBlur={(e) => leave(e.target, s)}/>}
        <span className="row" style={{ gap: 2, whiteSpace: 'nowrap' }}>
          {canChange && !s.on && !s.skipped ? <Button size="sm" variant="ghost" aria-label={`${s.label}: today`} onClick={() => mark(s.key, { on: page.today }, s.label)}>Today</Button> : null}
          {canChange && !s.on && !s.skipped ? <Button size="sm" variant="ghost" aria-label={`Skip ${s.label}`} onClick={() => mark(s.key, { skipped: true }, s.label)}>Skip</Button> : null}
          {canChange && s.skipped ? <Button size="sm" variant="ghost" aria-label={`Undo skip ${s.label}`} onClick={() => mark(s.key, null, s.label)}>Undo skip</Button> : null}
        </span>
      </div>))}
    </section>);
}

function formOf(r) {
    return {
        owner_id: r.owner_id ?? '', channel: r.channel ?? '', products: r.products ?? [], discount_code: r.discount_code ?? '',
        gift_cost: centsToAmount(r.gift_cost_cents), content_due_on: r.content_due_on ?? '', posted_url: r.posted_url ?? '',
        posted_format: r.posted_format ?? '', content_file_url: r.content_file_url ?? '', not_posted_reason: r.not_posted_reason ?? '', rights_until: r.rights_until ?? '',
        close_outcome: r.close_outcome ?? '', notes: r.notes ?? '', archived: !!r.archived,
        ...Object.fromEntries(FLAGS.map(([k]) => [k, !!r[k]])),
    };
}

/** The round's details in one form and one Save. */
function CollabForm({ page, canChange, saving, onSave }) {
    const r = page.collab;
    const before = formOf(r);
    const [draft, setDraft] = useState(before);
    const set = (k, v) => setDraft((x) => ({ ...x, [k]: v }));
    const changes = changedOnly(before, draft);
    const ro = !canChange;
    const input = (k, label, props = {}) => (<Field label={label}><input className="input" aria-label={label} readOnly={ro} value={draft[k]} onChange={(e) => set(k, e.target.value)} {...props}/></Field>);
    return (<section aria-label="Round details" className="col" style={{ gap: 10 }}>
      <h3 className="card-title">Details</h3>
      <div className="row-wrap" style={{ gap: 8 }}>
        <Field label="Owner"><select className="input" aria-label="Owner" disabled={ro} value={draft.owner_id} onChange={(e) => set('owner_id', e.target.value)}>
          <option value="">Nobody yet</option>{page.people.filter((p) => p.active || p.id === draft.owner_id).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
        <ListSelect label="Contact by" kind="channel" lists={page.lists} value={draft.channel} disabled={ro} onChange={(v) => set('channel', v)}/>
      </div>
      <Products label="Prints sent" brand={r.brand} value={draft.products} readOnly={ro} onChange={(v) => set('products', v)}/>
      <div className="row-wrap" style={{ gap: 8 }}>
        {input('discount_code', 'Discount code (made in Shopify)', { maxLength: 40 })}
        {input('gift_cost', 'Gift cost (product cost, shop currency)', { inputMode: 'decimal', placeholder: '24.50', style: { width: 130 } })}
        {input('content_due_on', 'Content due (to change it)', { type: 'date' })}
      </div>
      <div className="row-wrap" style={{ gap: 8 }}>
        {input('posted_url', 'Link to their post', { type: 'url', placeholder: 'https://www.instagram.com/p/…', style: { minWidth: 260 } })}
        <ListSelect label="Posted as" kind="format" lists={page.lists} value={draft.posted_format} disabled={ro} onChange={(v) => set('posted_format', v)}/>
        {input('content_file_url', 'Content file (Dropbox or Drive link)', { type: 'url', placeholder: 'https://www.dropbox.com/…', style: { minWidth: 260 } })}
      </div>
      <div className="row-wrap" style={{ gap: 16 }}>{FLAGS.map(([k, label]) => (<label key={k} className="row small" style={{ gap: 6 }}>
        <input type="checkbox" disabled={ro} checked={draft[k]} onChange={(e) => set(k, e.target.checked)}/>{label}</label>))}</div>
      <div className="row-wrap" style={{ gap: 8 }}>
        {input('rights_until', 'Reshare rights until', { type: 'date' })}
        {input('not_posted_reason', 'Why not posted', { maxLength: 300 })}
        <Field label="Closed as"><select className="input" aria-label="Closed as" disabled={ro} value={draft.close_outcome} onChange={(e) => set('close_outcome', e.target.value)}>
          <option value="">Not closed</option>{Object.entries(CLOSE_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      </div>
      <Field label="Notes"><textarea className="input" aria-label="Notes" rows={3} maxLength={2000} readOnly={ro} value={draft.notes} onChange={(e) => set('notes', e.target.value)}/></Field>
      {canChange ? (<div className="row" style={{ gap: 8 }}>
        <Button variant="primary" icon="check" loading={saving} disabled={saving || !Object.keys(changes).length} onClick={() => onSave(changes)}>Save</Button>
        <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={draft.archived} onChange={(e) => set('archived', e.target.checked)}/>Archived</label>
        {Object.keys(changes).length ? <span className="muted small">Not saved yet.</span> : null}
      </div>) : null}
    </section>);
}

/** The round's discount-code results for its window after the gift. */
function CodeResults({ code, hasCode }) {
    let body;
    if (!hasCode && !code) body = 'No discount code yet. Make one in Shopify and type it in Details to count its orders.';
    else if (!code) body = 'Counting starts on the Gift sent date.';
    else if (!code.available) body = 'Code sales could not be read just now; try again later.';
    else body = `${fmtInt(code.orders)} order${code.orders === 1 ? '' : 's'} · ${moneyText({ [code.currency]: code.net_cents })}${code.window ? ` · ${fmtDay(code.window[0])} to ${fmtDay(code.window[1])}` : ' · kept from before the creator was forgotten'}`;
    return (<section aria-label="Code results"><h3 className="card-title">Code results</h3><p className="small" style={{ margin: 0 }}>{body}</p></section>);
}

/** Send a gift (owner, 21 Dec 2026; docs/plans/instagram-gift-orders.md): opens Gift orders with this round's form,
 * while INSTAGRAM_GIFT_ORDERS is on and the round is open. Test only: nothing goes to Amazon. */
function SendGift({ round }) {
    const { me } = useApp();
    const [, setSp] = useSearchParams();
    if ((me?.pagesOff ?? []).includes('instagramGifts') || !giftable(round)) return null;
    return <Button size="xs" icon="truck" onClick={() => setSp(giftParams(window.location.search, round.id))}>Send a gift</Button>;
}

/** "Plan a reshare": a post in the calendar (purpose Community), linked to the round; pressed twice, one post. */
function Reshare({ page, canChange, save, saving }) {
    const [, setSp] = useSearchParams();
    const r = page.collab;
    const [postId] = useState(() => globalThis.crypto.randomUUID());
    const [when, setWhen] = useState({ day: '', time: '10:00', format: r.posted_format || 'reel' });
    if (r.reshare_post_id) {
        return (<section aria-label="Reshare"><h3 className="card-title">Reshare</h3>
          <button type="button" className="link-btn" onClick={() => setSp(openPostParams(r.reshare_post_id))}>Open the reshare post in the calendar</button></section>);
    }
    if (!canChange) return null;
    const plan = () => save('reshare', { post_id: postId, publish_day: when.day, publish_time: when.time, format: when.format }, { ok: 'Reshare put in the calendar.', action: 'reshare' });
    return (<section aria-label="Reshare" className="col" style={{ gap: 6 }}>
      <h3 className="card-title">Plan a reshare</h3>
      <span className="muted small">Ask for their OK first (Rights asked, Rights given). The post goes in the calendar with its six steps.</span>
      <div className="row-wrap" style={{ gap: 8 }}>
        <Field label="Post date"><input className="input" type="date" aria-label="Reshare post date" value={when.day} onChange={(e) => setWhen({ ...when, day: e.target.value })}/></Field>
        <Field label="Time (store's own)"><input className="input" type="time" aria-label="Reshare time" value={when.time} onChange={(e) => setWhen({ ...when, time: e.target.value })}/></Field>
        <ListSelect label="Format" kind="format" lists={page.lists} value={when.format} onChange={(v) => setWhen({ ...when, format: v })}/>
      </div>
      <span><Button icon="calendar" loading={saving} disabled={saving || !when.day} onClick={plan}>Put in calendar</Button></span>
    </section>);
}

/** The address of the calendar with the reshare post open, keeping the brand chosen in the top bar. */
function openPostParams(postId) {
    const next = new URLSearchParams(window.location.search);
    next.delete('collab');
    next.set('tab', 'calendar');
    next.set('post', postId);
    return next;
}
