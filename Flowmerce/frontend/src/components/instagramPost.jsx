'use client';
/*
 * Instagram: one post (owner, 17 Dec 2026; docs/plans/instagram-calendar.md).
 *
 *   PostDrawer     opens over any Instagram page while the address has ?post=<id>: the post's words, products,
 *                  footage and edit links, AI flags and Instagram link, its six steps (owner, date, To do / Done /
 *                  Skipped), Send back on Verification, the brand-rule warnings with their "Read" tick, "Move to"
 *                  while the post is at risk (the server's first date that gives every open step its lead time),
 *                  and the history. One request when it
 *                  opens (GET /api/instagram/posts/<id>); each save answers with the fresh post, so nothing is read twice.
 *                  The products list loads only when "Add product" is pressed; "Best-sellers" (instagramBestSellers.jsx;
 *                  owner, 18 Dec 2026) lists the brand's products by units sold, also only when pressed.
 *                  While INSTAGRAM_DAY_PLAN is on (owner, 29 Dec 2026): "Suggest a time" under the date, and on a
 *                  carousel the folded picture prompts (instagramDayPlan.jsx); each asks only when pressed.
 *   NewPostDialog  "Put in calendar": brand, title, format, purpose, pillar, date and time (in the store's own zone);
 *                  the server counts the six steps' dates back from it.
 * Every save carries the version it was read at, so a change someone else made first is never overwritten: the
 * server refuses it and the toast says who changed it. Saves fail loudly (toast); nothing is retried on its own.
 * View-only people see everything and no buttons that change it (the server refuses them anyway).
 */
import { useState } from 'react';
import { api, useApi } from '../lib/api';
import { useApp, useChangeable } from '../lib/app';
import { fmtDateTime, fmtDay } from '../lib/format';
import { STATE_LABEL, STEP_LABEL, FLAG_LABEL, FLAG_TONE, IG_ROWS, changedFields, footageLinks, historyText, labelOf, newId, personName, postTimes, stepHref, storeDateTime, storyFramesToSend } from '../lib/instagram';
import { canSuggestTime, hasPicturePrompts } from '../lib/instagramDayPlan';
import { BestSellers } from './instagramBestSellers';
import { PicturePrompts, SuggestTime } from './instagramDayPlan';
import { PostLinkButton } from './instagramSales';
import { Dialog, Drawer, useToast } from './overlays';
import { BrandTag, Button, ErrorState, Field, LoadingBlock, Paged, Pill } from './ui';
import { withBase } from '../lib/base';

export const WORDS = [
    ['hook', 'Hook (first 3 seconds)', 1000, 2],
    ['script', 'Script', 5000, 6],
    ['shot_list', 'Shot list', 5000, 4],
    ['props', 'Props for the shoot', 1000, 2],
    ['voiceover', 'Voiceover', 5000, 4],
    ['on_screen_text', 'On-screen text', 2000, 3],
    ['caption', 'Caption', 5000, 5],
    ['cta', 'Call to action', 300, 1],
    ['hashtags', 'Hashtags (at most 5)', 500, 1],
    ['pinned_comment', 'Pinned comment', 1000, 2],
    ['edit_prompts', 'Editing prompts (one for each shot or slide)', 10000, 6],
    ['audio', 'Audio', 300, 1],
    ['alt_text', 'Alt text', 1000, 2],
    ['notes', 'Notes for the team', 5000, 3],
];

/** The post over the page, from the address's ?post=. `onChanged` lets the page under it refresh its list. */
export function PostDrawer({ postId, onClose, onChanged }) {
    const q = useApi(`/instagram/posts/${encodeURIComponent(postId)}`, { remember: false });
    const title = q.data?.post?.title ?? 'Post';
    return (<Drawer title={title} onClose={onClose}>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={8}/>
        : <PostBody page={q.data} onSaved={(d) => { q.setData(d); onChanged?.(); }} onReload={q.reload}/>}
    </Drawer>);
}

function PostBody({ page, onSaved, onReload }) {
    const p = page.post;
    const canChange = useChangeable('instagram');
    const { me } = useApp();
    const salesOn = !(me?.pagesOff ?? []).includes('instagramSales');
    const save = useSave(p, onSaved, onReload);
    const zone = page.brands?.[p.brand]?.timezone ?? 'America/New_York';
    return (<div className="col" style={{ gap: 16, padding: '16px 18px 24px' }}>
      <div className="row-wrap" style={{ gap: 8 }}>
        <BrandTag id={p.brand}/>
        <Pill>{labelOf(page.lists, 'format', p.format)}</Pill>
        <Pill tone="info">{labelOf(page.lists, 'purpose', p.purpose)}</Pill>
        {p.pillar ? <Pill>{labelOf(page.lists, 'pillar', p.pillar)}</Pill> : null}
        {p.archived ? <Pill tone="warn">Archived</Pill> : null}
        {p.at_risk ? <Pill tone="crit">At risk</Pill> : null}
        <span className="muted small">{fmtDay(p.publish_day)} · {postTimes(p.publish_at, zone, page.team_timezone)}</span>
      </div>
      {canChange && p.move_to ? <MoveOffer post={p} zone={zone} save={save}/> : null}
      <Warnings page={page} canChange={canChange} save={save}/>
      <Steps page={page} canChange={canChange} save={save}/>
      {/* Kept by post and date, not version: a step saved meanwhile raises the version and must not wipe unsaved
          typing; a post moved (here or with "Move to") shows its new date. */}
      <PostFields key={`${p.id}:${p.publish_at}`} page={page} zone={zone} canChange={canChange} save={save}/>
      {salesOn ? <PostLinkButton post={p} brands={page.brands}/> : null}
      <History lines={page.history} people={page.people}/>
    </div>);
}

/** One save of the post or a step: sends the version read, shows the server's answer, refreshes on a refusal. `run`
 * answers whether it saved, so a form clears only after a save that worked. */
export function useSave(post, onSaved, onReload) {
    const toast = useToast();
    const [busy, setBusy] = useState('');
    const run = async (what, call, okText) => {
        setBusy(what);
        try {
            const d = await call(post.version);
            onSaved(d);
            if (okText) toast.ok(okText);
            return true;
        } catch (e) {
            toast.error(new Error(`${post.title.slice(0, 60)}: ${e.message}`));
            if (e.status === 409) onReload();
            return false;
        } finally { setBusy(''); }
    };
    return { busy, run };
}

/** At risk (plan 2.1): a late step leaves too little time before the post. The server offers the first date that
 * gives every open step its lead time again; the post keeps its time of day. */
export function MoveOffer({ post, zone, save }) {
    const move = () => save.run('move', (version) => api.patch(`/instagram/posts/${post.id}`,
        { publish_day: post.move_to, publish_time: storeDateTime(post.publish_at, zone).time, version }), `Moved to ${fmtDay(post.move_to)}. Open steps are dated again.`);
    return (<div className="callout crit" role="status">
      <div className="row-wrap" style={{ gap: 8, flex: 1 }}>
        <span style={{ flex: '1 1 220px' }}>A step is late, so this post may not be ready on {fmtDay(post.publish_day)}. On {fmtDay(post.move_to)} every open step gets its time again.</span>
        <Button size="sm" icon="calendar" loading={save.busy === 'move'} disabled={!!save.busy} onClick={move}>Move to {fmtDay(post.move_to)}</Button>
      </div>
    </div>);
}

function Warnings({ page, canChange, save }) {
    if (!page.warnings?.length) return null;
    return (<div className="callout warn" role="status">
      <div className="col" style={{ gap: 6, flex: 1 }}>
        <b>Check before posting</b>
        <WarningItems page={page} canChange={canChange} save={save}/>
      </div>
    </div>);
}

/** The brand-rule warnings still unread, each with its "Read" tick. */
export function WarningItems({ page, canChange, save }) {
    const p = page.post;
    const markRead = (key) => save.run(`read:${key}`, (version) => api.patch(`/instagram/posts/${p.id}`, { read_warnings: [...(p.read_warnings ?? []), key], version }));
    return (<>
      {page.warnings.map((w) => (<label key={w.key} className="row" style={{ gap: 8, alignItems: 'flex-start' }}>
        {canChange ? <input type="checkbox" checked={false} disabled={!!save.busy} onChange={() => markRead(w.key)} aria-label={`Read: ${w.text}`}/> : null}
        <span>{w.text}</span>
      </label>))}
      <span className="muted small">Warnings never block a post. Fix the words, or tick one once it has been checked.</span>
    </>);
}

/** One step's change (state, person, date or "Auto"), saved at once. */
export function stepSaver(post, save) {
    return (step, body, okText) => save.run(`step:${step}`, (version) => api.patch(`/instagram/posts/${post.id}/steps/${step}`, { ...body, version }), okText);
}

/** `noteNeeded`: Send back asks for its note (the calmer panel's rule, which the server also keeps). */
export function Steps({ page, canChange, save, noteNeeded = false }) {
    const p = page.post;
    const setStep = stepSaver(p, save);
    return (<section aria-label="Work steps">
      <h3 className="card-title">Steps</h3>
      {/* One block per step, not a table: the panel is narrow (460 px) and the team also uses it on a phone. */}
      <ul className="col" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 0 }}>{p.steps.map((s) => (
        <li key={s.step} className="col" style={{ gap: 6, padding: '8px 0', borderTop: '1px solid var(--line-2)' }}>
          <div className="row-wrap" style={{ gap: 8 }}>
            <a href={withBase(stepHref(p.id, s.step))} style={{ fontWeight: 600 }}>{STEP_LABEL[s.step]}</a>
            {s.flag ? <Pill tone={FLAG_TONE[s.flag]}>{FLAG_LABEL[s.flag]}</Pill> : null}
            <span className="seg sm" role="group" aria-label={`State of ${STEP_LABEL[s.step]}`} style={{ marginLeft: 'auto' }}>
              {Object.entries(STATE_LABEL).map(([key, label]) => (<button key={key} type="button" aria-pressed={s.state === key}
                disabled={!canChange || !!save.busy} onClick={() => s.state !== key && setStep(s.step, { state: key })}>{label}</button>))}
            </span>
          </div>
          {canChange ? <StepWhoWhen step={s} people={page.people} setStep={setStep} busy={!!save.busy}/> : <span className="muted small">{personName(page.people, s.owner_id)} · due {fmtDay(s.due_on)}</span>}
        </li>))}</ul>
      {canChange ? <SendBack post={p} save={save} noteNeeded={noteNeeded}/> : null}
    </section>);
}

/** A step's person and due date (with "Auto" once dated by hand), each saved at once through `setStep`. */
export function StepWhoWhen({ step: s, people, setStep, busy, okText, children }) {
    return (<div className="row-wrap" style={{ gap: 6 }}>
      <select className="input sm" style={{ flex: '1 1 140px', width: 'auto' }} aria-label={`Who does ${STEP_LABEL[s.step]}`} value={s.owner_id ?? ''} disabled={busy}
        onChange={(e) => setStep(s.step, { owner_id: e.target.value || null }, okText)}>
        <option value="">Nobody yet</option>
        {people.filter((x) => x.active || x.id === s.owner_id).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
      </select>
      <input className="input sm" style={{ width: 'auto' }} type="date" aria-label={`${STEP_LABEL[s.step]} due`} value={s.due_on} disabled={busy}
        onChange={(e) => e.target.value && setStep(s.step, { due_on: e.target.value }, okText)}/>
      {s.due_by_hand ? <Button size="sm" variant="ghost" title="Back to the date counted from the post date" disabled={busy} onClick={() => setStep(s.step, { due_auto: true }, okText)}>Auto</Button> : null}
      {children}
    </div>);
}

/** Archive a post (kept, out of the calendar) or bring it back. */
export function archiveSaver(post, save) {
    return () => save.run('archive', (version) => api.patch(`/instagram/posts/${post.id}`, { archived: !post.archived, version }),
        post.archived ? 'Back in the calendar.' : 'Archived: kept, out of the calendar.');
}

/** Verification sends the post back to Script or Editing, with what to change; with `noteNeeded` (the calmer panel,
 * owner 18 Dec 2026) the button waits for the note, as the server does. */
export function SendBack({ post, save, noteNeeded = false }) {
    const [backTo, setBackTo] = useState('');
    const [note, setNote] = useState('');
    const missingNote = noteNeeded && !note.trim();
    const what = noteNeeded ? 'What to change (needed)' : 'What to change';
    const sendBack = () => save.run('back', (version) => api.post(`/instagram/posts/${post.id}/send-back`, { to: backTo, note, version }),
        `Sent back to ${STEP_LABEL[backTo]}.`).then((saved) => { if (saved) { setBackTo(''); setNote(''); } });
    return (<div className="row-wrap" style={{ gap: 8, marginTop: 8 }}>
      <select className="input sm" aria-label="Send back to" value={backTo} onChange={(e) => setBackTo(e.target.value)}>
        <option value="">Send back to…</option><option value="script">Script</option><option value="editing">Editing</option>
      </select>
      {backTo ? <><input className="input sm" style={{ flex: 1, minWidth: 180 }} maxLength={2000} placeholder={what} aria-label={what} required={noteNeeded} value={note} onChange={(e) => setNote(e.target.value)}/>
        <Button size="sm" icon="undo" loading={save.busy === 'back'} disabled={!!save.busy || missingNote} title={missingNote ? 'Write what to change first' : undefined} onClick={sendBack}>Send back</Button></> : null}
    </div>);
}

function PostFields({ page, zone, canChange, save }) {
    const p = page.post;
    const start = () => postDraft(p, zone);
    const [draft, setDraft] = useState(start);
    const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }));
    const changed = changedFields(start(), draft);
    const saveAll = () => save.run('fields', (version) => api.patch(`/instagram/posts/${p.id}`, { ...wordsToSend(changed), version }), 'Saved.');
    const archive = archiveSaver(p, save);
    const ro = !canChange;
    return (<section aria-label="The post" className="col" style={{ gap: 10 }}>
      <h3 className="card-title">The post</h3>
      <Field label="Title"><input className="input" aria-label="Title" maxLength={300} value={draft.title} readOnly={ro} onChange={(e) => set('title', e.target.value)}/></Field>
      <div className="row-wrap" style={{ gap: 8 }}>
        <Field label="Post date (store's day)"><input className="input" aria-label="Post date (store's day)" type="date" value={draft.publish_day} readOnly={ro} onChange={(e) => set('publish_day', e.target.value)}/></Field>
        <Field label="Time (store's time)"><input className="input" aria-label="Time (store's time)" type="time" value={draft.publish_time} readOnly={ro} onChange={(e) => set('publish_time', e.target.value)}/></Field>
        <ListSelect label="Format" kind="format" lists={page.lists} value={draft.format} disabled={ro} onChange={(v) => set('format', v)}/>
        <ListSelect label="Purpose" kind="purpose" lists={page.lists} value={draft.purpose} disabled={ro} onChange={(v) => set('purpose', v)}/>
        <ListSelect label="Pillar" kind="pillar" lists={page.lists} value={draft.pillar} disabled={ro} optional onChange={(v) => set('pillar', v)}/>
      </div>
      {canSuggestTime(page, draft.publish_day) ? <SuggestTime brand={p.brand} day={draft.publish_day} canChange={canChange} onUse={(t) => set('publish_time', t)}/> : null}
      {WORDS.map(([k, label, max, rows]) => (<Field key={k} label={label} counter={{ n: draft[k].length, max }}>
        <textarea className="input" aria-label={label} rows={rows} maxLength={max} value={draft[k]} readOnly={ro} onChange={(e) => set(k, e.target.value)}/>
      </Field>))}
      {hasPicturePrompts(page) ? <PicturePrompts postId={p.id} version={p.version}/> : null}
      <StoryFrames value={draft.story_frames} readOnly={ro} onChange={(v) => set('story_frames', v)}/>
      <Products brand={p.brand} value={draft.products} readOnly={ro} onChange={(v) => set('products', v)}
        more={<BestSellers brand={p.brand} chosen={draft.products} onAdd={(x) => set('products', [...draft.products, x])}/>}/>
      <Footage value={draft.assets} readOnly={ro} onChange={(v) => set('assets', v)}/>
      <div className="row-wrap" style={{ gap: 16 }}>
        <label className="row" style={{ gap: 6 }}><input type="checkbox" checked={draft.ai_media} disabled={ro} onChange={(e) => set('ai_media', e.target.checked)}/>AI-made media in this post</label>
        {draft.ai_media ? <label className="row" style={{ gap: 6 }}><input type="checkbox" checked={draft.ai_label_on} disabled={ro} onChange={(e) => set('ai_label_on', e.target.checked)}/>Instagram&rsquo;s AI label is on</label> : null}
      </div>
      <Field label="Instagram link, once posted"><input className="input" aria-label="Instagram link, once posted" type="url" placeholder="https://www.instagram.com/p/…" value={draft.instagram_url} readOnly={ro} onChange={(e) => set('instagram_url', e.target.value)}/></Field>
      {canChange ? (<div className="row" style={{ gap: 8 }}>
        <Button variant="primary" icon="check" loading={save.busy === 'fields'} disabled={!!save.busy || !Object.keys(changed).length} onClick={saveAll}>Save changes</Button>
        <Button variant="ghost" icon={p.archived ? 'undo' : 'folder'} loading={save.busy === 'archive'} disabled={!!save.busy} onClick={archive}>{p.archived ? 'Bring back' : 'Archive'}</Button>
      </div>) : null}
    </section>);
}

/** The products a post shows (or the prints a gift round sends, with its own `label`): chosen from the brand's
 * catalogue, loaded only when "Add product" is pressed. `more` is another way to add, beside it (a post's
 * Best-sellers). */
export function Products({ brand, value, readOnly, onChange, label = 'Products in this post', more = null }) {
    const [picking, setPicking] = useState(false);
    return (<Field label={label}>
      <div className="row-wrap" style={{ gap: 6 }}>
        {value.length ? value.map((x) => (<span key={x.id} className="pill">{x.title}
          {readOnly ? null : <button type="button" className="btn ghost xs" aria-label={`Remove ${x.title}`} onClick={() => onChange(value.filter((y) => y.id !== x.id))}>×</button>}</span>))
          : <span className="muted small">None chosen.</span>}
        {readOnly || value.length >= 10 ? null : <Button size="sm" variant="ghost" icon="plus" onClick={() => setPicking(true)}>Add product</Button>}
        {readOnly ? null : more}
      </div>
      {picking ? <ProductPicker brand={brand} chosen={value} onPick={(x) => { onChange([...value, x]); setPicking(false); }} onClose={() => setPicking(false)}/> : null}
    </Field>);
}

/** Shoot & edit's links (plan 2.2): where the raw footage and the edit are kept, each with a name. Only https://
 * addresses are opened as links (the server refuses any other). */
export function Footage({ value, readOnly, onChange }) {
    const edit = (i, patch) => onChange(value.map((x, j) => (j === i ? { ...x, ...patch } : x)));
    if (readOnly) {
        return (<Field label="Footage and edit links">{value.length ? (<ul className="col small" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
          {value.map((x, i) => <li key={i}>{/^https:\/\//.test(x.url) ? <a href={x.url} target="_blank" rel="noopener noreferrer">{x.label}</a> : x.label}</li>)}
        </ul>) : <span className="muted small">None yet.</span>}</Field>);
    }
    return (<Field label="Footage and edit links" hint="Raw footage, the edit, the final file: a name and an https:// link each.">
      <div className="col" style={{ gap: 6 }}>
        {value.map((x, i) => (<div key={i} className="row-wrap" style={{ gap: 6 }}>
          <input className="input sm" style={{ flex: '1 1 120px' }} maxLength={500} placeholder="Raw footage" aria-label={`Name of link ${i + 1}`} value={x.label} onChange={(e) => edit(i, { label: e.target.value })}/>
          <input className="input sm" style={{ flex: '2 1 200px' }} type="url" maxLength={500} placeholder="https://…" aria-label={`Address of link ${i + 1}`} value={x.url} onChange={(e) => edit(i, { url: e.target.value })}/>
          {/^https:\/\//.test(x.url) ? <a className="btn ghost xs" href={x.url} target="_blank" rel="noopener noreferrer" aria-label={`Open ${x.label || 'link'}`}>Open</a> : null}
          <Button size="sm" variant="ghost" iconOnly icon="close" aria-label={`Remove link ${i + 1}`} onClick={() => onChange(value.filter((_, j) => j !== i))}/>
        </div>))}
        {value.length < 10 ? <span><Button size="sm" variant="ghost" icon="plus" onClick={() => onChange([...value, { label: '', url: '' }])}>Add link</Button></span> : null}
      </div>
    </Field>);
}

/** The Story frames that go with a post (owner, 18 Dec 2026; docs/plans/instagram-calendar-sheet-gaps.md): each frame's
 * words, its sticker (poll, question box, link) and its picture or footage, at most 10. For a Story post they are the
 * Story; for a feed post, the Stories that send people to it. */
export function StoryFrames({ value, readOnly, onChange }) {
    const edit = (i, patch) => onChange(value.map((x, j) => (j === i ? { ...x, ...patch } : x)));
    if (readOnly) {
        return (<Field label="Story frames">{value.length ? (<ol className="col small" style={{ paddingLeft: 18, margin: 0, gap: 4 }}>
          {value.map((f, i) => <li key={i}>{f.text}{f.sticker ? <span className="muted"> · Sticker: {f.sticker}</span> : null}{f.asset ? <span className="muted"> · Picture: {f.asset}</span> : null}</li>)}
        </ol>) : <span className="muted small">None planned.</span>}</Field>);
    }
    return (<Field label="Story frames" hint="Each frame's words, its sticker (poll, question box, link) and its picture. At most 10.">
      <div className="col" style={{ gap: 6 }}>
        {value.map((f, i) => (<div key={i} className="row-wrap ig-frame" style={{ gap: 6 }}>
          <span className="muted small" aria-hidden="true">{i + 1}.</span>
          <input className="input sm" style={{ flex: '2 1 200px' }} maxLength={500} placeholder="Words on the frame" aria-label={`Words of frame ${i + 1}`} value={f.text} onChange={(e) => edit(i, { text: e.target.value })}/>
          <input className="input sm" style={{ flex: '1 1 120px' }} maxLength={300} placeholder="Sticker" aria-label={`Sticker of frame ${i + 1}`} value={f.sticker} onChange={(e) => edit(i, { sticker: e.target.value })}/>
          <input className="input sm" style={{ flex: '1 1 120px' }} maxLength={300} placeholder="Picture or footage" aria-label={`Picture of frame ${i + 1}`} value={f.asset} onChange={(e) => edit(i, { asset: e.target.value })}/>
          <Button size="sm" variant="ghost" iconOnly icon="close" aria-label={`Remove frame ${i + 1}`} onClick={() => onChange(value.filter((_, j) => j !== i))}/>
        </div>))}
        {value.length < MAX_FRAMES ? <span><Button size="sm" variant="ghost" icon="plus" onClick={() => onChange([...value, { text: '', sticker: '', asset: '' }])}>Add frame</Button></span> : null}
      </div>
    </Field>);
}
const MAX_FRAMES = 10; // as the server (service.MAX_FRAMES)

function ProductPicker({ brand, chosen, onPick, onClose }) {
    const q = useApi(`/brands/${brand}/products`);
    const [find, setFind] = useState('');
    const rows = (q.data ?? []).filter((x) => !chosen.some((c) => c.id === x.handle) && x.title.toLowerCase().includes(find.toLowerCase())).slice(0, 30);
    return (<Dialog title="Add a product" onClose={onClose}>
      <input className="input" placeholder="Search products" aria-label="Search products" value={find} onChange={(e) => setFind(e.target.value)} data-autofocus/>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={4}/> : (
        <ul className="col" style={{ listStyle: 'none', padding: 0, margin: '8px 0 0', maxHeight: 360, overflow: 'auto' }}>{rows.map((x) => (<li key={x.handle}>
          <button type="button" className="btn ghost" style={{ width: '100%', justifyContent: 'flex-start' }} onClick={() => onPick({ id: x.handle, title: x.title })}>{x.title}</button>
        </li>))}</ul>)}
    </Dialog>);
}

export function History({ lines, people }) {
    if (!lines?.length) return null;
    return (<section aria-label="History">
      <h3 className="card-title">History</h3>
      <Paged rows={lines} size={IG_ROWS}>{(rows) => (<ul className="col small" style={{ listStyle: 'none', padding: 0, margin: 0 }}>{rows.map((h, i) => (<li key={i}>
        <span className="muted">{fmtDateTime(h.at)} · {h.by_user}</span> {historyText(h, people)}{h.note ? <> — <i>{h.note}</i></> : null}
      </li>))}</ul>)}</Paged>
    </section>);
}

const dayTime = (at, zone) => { const t = storeDateTime(at, zone); return { publish_day: t.day, publish_time: t.time }; };

/** Everything a post's form edits, as stored (dates on the store's clock): the start of a draft. */
export function postDraft(p, zone) {
    return { ...Object.fromEntries(WORDS.map(([k]) => [k, p[k] ?? ''])), title: p.title, format: p.format, purpose: p.purpose,
        pillar: p.pillar ?? '', ...dayTime(p.publish_at, zone), ai_media: !!p.ai_media, ai_label_on: !!p.ai_label_on,
        instagram_url: p.instagram_url ?? '', products: p.products ?? [], assets: p.assets ?? [], place: p.place ?? '',
        story_frames: framesDraft(p.story_frames) };
}

// Every frame with its three parts as text, so the frame inputs always have a value.
const framesDraft = (frames) => (frames ?? []).map((f) => ({ text: f.text ?? '', sticker: f.sticker ?? '', asset: f.asset ?? '' }));

/** The changed fields as the server takes them: links without a name or address, and blank frames, are left out. */
export function wordsToSend(changed) {
    const out = 'assets' in changed ? { ...changed, assets: footageLinks(changed.assets) } : { ...changed };
    if ('story_frames' in out) out.story_frames = storyFramesToSend(out.story_frames);
    return out;
}

export function ListSelect({ label, kind, lists, value, onChange, disabled, optional }) {
    const items = lists?.[kind] ?? [];
    return (<Field label={label}>
      <select className="input" aria-label={label} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {optional || !value ? <option value="">{optional ? 'None' : 'Choose…'}</option> : null}
        {items.map((i) => <option key={i.key} value={i.key}>{i.label}</option>)}
        {value && !items.some((i) => i.key === value) ? <option value={value}>{value}</option> : null}
      </select>
    </Field>);
}

/** "Put in calendar": a new post, from scratch, from an idea or on a day of the calendar (`day`). `brand` is the top
 * bar's ('all' lets the person choose). */
export function NewPostDialog({ brand, idea, day, lists, onSaved, onClose }) {
    const toast = useToast();
    const [id] = useState(newId);
    const [draft, setDraft] = useState({
        brand: brand !== 'all' ? brand : idea?.brand && idea.brand !== 'both' ? idea.brand : 'ridhi',
        title: idea?.title ?? '', format: idea?.format || lists?.format?.[0]?.key || '', purpose: idea?.purpose ?? '',
        pillar: idea?.pillar ?? '', publish_day: day ?? '', publish_time: '10:00', hook: idea?.hooks?.[0] ?? '',
    });
    const [saving, setSaving] = useState(false);
    const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }));
    const ready = draft.title.trim() && draft.format && draft.purpose && draft.publish_day && draft.publish_time;
    const save = async () => {
        setSaving(true);
        try {
            const d = await api.post('/instagram/posts', { ...draft, id, idea_id: idea?.id, products: idea?.products ?? [] });
            toast.ok(`In the calendar: ${d.post.title.slice(0, 60)}, ${fmtDay(d.post.publish_day)}. Its steps are dated back from that day.`);
            onSaved(d.post);
        } catch (e) { toast.error(new Error(`${draft.title.slice(0, 60) || 'New post'}: ${e.message}`)); setSaving(false); }
    };
    return (<Dialog title="Put a post in the calendar" sub={idea ? `From the idea "${idea.title.slice(0, 80)}"` : null} onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" icon="calendar" loading={saving} disabled={saving || !ready} onClick={save}>Put in calendar</Button></>}>
      <div className="col" style={{ gap: 10 }}>
        {brand === 'all' ? (<Field label="Brand"><select className="input" aria-label="Brand" value={draft.brand} onChange={(e) => set('brand', e.target.value)}>
          <option value="ridhi">Ridhi Block Print</option><option value="cpc">Cotton Print Club</option></select></Field>) : null}
        <Field label="Title"><input className="input" aria-label="Title" maxLength={300} value={draft.title} onChange={(e) => set('title', e.target.value)} data-autofocus/></Field>
        <div className="row-wrap" style={{ gap: 8 }}>
          <ListSelect label="Format" kind="format" lists={lists} value={draft.format} onChange={(v) => set('format', v)}/>
          <ListSelect label="Purpose" kind="purpose" lists={lists} value={draft.purpose} onChange={(v) => set('purpose', v)}/>
          <ListSelect label="Pillar" kind="pillar" lists={lists} value={draft.pillar} optional onChange={(v) => set('pillar', v)}/>
        </div>
        <div className="row-wrap" style={{ gap: 8 }}>
          <Field label="Post date (store's day)"><input className="input" aria-label="Post date (store's day)" type="date" value={draft.publish_day} onChange={(e) => set('publish_day', e.target.value)}/></Field>
          <Field label="Time (store's time)"><input className="input" aria-label="Time (store's time)" type="time" value={draft.publish_time} onChange={(e) => set('publish_time', e.target.value)}/></Field>
        </div>
      </div>
    </Dialog>);
}
