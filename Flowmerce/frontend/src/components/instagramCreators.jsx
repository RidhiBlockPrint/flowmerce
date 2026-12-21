'use client';
/*
 * Instagram > Creators (owner, 17 Dec 2026; docs/plans/instagram-creators.md): the research list of creators for
 * barter gifting, shared by both brands. Phase A: the team types the numbers it reads on the profile; Flowmerce works
 * out the score from the seven ratings and the team's weights, the engagement and view rates and the red flags, and
 * lets the decision follow the four gates. Nothing is read from Instagram and nothing is sent to a creator: the
 * message templates are filled in as plain text to copy.
 *
 *   CreatorsPage    50 a page, searched by handle (after typing stops), filtered by decision (one request).
 *   CreatorDrawer   opens over the page from ?creator=<id>: every field in one form and one Save, the gift rounds,
 *                   messages to copy, Do not work with, Forget (Full access, typing the handle) and the history.
 * With INSTAGRAM_NEW_LOOK on, the list's rows get the creator ring (warm once a gift was sent), a followers bar and the
 * engagement coloured against the owner's cut-offs (docs/plans/instagram-look.md, 2.5).
 * Saves fail loudly (toast naming the creator); a save from an older copy is refused and the panel reads again.
 * View-only people see everything and no buttons that change it (the server refuses them anyway).
 */
import { useEffect, useRef, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDateTime, fmtDay, fmtInt } from '../lib/format';
import { labelOf, newId, personName } from '../lib/instagram';
import {
    DECISION_LABEL, DECISION_TONE, GATE_STATE_LABEL, TEMPLATE_LABEL, allowedDecisions, changedOnly, creatorHistoryText, fillIn,
    rateText, scoreText, stageLabel,
} from '../lib/instagramCreators';
import { followersBar } from '../lib/instagramLook';
import { CreatorRing, EngagementRate, useNewLook } from './instagramLook';
import { IgError, useReloadAfterPost } from './instagramWork';
import { Dialog, Drawer, useToast } from './overlays';
import { BrandTag, Button, Card, Empty, ErrorState, Field, LoadingBlock, Pill } from './ui';

const PAGE = 50;
export const CREATOR_SQL = 'instagram_creator_work.sql';
const DECISIONS = ['', 'found', 'proceed', 'conditional', 'drop', 'do_not_work'];
const NUMBERS = [['followers', 'Followers'], ['median_likes', 'Median likes'], ['median_comments', 'Median comments'],
    ['median_reel_views', 'Median Reel views'], ['sponsored_share', 'Sponsored posts (%)'], ['audience_us_share', 'US audience (%)']];
const TEXTS = ['display_name', 'region', 'contact_email', 'notes', 'past_partners', 'decision_note', 'recheck_on', 'found_via', 'contact_channel', 'owner_id'];

export function CreatorsPage({ brand, open }) {
    const [typed, setTyped] = useState('');
    const [search, setSearch] = useState('');
    const [decision, setDecision] = useState('');
    const [archived, setArchived] = useState(false);
    const [page, setPage] = useState(0);
    const [adding, setAdding] = useState(false);
    const canChange = useChangeable('instagram');
    const look = useNewLook();
    // The list is read once typing stops, not on every key.
    useEffect(() => { const t = setTimeout(() => { setSearch(typed.trim()); setPage(0); }, 350); return () => clearTimeout(t); }, [typed]);
    const q = useApi(`/instagram/creator-work/creators${qs({ brand, q: search || undefined, decision: decision || undefined, archived: archived ? 1 : undefined, page: page || undefined })}`);
    useReloadAfterPost(q);
    if (q.error) return <IgError error={q.error} onRetry={q.reload} file={CREATOR_SQL}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    const Row = look ? LookCreatorRow : PlainCreatorRow;
    const last = Math.max(0, Math.ceil(d.total / PAGE) - 1);
    return (<Card title={archived ? 'Archived creators' : 'Creators'} sub={`${d.total} creator${d.total === 1 ? '' : 's'}`}
      actions={<>
        <input className="input sm" type="search" placeholder="Find a handle" aria-label="Find a handle" value={typed} onChange={(e) => setTyped(e.target.value)} style={{ width: 160 }}/>
        <select className="input sm" aria-label="Decision" value={decision} onChange={(e) => { setDecision(e.target.value); setPage(0); }}>
          {DECISIONS.map((k) => <option key={k} value={k}>{k === '' ? 'Any decision' : k === 'do_not_work' ? 'Do not work with' : DECISION_LABEL[k]}</option>)}
        </select>
        <span className="seg sm" role="group" aria-label="Which creators">
          <button type="button" aria-pressed={!archived} onClick={() => { setArchived(false); setPage(0); }}>Open</button>
          <button type="button" aria-pressed={archived} onClick={() => { setArchived(true); setPage(0); }}>Archived</button>
        </span>
        {canChange ? <Button variant="primary" icon="plus" onClick={() => setAdding(true)}>Add creator</Button> : null}
      </>}
      foot={last ? (<div className="row" style={{ gap: 8 }}>
        <Button size="sm" variant="ghost" icon="chevronLeft" disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</Button>
        <span>Page {page + 1} of {last + 1}</span>
        <Button size="sm" variant="ghost" icon="chevronRight" disabled={page >= last} onClick={() => setPage(page + 1)}>Older</Button>
      </div>) : null}>
      {d.creators.length ? (<div className="table-wrap"><table className="t compact">
        <thead><tr><th>Creator</th><th>For</th><th>Decision</th><th className="num">Score</th><th className="num">Followers</th><th className="num">Engagement</th><th>Warnings</th><th>Owner</th></tr></thead>
        <tbody>{d.creators.map((c) => <Row key={c.id} c={c} people={d.people} open={open}/>)}</tbody>
      </table></div>)
        : <Empty icon="users" title={search || decision ? 'No creator matches' : 'No creators yet'}>{search || decision ? 'Try another handle or decision.' : 'Add the first one with Add creator.'}</Empty>}
      {adding ? <AddCreatorDialog brand={brand} lists={d.lists} onClose={() => setAdding(false)} onSaved={(c) => { setAdding(false); q.reload(); open('creator', c.id); }}/> : null}
    </Card>);
}

function PlainCreatorRow({ c, people, open }) {
    return (<tr>
      <td><button type="button" className="link-btn" onClick={() => open('creator', c.id)}>@{c.handle}</button>{c.display_name ? <span className="muted small"> {c.display_name}</span> : null}</td>
      <ForCell c={c}/><DecisionCell c={c}/>
      <td className="num">{c.score ?? '—'}</td>
      <td className="num">{fmtInt(c.followers)}</td>
      <td className="num">{rateText(c.engagement)}</td>
      <WarningsCell c={c}/><OwnerCell c={c} people={people}/>
    </tr>);
}

/** The new look (INSTAGRAM_NEW_LOOK; docs/plans/instagram-look.md, 2.5): the creator ring, followers with a short bar,
 * engagement coloured against the owner's cut-offs (D6), and one quiet "Not read yet" where no numbers were typed. */
function LookCreatorRow({ c, people, open }) {
    const notRead = <span className="muted small">Not read yet</span>;
    return (<tr>
      <td><span className="ig-creator-cell"><CreatorRing creator={c} gifted={c.gifted_rounds}/>
        <span className="ig-creator-name"><button type="button" className="link-btn" onClick={() => open('creator', c.id)}>@{c.handle}</button>
          {c.display_name ? <span className="muted small">{c.display_name}</span> : null}</span></span></td>
      <ForCell c={c}/><DecisionCell c={c}/>
      <td className="num">{c.score ?? '—'}</td>
      {c.followers === null || c.followers === undefined ? <td colSpan={2} className="num">{notRead}</td> : (<>
        <td className="num"><span className="ig-followers">{fmtInt(c.followers)}
          <i className="ig-bar" style={{ '--ig-bar': followersBar(c.followers) }} aria-hidden="true"/></span></td>
        <td className="num"><EngagementRate rate={c.engagement} empty={notRead}/></td>
      </>)}
      <WarningsCell c={c}/><OwnerCell c={c} people={people}/>
    </tr>);
}

const ForCell = ({ c }) => <td>{c.brands === 'both' ? <Pill>Both</Pill> : <BrandTag id={c.brands}/>}</td>;
const DecisionCell = ({ c }) => (<td>{c.do_not_work ? <Pill tone="crit">Do not work with</Pill>
  : <Pill tone={DECISION_TONE[c.decision]}>{DECISION_LABEL[c.decision]}</Pill>}</td>);
const WarningsCell = ({ c }) => (<td>{c.warnings.length
  ? <Pill tone="warn" title={c.warnings.map((w) => w.text).join(' ')}>{c.warnings.length}</Pill> : <span className="muted">None</span>}</td>);
const OwnerCell = ({ c, people }) => <td className="small">{c.owner_id ? personName(people, c.owner_id) : '—'}</td>;

/** Add a creator: the handle and who they are for are enough; the rest is filled in on their panel. */
function AddCreatorDialog({ brand, lists, onSaved, onClose }) {
    const toast = useToast();
    const [id] = useState(newId);
    const [draft, setDraft] = useState({ handle: '', brands: brand && brand !== 'all' ? brand : 'both', display_name: '', found_via: '' });
    const [saving, setSaving] = useState(false);
    const set = (k, v) => setDraft((x) => ({ ...x, [k]: v }));
    const save = async () => {
        setSaving(true);
        try { const d = await api.post('/instagram/creator-work/creators', { ...draft, id }); toast.ok(`@${d.creator.handle} added.`); onSaved(d.creator); }
        catch (e) { toast.error(new Error(`${draft.handle || 'Creator'}: ${e.message}`)); setSaving(false); }
    };
    return (<Dialog title="Add creator" onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={saving} disabled={saving || !draft.handle.trim()} onClick={save}>Add</Button></>}>
      <div className="col" style={{ gap: 10 }}>
        <Field label="Instagram handle" hint="As on the profile, with or without @."><input className="input" aria-label="Instagram handle" maxLength={31} value={draft.handle} onChange={(e) => set('handle', e.target.value)} data-autofocus/></Field>
        <Field label="Name (optional)"><input className="input" aria-label="Name (optional)" maxLength={60} value={draft.display_name} onChange={(e) => set('display_name', e.target.value)}/></Field>
        <ForSelect value={draft.brands} onChange={(v) => set('brands', v)}/>
        <ListSelect label="Found via" kind="found_via" lists={lists} value={draft.found_via} onChange={(v) => set('found_via', v)}/>
      </div>
    </Dialog>);
}

/** The creator over the page, from the address's ?creator=. */
export function CreatorDrawer({ creatorId, onClose, onChanged, openCollab }) {
    const q = useApi(`/instagram/creator-work/creators/${encodeURIComponent(creatorId)}`, { remember: false });
    const c = q.data?.creator;
    return (<Drawer title={c ? `@${c.handle}` : 'Creator'} onClose={onClose}>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={8}/>
        : <CreatorBody page={q.data} onSaved={(d) => { q.setData(d); onChanged?.(); }} onReload={q.reload} onGone={() => { onChanged?.(); onClose(); }} openCollab={openCollab}/>}
    </Drawer>);
}

/** One save of a record: sends the version read, shows the server's answer, reads again on a refusal. */
export function useRecordSave(record, who, path, onSaved, onReload) {
    const toast = useToast();
    const [saving, setSaving] = useState('');
    // `action` is a POST to <path>/<action> (a round's reshare); without one the change is a PATCH of the record.
    const save = async (what, body, { ok, action } = {}) => {
        setSaving(what);
        const sent = { ...body, version: record.version };
        try { onSaved(await (action ? api.post(`${path}/${action}`, sent) : api.patch(path, sent))); toast.ok(ok); return true; }
        catch (e) { toast.error(new Error(`${who}: ${e.message}`)); if (e.status === 409) onReload(); return false; }
        finally { setSaving(''); }
    };
    return { save, saving };
}

function CreatorBody({ page, onSaved, onReload, onGone, openCollab }) {
    const c = page.creator;
    const canChange = useChangeable('instagram');
    const { save, saving } = useRecordSave(c, `@${c.handle}`, `/instagram/creator-work/creators/${c.id}`, onSaved, onReload);
    return (<div className="col" style={{ gap: 16, padding: '16px 18px 24px' }}>
      <div className="row-wrap" style={{ gap: 8 }}>
        {c.brands === 'both' ? <Pill>Both brands</Pill> : <BrandTag id={c.brands}/>}
        {c.do_not_work ? <Pill tone="crit">Do not work with</Pill> : <Pill tone={DECISION_TONE[c.decision]}>{DECISION_LABEL[c.decision]}</Pill>}
        <Pill tone="info">Score {scoreText(c.score)}</Pill>
        <span className="small">Engagement {rateText(c.engagement)} · Reel views {rateText(c.views)}</span>
        {c.archived ? <Pill tone="warn">Archived</Pill> : null}
      </div>
      {c.do_not_work ? <p className="small" style={{ margin: 0 }}><b>Do not work with:</b> {c.do_not_work_reason}</p> : null}
      {c.warnings.length ? (<ul className="col small" style={{ margin: 0, paddingLeft: 18, gap: 2 }}>
        {c.warnings.map((w) => <li key={w.key}><Pill tone="warn">Red flag</Pill> {w.text}</li>)}</ul>) : null}
      {c.do_not_work ? null : <CreatorForm key={c.version} page={page} canChange={canChange} saving={saving === 'form'} onSave={(body) => save('form', body, { ok: `@${c.handle} saved.` })}/>}
      <Rounds page={page} canChange={canChange && !c.do_not_work} openCollab={openCollab} onStarted={onReload}/>
      {c.do_not_work ? null : <Messages templates={page.templates} keys={['first_message', 'follow_up']} values={{ name: c.display_name, handle: c.handle, brand: c.brands }}/>}
      {canChange ? <Danger creator={c} save={save} saving={saving} onGone={onGone}/> : null}
      <ItemHistory lines={page.history}/>
    </div>);
}

function formOf(c) {
    const out = Object.fromEntries(TEXTS.map((k) => [k, c[k] ?? '']));
    for (const [k] of NUMBERS) out[k] = c[k] === null || c[k] === undefined ? '' : String(c[k]);
    return { ...out, brands: c.brands, niche_tags: c.niche_tags ?? [], follows_us: !!c.follows_us, is_customer: !!c.is_customer,
        gates: c.gates ?? {}, ratings: c.ratings ?? {}, red_flag_ticks: c.red_flag_ticks ?? [], decision: c.decision, archived: !!c.archived };
}

/** Every field in one form and one Save: who they are, the numbers read on the profile, the four gates, the seven
 * ratings, the ticked red flags and the decision (which follows the gates). */
function CreatorForm({ page, canChange, saving, onSave }) {
    const c = page.creator;
    const before = formOf(c);
    const [draft, setDraft] = useState(before);
    const set = (k, v) => setDraft((x) => ({ ...x, [k]: v }));
    const changes = changedOnly(before, draft);
    const gateKeys = page.gates.map((g) => g.key);
    const allowed = allowedDecisions(draft.gates, gateKeys);
    const ro = !canChange;
    const toggle = (k, key) => set(k, draft[k].includes(key) ? draft[k].filter((x) => x !== key) : [...draft[k], key]);
    return (<section aria-label="Creator details" className="col" style={{ gap: 12 }}>
      <div className="row-wrap" style={{ gap: 8 }}>
        <Field label="Name"><input className="input" aria-label="Name" maxLength={60} readOnly={ro} value={draft.display_name} onChange={(e) => set('display_name', e.target.value)}/></Field>
        <Field label="Region (optional)"><input className="input" aria-label="Region (optional)" maxLength={60} readOnly={ro} value={draft.region} onChange={(e) => set('region', e.target.value)}/></Field>
        <ForSelect value={draft.brands} disabled={ro} onChange={(v) => set('brands', v)}/>
      </div>
      <Field label="Niches"><div className="row-wrap" style={{ gap: 6 }}>{page.lists.niche.map((n) => (<label key={n.key} className="row small" style={{ gap: 4 }}>
        <input type="checkbox" disabled={ro} checked={draft.niche_tags.includes(n.key)} onChange={() => toggle('niche_tags', n.key)}/>{n.label}</label>))}</div></Field>
      <div className="row-wrap" style={{ gap: 8 }}>
        <ListSelect label="Found via" kind="found_via" lists={page.lists} value={draft.found_via} disabled={ro} onChange={(v) => set('found_via', v)}/>
        <ListSelect label="Contact by" kind="channel" lists={page.lists} value={draft.contact_channel} disabled={ro} onChange={(v) => set('contact_channel', v)}/>
        <Field label="Public contact email"><input className="input" type="email" aria-label="Public contact email" maxLength={200} readOnly={ro} value={draft.contact_email} onChange={(e) => set('contact_email', e.target.value)}/></Field>
        <Field label="Owner"><select className="input" aria-label="Owner" disabled={ro} value={draft.owner_id} onChange={(e) => set('owner_id', e.target.value)}>
          <option value="">Nobody yet</option>{page.people.filter((p) => p.active || p.id === draft.owner_id).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
      </div>
      <div className="row-wrap" style={{ gap: 16 }}>
        <label className="row small" style={{ gap: 6 }}><input type="checkbox" disabled={ro} checked={draft.follows_us} onChange={(e) => set('follows_us', e.target.checked)}/>Follows us</label>
        <label className="row small" style={{ gap: 6 }}><input type="checkbox" disabled={ro} checked={draft.is_customer} onChange={(e) => set('is_customer', e.target.checked)}/>Already a customer</label>
      </div>
      <h3 className="card-title">Numbers read on the profile</h3>
      <div className="row-wrap" style={{ gap: 8 }}>{NUMBERS.map(([k, label]) => (<Field key={k} label={label}>
        <input className="input" inputMode="numeric" aria-label={label} style={{ width: 130 }} readOnly={ro} value={draft[k]} onChange={(e) => set(k, e.target.value)}/></Field>))}</div>
      <span className="muted small">{c.numbers_read_at ? `Read on ${fmtDay(c.numbers_read_at)}. Typing any number dates them today.` : 'Not read yet.'}</span>
      <h3 className="card-title">Gates</h3>
      <div className="row-wrap" style={{ gap: 8 }}>{page.gates.map((g) => (<Field key={g.key} label={g.label}>
        <select className="input" aria-label={g.label} disabled={ro} value={draft.gates[g.key] ?? 'unknown'} onChange={(e) => set('gates', { ...draft.gates, [g.key]: e.target.value })}>
          {Object.entries(GATE_STATE_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>))}</div>
      <h3 className="card-title">Ratings, 0 to 5</h3>
      <div className="row-wrap" style={{ gap: 8 }}>{page.criteria.map((k) => (<Field key={k.key} label={`${k.label} (${page.weights[k.key]})`}>
        <select className="input" aria-label={k.label} disabled={ro} value={draft.ratings[k.key] ?? ''} onChange={(e) => set('ratings', { ...draft.ratings, [k.key]: e.target.value === '' ? '' : Number(e.target.value) })}>
          <option value="">Not rated</option>{[0, 1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}</select></Field>))}</div>
      <Field label="Red flags seen"><div className="row-wrap" style={{ gap: 12 }}>{page.flags.map((f) => (<label key={f.key} className="row small" style={{ gap: 4 }}>
        <input type="checkbox" disabled={ro} checked={draft.red_flag_ticks.includes(f.key)} onChange={() => toggle('red_flag_ticks', f.key)}/>{f.label}</label>))}</div></Field>
      <div className="row-wrap" style={{ gap: 8 }}>
        <Field label="Decision" hint={allowed.includes('proceed') ? null : 'Proceed needs all four gates passed.'}>
          <select className="input" aria-label="Decision" disabled={ro} value={draft.decision} onChange={(e) => set('decision', e.target.value)}>
            {Object.entries(DECISION_LABEL).map(([k, l]) => <option key={k} value={k} disabled={!allowed.includes(k)}>{l}</option>)}</select></Field>
        <Field label="Re-check on"><input className="input" type="date" aria-label="Re-check on" readOnly={ro} value={draft.recheck_on} onChange={(e) => set('recheck_on', e.target.value)}/></Field>
        <Field label="Why"><input className="input" aria-label="Why" maxLength={500} readOnly={ro} value={draft.decision_note} onChange={(e) => set('decision_note', e.target.value)}/></Field>
      </div>
      <Field label="Past brand partners"><input className="input" aria-label="Past brand partners" maxLength={300} readOnly={ro} value={draft.past_partners} onChange={(e) => set('past_partners', e.target.value)}/></Field>
      <Field label="Notes"><textarea className="input" aria-label="Notes" rows={3} maxLength={2000} readOnly={ro} value={draft.notes} onChange={(e) => set('notes', e.target.value)}/></Field>
      {canChange ? (<div className="row" style={{ gap: 8 }}>
        <Button variant="primary" icon="check" loading={saving} disabled={saving || !Object.keys(changes).length} onClick={() => onSave(changes)}>Save</Button>
        <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={draft.archived} onChange={(e) => set('archived', e.target.checked)}/>Archived</label>
        {Object.keys(changes).length ? <span className="muted small">Not saved yet.</span> : null}
      </div>) : null}
    </section>);
}

/** Their gift rounds, newest last, and a button to start one for each brand they are for. */
function Rounds({ page, canChange, openCollab, onStarted }) {
    const toast = useToast();
    const c = page.creator;
    const [starting, setStarting] = useState('');
    // One id per brand until the round is made: a retry after a lost answer starts the same round, not a second.
    const ids = useRef({});
    const brands = c.brands === 'both' ? ['ridhi', 'cpc'] : [c.brands];
    const start = async (brand) => {
        setStarting(brand);
        ids.current[brand] ??= newId();
        try {
            const d = await api.post('/instagram/creator-work/collabs', { id: ids.current[brand], creator_id: c.id, brand });
            delete ids.current[brand];
            onStarted(); openCollab(d.collab.id);
        }
        catch (e) { toast.error(new Error(`@${c.handle}: ${e.message}`)); }
        finally { setStarting(''); }
    };
    return (<section aria-label="Gift rounds" className="col" style={{ gap: 6 }}>
      <h3 className="card-title">Gift rounds</h3>
      {page.rounds.length ? page.rounds.map((r) => (<button key={r.id} type="button" className="link-btn row-wrap" style={{ gap: 6, textAlign: 'left' }} onClick={() => openCollab(r.id)}>
        <BrandTag id={r.brand}/><span>Round {r.round}</span><Pill>{stageLabel(r.stage, page.stages)}</Pill>
        {r.next.length ? <span className="muted small">{r.next[0].label} @{c.handle} · {fmtDay(r.next[0].due_on)}</span> : null}
      </button>)) : <span className="muted small">No gift round yet.</span>}
      {canChange ? <div className="row" style={{ gap: 6 }}>{brands.map((b) => (<Button key={b} size="sm" icon="send" loading={starting === b} disabled={!!starting} onClick={() => start(b)}>
        Start a {b === 'cpc' ? 'CPC' : 'Ridhi'} gift round</Button>))}</div> : null}
    </section>);
}

/** Message templates filled in as plain text, to copy into Instagram or email. Flowmerce sends nothing itself. */
export function Messages({ templates, keys, values }) {
    const toast = useToast();
    const copy = async (text) => {
        try { await navigator.clipboard.writeText(text); toast.ok('Copied.'); }
        catch { toast.error(new Error('This browser did not allow copying: select the text and copy it.')); }
    };
    return (<section aria-label="Messages" className="col" style={{ gap: 8 }}>
      <h3 className="card-title">Messages to copy</h3>
      {keys.map((k) => { const text = fillIn(templates[k], values); return (<details key={k}>
        <summary>{TEMPLATE_LABEL[k]}</summary>
        <pre className="small" style={{ whiteSpace: 'pre-wrap', margin: '6px 0' }}>{text}</pre>
        <Button size="sm" variant="ghost" icon="copy" onClick={() => copy(text)}>Copy</Button>
      </details>); })}
      <span className="muted small">Words in {'{braces}'} are for you to write. The templates are changed in Lists.</span>
    </section>);
}

/** Do not work with (keeps only the handle, the flag and the reason) and Forget (deletes for good). */
function Danger({ creator: c, save, saving, onGone }) {
    const toast = useToast();
    const [asking, setAsking] = useState('');
    const [reason, setReason] = useState('');
    const [typed, setTyped] = useState('');
    const [forgetting, setForgetting] = useState(false);
    const forget = async () => {
        setForgetting(true);
        try { await api.post(`/instagram/creator-work/creators/${c.id}/forget`, { handle: typed }); toast.ok('Creator forgotten.'); onGone(); }
        catch (e) { toast.error(new Error(`@${c.handle}: ${e.message}`)); setForgetting(false); }
    };
    return (<section aria-label="Stop or forget" className="row-wrap" style={{ gap: 8 }}>
      {c.do_not_work ? <Button size="sm" variant="ghost" icon="undo" loading={saving === 'dnw'} onClick={() => save('dnw', { do_not_work: false }, { ok: `@${c.handle} can be worked with again.` })}>Work with again</Button>
        : <Button size="sm" variant="ghost" icon="flag" onClick={() => setAsking('dnw')}>Do not work with…</Button>}
      <Button size="sm" variant="ghost" icon="xCircle" onClick={() => setAsking('forget')}>Forget…</Button>
      {asking === 'dnw' ? (<Dialog title={`Do not work with @${c.handle}`} onClose={() => setAsking('')}
        footer={<><Button variant="ghost" onClick={() => setAsking('')}>Cancel</Button>
          <Button variant="primary" icon="flag" loading={saving === 'dnw'} disabled={!reason.trim()} onClick={async () => { if (await save('dnw', { do_not_work: true, do_not_work_reason: reason }, { ok: `@${c.handle} marked Do not work with.` })) setAsking(''); }}>Mark</Button></>}>
        <p className="small">Only the handle, this mark and the reason are kept; everything else about them is cleared. They cannot be added again by mistake.</p>
        <Field label="Why"><input className="input" aria-label="Why" maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} data-autofocus/></Field>
      </Dialog>) : null}
      {asking === 'forget' ? (<Dialog title={`Forget @${c.handle}`} onClose={() => setAsking('')}
        footer={<><Button variant="ghost" onClick={() => setAsking('')}>Cancel</Button>
          <Button variant="danger" icon="xCircle" loading={forgetting} disabled={typed.replace(/^@/, '').toLowerCase() !== c.handle} onClick={forget}>Forget for good</Button></>}>
        <p className="small">For a creator who asked to be forgotten. Their record and history are deleted and cannot be brought back. Their gift rounds stay for the results as &ldquo;Removed creator&rdquo;, without contact details, notes, post link or code.</p>
        <Field label={`Type @${c.handle} to confirm`}><input className="input" aria-label="Type the handle to confirm" value={typed} onChange={(e) => setTyped(e.target.value)} data-autofocus/></Field>
      </Dialog>) : null}
    </section>);
}

/** The record's history, newest first. */
export function ItemHistory({ lines }) {
    if (!lines?.length) return null;
    return (<section aria-label="History"><h3 className="card-title">History</h3>
      <ul className="col small" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 2 }}>
        {lines.map((h, i) => <li key={i}><span className="muted">{fmtDateTime(h.at)}</span> {creatorHistoryText(h)} <span className="muted">· {h.by_user}</span></li>)}
      </ul></section>);
}

function ForSelect({ value, disabled, onChange }) {
    return (<Field label="For"><select className="input" aria-label="For" disabled={disabled} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="both">Both brands</option><option value="ridhi">Ridhi Block Print</option><option value="cpc">Cotton Print Club</option></select></Field>);
}

export function ListSelect({ label, kind, lists, value, disabled, onChange }) {
    const items = lists?.[kind] ?? [];
    return (<Field label={label}><select className="input" aria-label={label} disabled={disabled} value={value ?? ''} onChange={(e) => onChange(e.target.value)}>
      <option value="">None</option>{items.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
      {value && !items.some((x) => x.key === value) ? <option value={value}>{labelOf(lists, kind, value)}</option> : null}
    </select></Field>);
}
