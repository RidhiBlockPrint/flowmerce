'use client';
/*
 * Edit and Remove on every Instagram post and idea (owner, 29 Dec 2026: "add a button if we want to remove or edit a
 * idea"; docs/plans/instagram-work-page.md), while INSTAGRAM_WORK_PAGE is on.
 *
 *   useWorkPage    whether the switch is on (the server lists it in pagesOff while it is off).
 *   CardActions    a post's Edit and Remove; `small` shows them as two icons over a calendar card.
 *   RemoveButton   Remove for a post or an idea: asks once, then archives it. Hidden, never deleted (owner's choice).
 *   EditPost       a small form with the post's title, date, time, format and purpose; it reads the post when it opens,
 *                  so it starts from what is stored now. Every other word is in the post itself.
 *   RemovedPosts   Calendar > Removed: the posts taken out, the last one first, with Bring back.
 * Errors: a save fails loudly with the post's or idea's title. One from an older copy is refused by the server; the form
 * then reads the post again and keeps what was typed. View-only people see no buttons.
 */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useApp, useChangeable } from '../lib/app';
import { fmtDay } from '../lib/format';
import { changedFields } from '../lib/instagram';
import { ListSelect, postDraft } from './instagramPost';
import { ConfirmDialog, Dialog, useToast } from './overlays';
import { BrandTag, Button, Empty, ErrorState, Field, LoadingBlock } from './ui';

const BACK_FROM = { post: 'Bring it back from Calendar, Removed.', idea: 'Bring it back from Archived, with Edit.' };
const LEAVES = { post: 'It leaves the calendar and the work lists.', idea: 'It leaves the list of open ideas.' };

/** True while INSTAGRAM_WORK_PAGE is on. */
export function useWorkPage() {
    const { me } = useApp();
    return !(me?.pagesOff ?? []).includes('instagramWorkPage');
}

/** `post`: { id, title, version }. */
export function CardActions({ post, onSaved, small = false }) {
    const on = useWorkPage();
    const canChange = useChangeable('instagram');
    const [editing, setEditing] = useState(false);
    if (!on || !canChange) return null;
    return (<span className={small ? 'ig-card-tools' : 'row'} style={small ? undefined : { gap: 4 }}>
      <Button size="sm" variant="ghost" icon="edit" iconOnly={small} aria-label={`Edit ${post.title}`} title="Edit" onClick={() => setEditing(true)}>{small ? null : 'Edit'}</Button>
      <RemoveButton what="post" item={post} onSaved={onSaved} small={small}/>
      {editing ? <EditPost post={post} onClose={() => setEditing(false)} onSaved={onSaved}/> : null}
    </span>);
}

/** `item`: { id, title, version } of a post or an idea (`what`). */
export function RemoveButton({ what, item, onSaved, small = false }) {
    const on = useWorkPage();
    const canChange = useChangeable('instagram');
    const [asking, setAsking] = useState(false);
    const [busy, archive] = useArchive(what, item, onSaved);
    if (!on || !canChange) return null;
    const remove = async () => { await archive(true); setAsking(false); };
    return (<>
      <Button size="sm" variant="ghost" icon="close" iconOnly={small} aria-label={`Remove ${item.title}`} title="Remove" onClick={() => setAsking(true)}>{small ? null : 'Remove'}</Button>
      {asking ? (<ConfirmDialog title={`Remove “${item.title}”?`} confirmLabel="Remove" danger busy={busy} onConfirm={remove} onClose={() => setAsking(false)}>
        <p>{LEAVES[what]} Nothing is deleted. {BACK_FROM[what]}</p>
      </ConfirmDialog>) : null}
    </>);
}

/** [saving now, save]: hides a post or idea (true) or brings it back (false), and reads the list again. */
function useArchive(what, item, onSaved) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const save = async (archived) => {
        setBusy(true);
        try {
            await api.patch(`/instagram/${what}s/${item.id}`, { archived, version: item.version });
            toast.ok(archived ? `Removed. ${BACK_FROM[what]}` : 'Back in the calendar.');
            onSaved();
        } catch (e) {
            toast.error(new Error(`${item.title.slice(0, 60)}: ${e.message}`));
            if (e.status === 409) onSaved();
        } finally { setBusy(false); }
    };
    return [busy, save];
}

function EditPost({ post, onClose, onSaved }) {
    const toast = useToast();
    const q = useApi(`/instagram/posts/${encodeURIComponent(post.id)}`, { remember: false });
    const [typed, setTyped] = useState({});
    const [busy, setBusy] = useState(false);
    const stored = q.data ? postDraft(q.data.post, q.data.brands[q.data.post.brand].timezone) : null;
    const draft = { ...stored, ...typed };
    const changed = stored ? changedFields(stored, draft) : {};
    const set = (k, v) => setTyped((t) => ({ ...t, [k]: v }));
    const complete = draft.title?.trim() && draft.publish_day && draft.publish_time;
    const save = async () => {
        setBusy(true);
        try {
            await api.patch(`/instagram/posts/${post.id}`, { ...changed, version: q.data.post.version });
            toast.ok('Saved.');
            onClose();
            onSaved();
        } catch (e) {
            toast.error(new Error(`${post.title.slice(0, 60)}: ${e.message}`));
            if (e.status === 409) q.reload();
        } finally { setBusy(false); }
    };
    return (<Dialog title="Edit post" sub="A new date moves the open steps with it. For the script, caption and products, open the post." onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={busy} disabled={busy || !complete || !Object.keys(changed).length} onClick={save}>Save changes</Button></>}>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !stored ? <LoadingBlock rows={4}/> : (<div className="col" style={{ gap: 10 }}>
        <Field label="Title"><input className="input" aria-label="Title" maxLength={300} value={draft.title} onChange={(e) => set('title', e.target.value)} data-autofocus/></Field>
        <div className="row-wrap" style={{ gap: 8 }}>
          <Field label="Post date (store's day)"><input className="input" type="date" aria-label="Post date (store's day)" value={draft.publish_day} onChange={(e) => set('publish_day', e.target.value)}/></Field>
          <Field label="Time (store's time)"><input className="input" type="time" aria-label="Time (store's time)" value={draft.publish_time} onChange={(e) => set('publish_time', e.target.value)}/></Field>
        </div>
        <div className="row-wrap" style={{ gap: 8 }}>
          <ListSelect label="Format" kind="format" lists={q.data.lists} value={draft.format} onChange={(v) => set('format', v)}/>
          <ListSelect label="Purpose" kind="purpose" lists={q.data.lists} value={draft.purpose} onChange={(v) => set('purpose', v)}/>
        </div>
      </div>)}
    </Dialog>);
}

/** `brand` is the top bar's; undefined on All, where each post's brand is named. */
export function RemovedPosts({ brand, onClose, onSaved }) {
    const [page, setPage] = useState(0);
    const q = useApi(`/instagram/removed${qs({ brand, page: page || undefined })}`, { remember: false });
    // The last post of the last page brought back leaves that page empty: go to the one before it.
    const saved = () => { if (page && q.data.posts.length === 1) setPage(page - 1); else q.reload(); onSaved(); };
    const more = q.data && q.data.total > (page + 1) * q.data.page_size;
    return (<Dialog title="Removed posts" sub="The last one removed first. A post comes back on its own date." onClose={onClose} wide
      footer={<>
        {page ? <Button variant="ghost" onClick={() => setPage(page - 1)}>Previous</Button> : null}
        {more ? <Button variant="ghost" onClick={() => setPage(page + 1)}>Next</Button> : null}
        <Button onClick={onClose}>Close</Button></>}>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={4}/>
        : q.data.posts.length ? (<ul className="ig-rows">{q.data.posts.map((p) => <RemovedRow key={p.id} post={p} brand={brand} onSaved={saved}/>)}</ul>)
          : <Empty icon="folder" title="Nothing removed">Posts you remove are listed here.</Empty>}
    </Dialog>);
}

function RemovedRow({ post, brand, onSaved }) {
    const [busy, archive] = useArchive('post', post, onSaved);
    return (<li className="row-wrap" style={{ gap: 8, padding: '10px 0', borderTop: '1px solid var(--line-2)' }}>
      <span className="small" style={{ width: 52 }}>{fmtDay(post.publish_day)}</span>
      {brand ? null : <BrandTag id={post.brand}/>}
      <span style={{ flex: '1 1 200px', minWidth: 0 }}>{post.title}</span>
      <Button size="sm" icon="undo" loading={busy} disabled={busy} onClick={() => archive(false)}>Bring back</Button>
    </li>);
}
