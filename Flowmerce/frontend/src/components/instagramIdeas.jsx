'use client';
/*
 * Instagram > Ideas (owner, 17 Dec 2026; docs/plans/instagram-calendar.md): the idea bank the team writes, edits and
 * archives themselves. 15 a page (owner, 21 Dec 2026), newest change first (GET /api/instagram/ideas, one request).
 * IdeaBank draws the card, so the Content board's Ideas column shows the same one. An idea is for one brand
 * or both. The starting ideas from the Instagram playbook are marked "from playbook" and edit like any other.
 * "Put in calendar" turns an idea into a post (title, format, purpose, pillar, first hook and products carried over).
 * "Copy" starts a new idea with the same words. Ideas are archived, never deleted. Saves fail loudly (toast); an edit
 * from an older copy is refused with who changed it. While INSTAGRAM_WORK_PAGE is on each open idea also has Remove
 * (owner, 29 Dec 2026), which archives it after one question.
 */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { useSearchParams } from '../lib/nav';
import { ideaCopy, labelOf, newId } from '../lib/instagram';
import { RemoveButton } from './instagramCardActions';
import { NewPostDialog } from './instagramPost';
import { IgError, pageFoot, useReloadAfterPost } from './instagramWork';
import { Dialog, useToast } from './overlays';
import { BrandTag, Button, Card, Empty, Field, LoadingBlock, Pill } from './ui';

/** The address of one page of the idea bank, as the page and the Content board both ask for it. */
export const ideasPath = (brand, archived = false, page = 0) => `/instagram/ideas${qs({ brand, archived: archived ? 1 : undefined, page: page || undefined })}`;

export function IdeasPage({ brand }) {
    const [archived, setArchived] = useState(false);
    const [page, setPage] = useState(0);
    const q = useApi(ideasPath(brand, archived, page));
    useReloadAfterPost(q);
    return <IdeaBank brand={brand} q={q} archived={archived} setArchived={setArchived} page={page} setPage={setPage}/>;
}

/** The idea bank as a card: Open or Archived ideas a page at a time, with New idea, Put in calendar, Edit and Copy. */
export function IdeaBank({ brand, q, archived, setArchived, page, setPage, onSaved }) {
    const saved = onSaved ?? q.reload;
    const [, setSp] = useSearchParams();
    const [editing, setEditing] = useState(null);
    const [planning, setPlanning] = useState(null);
    const canChange = useChangeable('instagram');
    if (q.error) return <IgError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    // The new post opens over the calendar, on the post's own month.
    const openPost = (p) => { const next = new URLSearchParams(window.location.search); next.set('tab', 'calendar'); next.set('month', p.publish_day.slice(0, 7)); next.set('post', p.id); setSp(next); };
    return (<Card title={archived ? 'Archived ideas' : 'Idea bank'} sub={`${d.total} idea${d.total === 1 ? '' : 's'}`}
      actions={<>
        <span className="seg sm" role="group" aria-label="Which ideas">
          <button type="button" aria-pressed={!archived} onClick={() => { setArchived(false); setPage(0); }}>Open</button>
          <button type="button" aria-pressed={archived} onClick={() => { setArchived(true); setPage(0); }}>Archived</button>
        </span>
        {canChange ? <Button variant="primary" icon="plus" onClick={() => setEditing({})}>New idea</Button> : null}
      </>}
      foot={pageFoot({ page, total: d.total, size: d.page_size, onPage: setPage })}>
      {d.ideas.length ? (<ul className="col" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 0 }}>{d.ideas.map((i) => (
        <li key={i.id} className="col" style={{ gap: 4, padding: '12px 0', borderTop: '1px solid var(--line-2)' }}>
          <div className="row-wrap" style={{ gap: 8 }}>
            {i.brand === 'both' ? <Pill>Both brands</Pill> : <BrandTag id={i.brand}/>}
            <b style={{ flex: '1 1 240px', minWidth: 0 }}>{i.title}</b>
            {i.format ? <Pill>{labelOf(d.lists, 'format', i.format)}</Pill> : null}
            {i.purpose ? <Pill tone="info">{labelOf(d.lists, 'purpose', i.purpose)}</Pill> : null}
            {i.source === 'playbook' ? <Pill tone="outline">From playbook</Pill> : null}
            {i.source === 'Flowmerce' ? <Pill tone="outline">From Flowmerce</Pill> : null}
          </div>
          {i.hooks?.length ? <span className="small">Hook: &ldquo;{i.hooks[0]}&rdquo;</span> : null}
          {i.description ? <span className="muted small">{i.description}</span> : null}
          {canChange ? (<div className="row" style={{ gap: 6 }}>
            {!archived ? <Button size="sm" icon="calendar" onClick={() => setPlanning(i)}>Put in calendar</Button> : null}
            <Button size="sm" variant="ghost" icon="edit" onClick={() => setEditing(i)}>Edit</Button>
            {archived ? null : <RemoveButton what="idea" item={i} onSaved={saved}/>}
            <Button size="sm" variant="ghost" icon="copy" onClick={() => setEditing(ideaCopy(i))}>Copy</Button>
          </div>) : null}
        </li>))}</ul>)
        : <Empty icon="star" title={archived ? 'No archived ideas' : 'No ideas yet'}>{archived ? 'Archived ideas show here.' : 'Write the first one with New idea.'}</Empty>}
      {editing ? <IdeaDialog idea={editing} brand={brand} lists={d.lists} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); saved(); }}/> : null}
      {planning ? <NewPostDialog brand={brand ?? 'all'} idea={planning} lists={d.lists} onClose={() => setPlanning(null)}
        onSaved={(p) => { setPlanning(null); openPost(p); }}/> : null}
    </Card>);
}

/** Write or change an idea. Only the title is needed; an idea for "both brands" shows on either. */
function IdeaDialog({ idea, brand, lists, onSaved, onClose }) {
    const toast = useToast();
    const isNew = !idea.id;
    const [id] = useState(() => idea.id ?? newId());
    const [draft, setDraft] = useState({
        title: idea.title ?? '', description: idea.description ?? '', brand: idea.brand ?? brand ?? 'both',
        format: idea.format ?? '', purpose: idea.purpose ?? '', pillar: idea.pillar ?? '',
        hooks: (idea.hooks ?? []).join('\n'), shoot_needs: idea.shoot_needs ?? '', season: idea.season ?? '',
    });
    const [saving, setSaving] = useState('');
    const set = (k, v) => setDraft((x) => ({ ...x, [k]: v }));
    const body = () => ({ ...draft, hooks: draft.hooks.split('\n').map((h) => h.trim()).filter(Boolean).slice(0, 5) });
    const send = async (what, call, okText) => {
        setSaving(what);
        try { await call(); toast.ok(okText); onSaved(); }
        catch (e) { toast.error(new Error(`${draft.title.slice(0, 60) || 'Idea'}: ${e.message}`)); setSaving(''); }
    };
    const save = () => send('save', () => (isNew ? api.post('/instagram/ideas', { ...body(), id, source: 'team', products: idea.products ?? [] })
        : api.patch(`/instagram/ideas/${id}`, { ...body(), version: idea.version })), isNew ? 'Idea added.' : 'Idea saved.');
    const archive = () => send('archive', () => api.patch(`/instagram/ideas/${id}`, { archived: !idea.archived, version: idea.version }),
        idea.archived ? 'Idea brought back.' : 'Idea archived.');
    const pick = (label, kind) => (<Field label={label}><select className="input" aria-label={label} value={draft[kind]} onChange={(e) => set(kind, e.target.value)}>
      <option value="">None</option>{(lists?.[kind] ?? []).map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
      {draft[kind] && !(lists?.[kind] ?? []).some((x) => x.key === draft[kind]) ? <option value={draft[kind]}>{draft[kind]}</option> : null}
    </select></Field>);
    return (<Dialog title={isNew ? (idea.title ? 'Copy of an idea' : 'New idea') : 'Edit idea'} onClose={onClose} wide
      footer={<>
        {!isNew ? <Button variant="ghost" icon={idea.archived ? 'undo' : 'folder'} loading={saving === 'archive'} disabled={!!saving} onClick={archive}>{idea.archived ? 'Bring back' : 'Archive'}</Button> : null}
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={saving === 'save'} disabled={!!saving || !draft.title.trim()} onClick={save}>Save</Button>
      </>}>
      <div className="col" style={{ gap: 10 }}>
        <Field label="Idea"><input className="input" aria-label="Idea" maxLength={300} value={draft.title} onChange={(e) => set('title', e.target.value)} data-autofocus/></Field>
        <Field label="For"><select className="input" aria-label="For" value={draft.brand} onChange={(e) => set('brand', e.target.value)}>
          <option value="both">Both brands</option><option value="ridhi">Ridhi Block Print</option><option value="cpc">Cotton Print Club</option></select></Field>
        <div className="row-wrap" style={{ gap: 8 }}>{pick('Format', 'format')}{pick('Purpose', 'purpose')}{pick('Pillar', 'pillar')}</div>
        <Field label="Hooks, one per line (at most 5)"><textarea className="input" aria-label="Hooks, one per line (at most 5)" rows={3} value={draft.hooks} onChange={(e) => set('hooks', e.target.value)}/></Field>
        <Field label="Details" counter={{ n: draft.description.length, max: 5000 }}><textarea className="input" aria-label="Details" rows={4} maxLength={5000} value={draft.description} onChange={(e) => set('description', e.target.value)}/></Field>
        <Field label="What the shoot needs"><textarea className="input" aria-label="What the shoot needs" rows={2} maxLength={2000} value={draft.shoot_needs} onChange={(e) => set('shoot_needs', e.target.value)}/></Field>
        <Field label="Season or moment"><input className="input" aria-label="Season or moment" maxLength={100} value={draft.season} onChange={(e) => set('season', e.target.value)}/></Field>
      </div>
    </Dialog>);
}
