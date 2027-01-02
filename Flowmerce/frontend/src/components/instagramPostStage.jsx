'use client';
/*
 * Instagram: one post, opened on its current stage (owner, 18 Dec 2026: "the right side window is too much cluttered";
 * docs/plans/instagram-post-panel.md, phase A). Shown while INSTAGRAM_STAGE_PANEL is on; off, instagramPost.jsx's
 * PostDrawer opens as before.
 *
 *   StagePostDrawer  opens over any Instagram page while the address has ?post=<id>. The panel shows the stage line,
 *                    this step (who, due, Done; Skip under "…"), Send back at Verification, the Move to offer while the
 *                    post is at risk, the checks still to read, and only the fields the current stage needs
 *                    (lib/instagram.js peekFields), with longer words as short previews.
 *                    "Open full post" widens the same panel to the whole screen: every stage as a folding section, every
 *                    step's person and date beside it, then checks and history. One draft for both, so words typed
 *                    and not yet saved survive the switch. With INSTAGRAM_NEW_LOOK on, the phone-shaped preview
 *                    (instagramPreview.jsx) sits beside the full post's fields, drawn from the same draft. "Print brief" prints the post on paper (owner, 18 Dec 2026;
 *                    docs/plans/instagram-calendar-sheet-gaps.md): PostBrief is drawn straight into the page body and
 *                    globals.css prints only it.
 *                    With INSTAGRAM_CONTENT_ENGINE on, the script and shot plan Flowmerce writes (instagramScript.jsx;
 *                    owner, 22 Dec 2026) stands above the fields; the boxes it fills are not drawn while it counts,
 *                    and at Script the optional ones without words fold under "More words" (instagram-content-planner-fixes.md, 3.5).
 *                    The final pack (instagramPack.jsx, part C) takes the footage links at Shoot and Editing, and at
 *                    Verification and Post draws the caption, hashtags, alt text and audio itself, with the Amazon link.
 *                    At Shoot and Editing, and across the top of the full post, a Reel has its Edit brief box (instagramBrief.jsx).
 * Errors, as the old panel: one request when it opens; every save carries the version read, so a change someone else
 * made first is refused and the post is read again; saves fail loudly with a toast naming the post, and typed words
 * stay on screen: a field with unsaved words stays in the panel even after its step is marked done. Step changes save at once; words wait for "Save changes". View-only people get no buttons that change
 * anything (the server refuses them anyway).
 */
import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { api, useApi } from '../lib/api';
import { useApp, useChangeable } from '../lib/app';
import { fmtDay } from '../lib/format';
import { STAGE_LABEL, STAGE_ORDER, STEP_LABEL, FLAG_LABEL, FLAG_TONE, changedFields, currentStage, labelOf, peekFields, personName, postTimes, postedUnchecked, sectionFields, sectionOf, stageDots } from '../lib/instagram';
import { asSeen, closedByGoodToShoot, earlyBoxes, hiddenBoxes, placeOf, planFields, splitChanges, withAngles } from '../lib/instagramScript';
import { besidePack, keptBesideLinks, packBoxes, packSection, showsPack, showsWords, takesLinks } from '../lib/instagramPack';
import { BestSellers } from './instagramBestSellers';
import { Footage, History, ListSelect, MoveOffer, Products, SendBack, StepWhoWhen, Steps, StoryFrames, WarningItems, WORDS, archiveSaver, postDraft, stepSaver, useSave, wordsToSend } from './instagramPost';
import { BRIEF_STAGES, hasBriefBox } from '../lib/instagramBrief';
import { canSuggestTime, hasPicturePrompts } from '../lib/instagramDayPlan';
import { EditBrief } from './instagramBrief';
import { PicturePrompts, SuggestTime } from './instagramDayPlan';
import { useNewLook } from './instagramLook';
import { Icon } from './Icon';
import { PackMissing, PackPart, PostLinks } from './instagramPack';
import { FramesOnPaper } from './instagramPaper';
import { PostPreview } from './instagramPreview';
import { PostLinkButton } from './instagramSales';
import { PlanOnPaper, ScriptPart } from './instagramScript';
import { Drawer } from './overlays';
import { BrandTag, Button, ErrorState, Field, LoadingBlock, Menu, Pill } from './ui';

/** Where the panel offers the tracked-link builder (with Sales on): at Post and once posted (plan 3.3). */
const LINK_STAGES = ['post', 'posted', 'finished'];
// A carousel's pictures are made between its script and its check (owner, 29 Dec 2026: day 1 and day 2).
const PICTURE_STAGES = ['script', 'shoot', 'editing'];
const WORD_FIELDS = Object.fromEntries(WORDS.map(([key, label, max, rows]) => [key, { label, max, rows }]));
const FIELD_LABEL = {
    ...Object.fromEntries(WORDS.map(([key, label]) => [key, label])),
    title: 'Title', publish_day: "Post date (store's day)", publish_time: "Time (store's time)", format: 'Format', purpose: 'Purpose',
    pillar: 'Pillar', place: 'Filming place', products: 'Products in this post', assets: 'Footage and edit links', ai_media: 'AI-made media', instagram_url: 'Instagram link',
    story_frames: 'Story frames',
};

/** The post over the page, from the address's ?post=. `brand` is the top bar's (undefined on All, where the post's
 * brand is named). */
export function StagePostDrawer({ postId, brand, onClose, onChanged }) {
    const q = useApi(`/instagram/posts/${encodeURIComponent(postId)}`, { remember: false });
    // Held here, outside the post's keyed form, so another post keeps the full view open.
    const [full, setFull] = useState(null); // null: the panel; otherwise the full post, opened at this section
    const title = q.data?.post?.title ?? 'Post';
    return (<Drawer title={title} onClose={onClose}>
      {q.error && q.data?.post?.id !== postId ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={6}/>
        : <StagePost key={q.data.post.id} page={q.data} brand={brand} full={full} setFull={setFull}
            onSaved={(d) => { q.setData(d); onChanged?.(); }} onReload={q.reload} readError={q.error}/>}
    </Drawer>);
}

// Kept by post, not by version or date: a step saved or a new date meanwhile must not wipe unsaved words.
// Only what somebody typed is held (`typed`); every other field follows the stored post, so the words a finished script
// puts in the boxes show up by themselves.
function StagePost({ page, brand, full, setFull, onSaved, onReload, readError }) {
    const p = page.post;
    const canChange = useChangeable('instagram');
    const save = useSave(p, onSaved, onReload);
    const zone = page.brands?.[p.brand]?.timezone ?? 'America/New_York';
    const [typed, setTyped] = useState({});
    const draft = { ...postDraft(p, zone), ...typed };
    // Every field typed into since the panel opened stays in it, even once its words match the stored ones again: the
    // field and where it stood, open or folded (placeOf).
    const [touched, setTouched] = useState({});
    const changed = changedFields(postDraft(p, zone), draft);
    const set = (k, v) => { setTyped((d) => ({ ...d, [k]: v })); setTouched((t) => (k in t ? t : { ...t, [k]: placeOf(k, page) })); };
    const form = { page, draft, zone, ro: !canChange, set };
    // Words typed in a box the shot plan has filled since stay on screen; the rest of the post can still be saved.
    const { free, held } = splitChanges(changed, page.script);
    const saveWords = async () => {
        const sent = typed;
        const saved = await save.run('fields', (version) => api.patch(`/instagram/posts/${p.id}`, { ...wordsToSend(free), version }), 'Saved.');
        if (saved) setTyped((now) => Object.fromEntries(Object.entries(now).filter(([k, v]) => held.includes(k) || v !== sent[k])));   // typed meanwhile stays
    };
    const script = { page, canChange, save, stage: currentStage(p), onReload, unsaved: Object.keys(changed) };
    const shared = { page, form, canChange, save, zone, script, touched };
    return (<div className={full ? 'col lp-dive' : 'col'} style={{ gap: 14, padding: full ? undefined : '14px 18px 0' }}>
      <TitleBar page={page} brand={brand} zone={zone} full={!!full} onFull={() => setFull(full ? null : currentStage(p))}/>
      {readError ? <div className="callout warn" role="status"><span>This post could not be refreshed: {readError.message} It shows what was read before. <Button size="sm" onClick={onReload}>Read again</Button></span></div> : null}
      {full ? <FullPost {...shared} openAt={full}/> : <Peek {...shared} onEdit={(stage) => setFull(stage)}/>}
      {canChange && Object.keys(changed).length ? (<div className="ig-save-bar">
        <span className="small">{held.length ? `The shot plan now fills ${held.map((k) => FIELD_LABEL[k]).join(', ')}. Copy the words you want to keep into the plan, then press Undo.` : 'Unsaved changes'}</span>
        <Button variant="ghost" size="sm" disabled={!!save.busy} onClick={() => { setTyped({}); setTouched({}); }}>Undo</Button>
        <Button variant="primary" size="sm" icon="check" loading={save.busy === 'fields'} disabled={!!save.busy || !Object.keys(free).length} onClick={saveWords}>Save changes</Button>
      </div>) : null}
    </div>);
}

function TitleBar({ page, brand, zone, full, onFull }) {
    const p = page.post;
    return (<div className="row-wrap" style={{ gap: 8 }}>
      {brand ? null : <BrandTag id={p.brand}/>}
      <Pill>{labelOf(page.lists, 'format', p.format)}</Pill>
      {p.at_risk ? <Pill tone="crit">At risk</Pill> : null}
      <span className="muted small" style={{ flex: '1 1 180px' }}>{fmtDay(p.publish_day)} · {postTimes(p.publish_at, zone, page.team_timezone)}</span>
      <Button size="sm" variant="secondary" icon={full ? 'chevronLeft' : 'external'} onClick={onFull}>{full ? 'Back to this step' : 'Open full post'}</Button>
    </div>);
}

/** The panel: the stage line, this step, and only what this stage needs. */
function Peek({ page, form, canChange, save, zone, touched, onEdit, script }) {
    const p = page.post;
    const unsaved = Object.keys(touched);
    const stage = currentStage(p);
    const inPlan = hiddenBoxes(page.script, script.unsaved);
    const all = peekFields(stage, p, unsaved);
    const drawn = (list) => besidePack(list.filter((f) => !inPlan.includes(f)), page.pack, stage, keptBesideLinks(p, unsaved));
    const fields = { ask: drawn(withAngles(all.ask, stage, page.script)), read: drawn(all.read) };
    const early = earlyBoxes(stage, fields.ask, page, touched);
    const { me } = useApp();
    const salesOn = !(me?.pagesOff ?? []).includes('instagramSales');
    return (<>
      <StageLine post={p} people={page.people}/>
      <StepNow page={page} stage={stage} canChange={canChange} save={save}/>
      {canChange && p.move_to ? <MoveOffer post={p} zone={zone} save={save}/> : null}
      <Checks page={page} canChange={canChange} save={save} open={stage === 'verification' || stage === 'post'}/>
      <PackOf page={page} form={form} script={script}/>
      {showsWords(page.pack, stage) && page.script?.plan ? <details className="more"><summary>Shot plan</summary><ScriptPart {...script}/></details> : <ScriptPart {...script}/>}
      {takesLinks(page.pack, stage) ? <PostLinks page={page} canChange={canChange} save={save} waiting={script.unsaved.includes('assets')}/> : null}
      {early.open.map((field) => <FieldControl key={field} field={field} form={form}/>)}
      {early.later.length ? <p className="small muted" style={{ margin: 0 }}>The hashtags come with the final pack.</p> : null}
      <MoreWords fields={early.more} touched={touched} form={form}/>
      {fields.read.map((field) => <Preview key={field} field={field} value={form.draft[field]} onEdit={() => onEdit(sectionOf(field) ?? stage)}/>)}
      {hasPicturePrompts(page) && PICTURE_STAGES.includes(stage) ? <PicturePrompts postId={p.id} version={p.version}/> : null}
      {BRIEF_STAGES.includes(stage) && hasBriefBox(page) ? <EditBrief page={page} canChange={canChange}/> : null}
      {LINK_STAGES.includes(stage) && salesOn ? <PostLinkButton post={p} brands={page.brands}/> : null}
    </>);
}

/** The optional Script boxes, folded. Once somebody has typed in one, the fold is open and cannot be closed over it
 * (the shared More can, so it is not used here). */
function MoreWords({ fields, touched, form }) {
    if (!fields.length) return null;
    const holds = fields.some((field) => field in touched);
    return (<details className="more" open={holds || undefined} style={{ marginTop: 0 }}>
      <summary onClick={holds ? (e) => e.preventDefault() : undefined}><Icon name="chevronRight" size="sm"/>More words (optional)</summary>
      <div className="more-body">{fields.map((field) => <FieldControl key={field} field={field} form={form}/>)}</div>
    </details>);
}

/** The final pack, or why it cannot be shown; nothing before the check, or while the content engine is off. */
function PackOf({ page, form, script }) {
    const { stage, canChange, save, onReload, unsaved } = script;
    if (page.pack && !page.pack.available) return <PackMissing pack={page.pack}/>;
    if (!showsPack(page.pack, stage)) return null;
    return <PackPart page={page} stage={stage} canChange={canChange} save={save} onReload={onReload} unsaved={unsaved} form={form} field={(box) => <FieldControl field={box} form={form}/>}/>;
}

/** Six labelled dots: done, skipped, the current step, later ones. It shows where the post is; it is not a menu. */
function StageLine({ post, people }) {
    const stage = currentStage(post);
    const owner = post.steps.find((s) => s.step === stage)?.owner_id;
    return (<div className="col" style={{ gap: 6 }}>
      <ol className="ig-stages" aria-label="Stages">{stageDots(post).map(({ step, mark }) => (
        <li key={step} className={`ig-stage ${mark}`} aria-current={mark === 'current' ? 'step' : undefined}>
          <span className="ig-dot" aria-hidden="true"/><span>{STEP_LABEL[step]}</span>
          <span className="sr-only">{mark === 'later' ? '' : `: ${mark}`}</span>
        </li>))}</ol>
      <b>{STAGE_LABEL[stage]}{STAGE_ORDER.includes(stage) ? <span className="muted" style={{ fontWeight: 400 }}> · {personName(people, owner)}</span> : null}</b>
    </div>);
}

/** This step: who, due, Done, and Skip under "…"; Send back at Verification; what a finished post still needs. */
function StepNow({ page, stage, canChange, save }) {
    const p = page.post;
    if (stage === 'archived') return <ArchivedLine post={p} canChange={canChange} save={save}/>;
    if (!STAGE_ORDER.includes(stage)) {
        return postedUnchecked(p) ? <div className="callout warn" role="status">Posted without Verification: the check was never marked done.</div> : null;
    }
    const s = p.steps.find((x) => x.step === stage);
    const setStep = stepSaver(p, save);
    const approves = showsWords(page.pack, stage) && stage === 'verification';
    const unread = approves && page.pack.state === 'writing';   // the words to approve are not there yet
    if (!canChange) return <span className="muted small">{personName(page.people, s.owner_id)} · due {fmtDay(s.due_on)}</span>;
    return (<div className="col" style={{ gap: 6 }}>
      <StepWhoWhen step={s} people={page.people} setStep={setStep} busy={!!save.busy} okText="Saved.">
        {s.flag ? <Pill tone={FLAG_TONE[s.flag]}>{FLAG_LABEL[s.flag]}</Pill> : null}
      </StepWhoWhen>
      <div className="row" style={{ gap: 6 }}>
        {closedByGoodToShoot(stage, page.script) ? null : <Button variant="primary" size="sm" icon="check" loading={save.busy === `step:${stage}`} disabled={!!save.busy || unread} title={unread ? 'Flowmerce is still writing the words to check' : undefined}
          onClick={() => setStep(stage, { state: 'done' }, approves ? 'Approved.' : `${STEP_LABEL[stage]} done.`)}>{approves ? 'Approve' : `${STEP_LABEL[stage]} done`}</Button>}
        <Menu trigger={(toggle) => <Button size="sm" variant="ghost" iconOnly icon="more" aria-label={`More for ${STEP_LABEL[stage]}`} disabled={!!save.busy} onClick={toggle}/>}>
          {(close) => (<button type="button" className="menu-item" role="menuitem"
            onClick={() => { close(); setStep(stage, { state: 'skipped' }, `${STEP_LABEL[stage]} skipped.`); }}>Skip this step</button>)}
        </Menu>
      </div>
      {stage === 'verification' ? <SendBack post={p} save={save} noteNeeded/> : null}
    </div>);
}

function ArchivedLine({ post, canChange, save }) {
    const bringBack = archiveSaver(post, save);
    return (<div className="row-wrap" style={{ gap: 8 }}>
      <span className="muted">Archived: kept, out of the calendar.</span>
      {canChange ? <Button size="sm" icon="undo" loading={save.busy === 'archive'} disabled={!!save.busy} onClick={bringBack}>Bring back</Button> : null}
    </div>);
}

/** The brand-rule checks still to read, folded to one line; open by themselves where the post is checked and posted. */
function Checks({ page, canChange, save, open }) {
    const n = page.warnings?.length ?? 0;
    if (!n) return null;
    return (<details className="callout warn ig-checks" open={open}>
      <summary><b>{n === 1 ? '1 check to read' : `${n} checks to read`}</b></summary>
      <div className="col" style={{ gap: 6, marginTop: 6 }}><WarningItems page={page} canChange={canChange} save={save}/></div>
    </details>);
}

/** Longer words shown read only, two lines, with the way to edit them on the full post. */
function Preview({ field, value, onEdit }) {
    return (<Field label={FIELD_LABEL[field]}>
      {field === 'assets' ? <Footage value={value} readOnly onChange={() => {}}/>
        : field === 'story_frames' ? <StoryFrames value={value} readOnly onChange={() => {}}/>
        : field === 'instagram_url' ? <a href={value} target="_blank" rel="noopener noreferrer">{value}</a>
          : <p className="ig-preview">{value}</p>}
      {field === 'instagram_url' ? null : <span><Button size="sm" variant="ghost" icon="edit" onClick={onEdit}>Edit on full post</Button></span>}
    </Field>);
}

/** The whole post: every stage as a folding section (the one asked for open), every step's person and date beside it. */
function FullPost({ page, form, canChange, save, zone, openAt, script, touched }) {
    const p = page.post;
    const inPlan = hiddenBoxes(page.script, script.unsaved);
    const { me } = useApp();
    const salesOn = !(me?.pagesOff ?? []).includes('instagramSales');
    const look = useNewLook();
    // "Edit on full post" lands on the section where that field is written; opened from the title bar it stays at the top.
    useEffect(() => {
        if (openAt !== currentStage(p)) document.getElementById(`ig-section-${openAt}`)?.scrollIntoView({ block: 'start' });
    }, [openAt]); // eslint-disable-line react-hooks/exhaustive-deps -- only when another section is asked for
    const archive = archiveSaver(p, save);
    const drawnApart = [...inPlan, ...packBoxes(page.pack, script.stage)];
    const packHere = (stage) => stage === packSection(script.stage);
    const fields = (<div className="col" style={{ gap: 10 }}>
        <StageLine post={p} people={page.people}/>
        {STAGE_ORDER.map((stage) => (<details key={stage} id={`ig-section-${stage}`} className="card ig-section" open={stage === openAt}>
          <summary>{sectionSummary(stage, p, page.people)}</summary>
          <div className="col" style={{ gap: 10, marginTop: 10 }}>
            {stage === 'script' ? <ScriptPart {...script}/> : null}
            {stage === 'shoot' && hasPicturePrompts(page) ? <PicturePrompts postId={p.id} version={p.version}/> : null}
            {packHere(stage) ? <PackOf page={page} form={form} script={script}/> : null}
            <SectionBoxes stage={stage} page={page} form={form} touched={touched} fields={sectionFields(stage, p).filter((f) => !drawnApart.includes(f))}/>
            {stage === 'verification' ? <span className="muted small">Checked with Done, or sent back with a note, in the steps beside this.</span> : null}
            {stage === 'post' && salesOn ? <PostLinkButton post={p} brands={page.brands}/> : null}
          </div>
        </details>))}
        <Checks page={page} canChange={canChange} save={save} open={false}/>
        {page.history?.length ? <details className="more"><summary>History</summary><History lines={page.history} people={page.people}/></details> : null}
      </div>);
    return (<>
    {hasBriefBox(page) ? <EditBrief page={page} canChange={canChange}/> : null}
    <div className="grid main-side">
      {look ? <div className="ig-full-main">{fields}<div className="ig-phone-col"><PostPreview page={page} draft={asSeen(form.draft, page.script)}/></div></div> : fields}
      <aside className="col" style={{ gap: 12 }}>
        {canChange && p.move_to ? <MoveOffer post={p} zone={zone} save={save}/> : null}
        <Steps page={page} canChange={canChange} save={save} noteNeeded/>
        <span><Button variant="ghost" icon="sheet" onClick={() => window.print()}>Print brief</Button></span>
        {canChange ? <span><Button variant="ghost" icon={p.archived ? 'undo' : 'folder'} loading={save.busy === 'archive'} disabled={!!save.busy} onClick={archive}>{p.archived ? 'Bring back' : 'Archive'}</Button></span> : null}
      </aside>
      {createPortal(<PostBrief page={page} draft={form.draft}/>, document.body)}
    </div>
    </>);
}

/** A section's boxes; at Script the optional ones are folded, the early hashtags among them: the full post has every box. */
function SectionBoxes({ stage, page, form, touched, fields }) {
    const { open } = earlyBoxes(stage, fields, page, touched);
    return (<>
      {open.map((field) => <FieldControl key={field} field={field} form={form}/>)}
      <MoreWords fields={fields.filter((f) => !open.includes(f))} touched={touched} form={form}/>
    </>);
}

/** The post on paper: what the team prints and takes to the shoot (the sheets' day page). Hidden on screen; globals.css
 * prints only this. Words as on screen, typed or saved; fields without words are left out. */
function PostBrief({ page, draft }) {
    const p = page.post;
    const inPlan = planFields(page.script);
    const words = WORDS.filter(([key]) => !inPlan.includes(key) && draft[key]?.trim());
    return (<article className="ig-brief" aria-hidden="true">
      <h1>{draft.title}</h1>
      <p>{fmtDay(draft.publish_day)} · {draft.publish_time} (store&rsquo;s time) · {labelOf(page.lists, 'format', draft.format)} · {labelOf(page.lists, 'purpose', draft.purpose)}</p>
      <ul>{STAGE_ORDER.map((stage) => <li key={stage}>{sectionSummary(stage, p, page.people)}</li>)}</ul>
      {inPlan.length && page.script.plan ? <PlanOnPaper script={page.script}/> : null}
      {words.map(([key, label]) => (<section key={key}><h2>{label}</h2><p>{draft[key]}</p></section>))}
      {draft.story_frames.length && !inPlan.includes('story_frames') ? <FramesOnPaper frames={draft.story_frames}/> : null}
      {draft.products.length ? <section><h2>Products</h2><p>{draft.products.map((x) => x.title).join(' · ')}</p></section> : null}
    </article>);
}

/** A folded section's one line: "Script ✓ · Asha · 12 Dec", "Shoot · due 14 Dec", "Idea · skipped". */
function sectionSummary(stage, post, people) {
    const s = post.steps.find((x) => x.step === stage);
    if (!s) return STEP_LABEL[stage];
    if (s.state === 'skipped') return `${STEP_LABEL[stage]} · skipped`;
    if (s.state === 'done') return `${STEP_LABEL[stage]} ✓ · ${personName(people, s.owner_id)}${s.done_on ? ` · ${fmtDay(s.done_on)}` : ''}`;
    return `${STEP_LABEL[stage]} · ${personName(people, s.owner_id)} · due ${fmtDay(s.due_on)}`;
}

/** One field of the post, from the shared draft. */
function FieldControl({ field, form }) {
    const { page, draft, ro, set } = form;
    const words = WORD_FIELDS[field];
    if (words) {
        return (<Field label={words.label} counter={{ n: draft[field].length, max: words.max }}>
          <textarea className="input ig-words" aria-label={words.label} rows={words.rows} maxLength={words.max} value={draft[field]} readOnly={ro} onChange={(e) => set(field, e.target.value)}/>
        </Field>);
    }
    if (['format', 'purpose', 'pillar', 'place'].includes(field)) {
        return <ListSelect label={FIELD_LABEL[field]} kind={field} lists={page.lists} value={draft[field]} disabled={ro} optional={['pillar', 'place'].includes(field)} onChange={(v) => set(field, v)}/>;
    }
    if (field === 'products') {
        const brand = page.post.brand;
        return (<Products brand={brand} value={draft.products} readOnly={ro} onChange={(v) => set('products', v)}
          more={<BestSellers brand={brand} chosen={draft.products} onAdd={(x) => set('products', [...draft.products, x])}/>}/>);
    }
    if (field === 'assets') return <Footage value={draft.assets} readOnly={ro} onChange={(v) => set('assets', v)}/>;
    if (field === 'story_frames') return <StoryFrames value={draft.story_frames} readOnly={ro} onChange={(v) => set('story_frames', v)}/>;
    if (field === 'ai_media') {
        return (<div className="row-wrap" style={{ gap: 16 }}>
          <label className="row" style={{ gap: 6 }}><input type="checkbox" checked={draft.ai_media} disabled={ro} onChange={(e) => set('ai_media', e.target.checked)}/>AI-made media in this post</label>
          {draft.ai_media ? <label className="row" style={{ gap: 6 }}><input type="checkbox" checked={draft.ai_label_on} disabled={ro} onChange={(e) => set('ai_label_on', e.target.checked)}/>Instagram&rsquo;s AI label is on</label> : null}
        </div>);
    }
    const input = INPUTS[field];
    const box = (<Field label={FIELD_LABEL[field]}>
      <input className="input" aria-label={FIELD_LABEL[field]} {...input} value={draft[field]} readOnly={ro} onChange={(e) => set(field, e.target.value)}/>
    </Field>);
    if (field !== 'publish_time' || !canSuggestTime(page, draft.publish_day)) return box;
    return <>{box}<SuggestTime brand={page.post.brand} day={draft.publish_day} canChange={!ro} onUse={(t) => set('publish_time', t)}/></>;
}

const INPUTS = {
    title: { maxLength: 300 },
    publish_day: { type: 'date' },
    publish_time: { type: 'time' },
    instagram_url: { type: 'url', placeholder: 'https://www.instagram.com/p/…' },
};
