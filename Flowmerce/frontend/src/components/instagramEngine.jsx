'use client';
/*
 * This week's ideas, on top of Instagram > Content while INSTAGRAM_CONTENT_ENGINE is on (owner, 22 Dec 2026;
 * docs/plans/instagram-content-engine.md, part A). Flowmerce studies US trends once a week and writes the ideas; a
 * person decides on each with one press:
 *   Approve           the idea becomes a post on the day shown, its Idea step done, its reasons in the post's notes,
 *                     and Flowmerce starts writing its script (part B); the scripts waiting for somebody are listed
 *                     on top, each opening its post
 *   Change            its words, format, purpose, who it is for and its date
 *   Add a suggestion  a note the script is written with later; the day the card shows is saved with it
 *   Pass              put away with an optional reason, which the next read is told (Archived ideas brings it back)
 * "Read again" asks first, with what it costs at most. While a read runs the board is asked again every 20 seconds.
 * The data comes with the board's one request (`page` is its ideas column, with `engine` inside); 8 ideas a page.
 * The dialogs belong to the list, not to a card: when new ideas take a card away, what is being typed stays, and
 * saving it brings that idea back.
 * An idea keeps its day while its script can be on time, then moves to the next open day of its format; without one its
 * card says "Too late for this day" and Change takes the place of Approve (instagram-content-planner-fixes.md, 3.2).
 * A read that cannot start, a failed read, a missing SQL file, missing sources and days without an idea are listed under
 * Updates (Notice); a save that failed is a toast naming the idea.
 */
import { useEffect, useState } from 'react';
import { api } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDay } from '../lib/format';
import { ScriptsWaiting } from './instagramScript';
import { ENGINE_ROWS, engineStatus, labelOf, lastPage, planOf } from '../lib/instagram';
import { pageFoot } from './instagramWork';
import { Notice } from './notices';
import { ConfirmDialog, Dialog, useToast } from './overlays';
import { BrandTag, Button, Card, Empty, Field, Pill } from './ui';

const RUNNING_MS = 20_000;

export function WeekIdeas({ page: { engine, lists, today }, reload }) {
    const [page, setPage] = useState(0);
    const [asking, setAsking] = useState(false);
    const [open, setOpen] = useState(null);   // the dialog open on an idea: { kind: change | suggestion | pass, idea }
    const close = () => setOpen(null);
    const done = () => { close(); reload(); };
    const canChange = useChangeable('instagram');
    const running = !!engine.running;
    const scripts = engine.scripts ?? [];
    const watching = running || scripts.some((s) => s.state === 'writing');
    const waiting = !running && !engine.ready && !engine.error ? engine.cannot_read : '';   // why Monday's read does not come
    useEffect(() => {
        if (!watching) return undefined;
        const t = setInterval(reload, RUNNING_MS);
        return () => clearInterval(t);
    }, [watching, reload]);
    if (!engine.available) return <Notice tone="warn" title="This week's ideas are not set up yet.">{engine.why}</Notice>;
    const shown = Math.min(page, lastPage(engine.ideas.length, ENGINE_ROWS));   // the last page empties as ideas are decided
    const ideas = engine.ideas.slice(shown * ENGINE_ROWS, (shown + 1) * ENGINE_ROWS);
    return (<Card className="ig-week" title="This week's ideas" sub={engineStatus(engine)}
      actions={canChange ? <Button icon="refresh" loading={running} onClick={() => setAsking(true)}>{engine.ready || engine.error ? 'Read again' : 'Read now'}</Button> : null}
      foot={pageFoot({ page: shown, total: engine.ideas.length, size: ENGINE_ROWS, onPage: setPage })}>
      {engine.error ? <Notice tone="warn" title={engine.ready ? 'The ideas were not written again.' : "This week's ideas were not written."}>{engine.error} The earlier ideas stay.</Notice> : null}
      {waiting ? <Notice tone="warn" title="This week's ideas are waiting.">{waiting}</Notice> : null}
      {engine.notes.length ? <Notice tone="info" title="About this week's ideas.">{engine.notes.join(' ')}</Notice> : null}
      <ScriptsWaiting scripts={scripts}/>
      {ideas.length ? (<ul className="ig-week-grid">{ideas.map((i) => (
        <WeekIdea key={i.id} idea={i} lists={lists} canChange={canChange} onSaved={reload} onOpen={(kind) => setOpen({ kind, idea: i })}/>))}</ul>)
        : <Empty icon="star" title={running ? 'Reading the web' : 'No ideas waiting'}>{running ? 'The ideas appear here when they are ready.' : waiting ? 'The reason is under Updates.' : 'New ideas come on Monday morning.'}</Empty>}
      {asking ? <ReadAgain engine={engine} onClose={() => setAsking(false)} onStarted={() => { setAsking(false); reload(); }}/> : null}
      {open ? <IdeaDialog open={open} lists={lists} today={today} onClose={close} onSaved={done}/> : null}
    </Card>);
}

function WeekIdea({ idea, lists, canChange, onSaved, onOpen }) {
    const toast = useToast();
    const [saving, setSaving] = useState(false);
    const approved = idea.engine_state === 'approved';
    const tooLate = !!idea.too_late && !approved;
    const approve = async () => {
        setSaving(true);
        try {
            const post = await api.post(`/instagram/ideas/${idea.id}/approve`, { publish_day: idea.proposed_day, version: idea.version });
            const day = fmtDay(post.publish_day);
            if (post.no_script) toast.error(new Error(`In the calendar for ${day}, but its script was not started: ${post.no_script} Open the post to try again.`));
            else toast.ok(`In the calendar for ${day}. Flowmerce is writing its script: about two minutes.`);
            onSaved();
        }
        catch (e) { toast.error(new Error(`${idea.title.slice(0, 60)}: ${e.message}`)); }
        finally { setSaving(false); }
    };
    return (<li className="ig-week-idea">
      <div className="row-wrap" style={{ gap: 6 }}>
        <BrandTag id={idea.brand}/>
        <Pill>{labelOf(lists, 'format', idea.format)}</Pill>
        <Pill tone="info">{labelOf(lists, 'purpose', idea.purpose)}</Pill>
      </div>
      <h3>{idea.title}</h3>
      {idea.description ? <p>{idea.description}</p> : null}
      <dl>
        <Told label="For">{idea.who_for}</Told>
        <Told label="Why now">{idea.why_now} <Sources of={idea.sources} kind="trend"/></Told>
        <Told label="Rests on">{planOf(idea.sources)}</Told>
        <Told label="Our figure">{idea.own_figure}</Told>
        <Told label="Similar brands">{idea.pattern ? <>{idea.pattern} <Sources of={idea.sources} kind="pattern"/></> : 'No brand pattern seen yet.'}</Told>
        <Told label="Ours differs">{idea.difference}</Told>
        <Told label="Products">{(idea.products ?? []).map((p) => p.title).join(' · ')}</Told>
        <Told label="Suggestion">{idea.suggestion}</Told>
      </dl>
      <div className="ig-week-foot">
        <span className="small">Post on <b>{fmtDay(idea.proposed_day)}</b>{tooLate ? <span className="ig-week-late"> Too late for this day: change the date or pass.</span> : null}</span>
        {canChange ? (<div className="row-wrap" style={{ gap: 6 }}>
          {tooLate ? null : <Button size="sm" variant="primary" icon="check" loading={saving} onClick={approve}>{approved ? 'Finish approving' : 'Approve'}</Button>}
          {approved ? null : (<>
            <Button size="sm" variant={tooLate ? 'primary' : undefined} icon="edit" disabled={saving} onClick={() => onOpen('change')}>Change</Button>
            <Button size="sm" variant="ghost" disabled={saving} onClick={() => onOpen('suggestion')}>{idea.suggestion ? 'Edit suggestion' : 'Add a suggestion'}</Button>
            <Button size="sm" variant="ghost" disabled={saving} onClick={() => onOpen('pass')}>Pass</Button>
          </>)}
        </div>) : null}
      </div>
    </li>);
}

/** The dialog a person opened on an idea, with the idea as it was then. */
function IdeaDialog({ open: { kind, idea }, lists, today, onClose, onSaved }) {
    if (kind === 'change') return <ChangeIdea idea={idea} lists={lists} today={today} onClose={onClose} onSaved={onSaved}/>;
    if (kind === 'suggestion') return (<OneBox idea={idea} title="Add a suggestion" label="What the script should keep in mind" field="suggestion" max={1000}
      save={(text) => api.patch(`/instagram/ideas/${idea.id}`, { suggestion: text, proposed_day: idea.proposed_day, version: idea.version })} button="Save" okText="Suggestion saved."
      onClose={onClose} onSaved={onSaved}/>);
    return (<OneBox idea={idea} title="Pass on this idea" label="Why (optional; the next ideas learn from it)" field="pass_reason" max={500}
      save={(text) => api.post(`/instagram/ideas/${idea.id}/pass`, { reason: text, version: idea.version })} button="Pass" okText="Passed. It is under Archived ideas."
      onClose={onClose} onSaved={onSaved}/>);
}

function Told({ label, children }) {
    if (!children) return null;
    return <div><dt>{label}</dt><dd>{children}</dd></div>;
}

/** The pages a claim rests on, each a link named by its site. Only https addresses are ever drawn as links. */
function Sources({ of, kind }) {
    const links = (of ?? []).filter((s) => s.kind === kind && s.url?.startsWith('https://'));
    return links.map((s) => <a key={s.url} className="ig-week-source" href={s.url} title={s.title} target="_blank" rel="noopener noreferrer nofollow">{s.site}</a>);
}

/** Save one idea from a dialog: { saving, send }; a failure names the idea and keeps the dialog open. */
function useIdeaSave(idea, okText, onSaved) {
    const toast = useToast();
    const [saving, setSaving] = useState(false);
    const send = async (call) => {
        setSaving(true);
        try { await call(); toast.ok(okText); onSaved(); }
        catch (e) { toast.error(new Error(`${idea.title.slice(0, 60)}: ${e.message}`)); setSaving(false); }
    };
    return { saving, send };
}

function OneBox({ idea, title, label, field, max, save, button, okText, onClose, onSaved }) {
    const [text, setText] = useState(idea[field] ?? '');
    const { saving, send } = useIdeaSave(idea, okText, onSaved);
    return (<Dialog title={title} sub={idea.title} onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" loading={saving} onClick={() => send(() => save(text))}>{button}</Button>
      </>}>
      <Field label={label} counter={{ n: text.length, max }}><textarea className="input" aria-label={label} rows={3} maxLength={max} value={text} onChange={(e) => setText(e.target.value)} data-autofocus/></Field>
    </Dialog>);
}

/** Change an idea before approving it. Its products are changed on the post, where the product search is. */
function ChangeIdea({ idea, lists, today, onClose, onSaved }) {
    const [draft, setDraft] = useState({ title: idea.title, description: idea.description ?? '', who_for: idea.who_for ?? '',
        format: idea.format, purpose: idea.purpose, proposed_day: idea.proposed_day });
    const set = (k, v) => setDraft((x) => ({ ...x, [k]: v }));
    const { saving, send } = useIdeaSave(idea, 'Idea saved.', onSaved);
    const pick = (label, kind) => (<Field label={label}><select className="input" aria-label={label} value={draft[kind]} onChange={(e) => set(kind, e.target.value)}>
      {(lists?.[kind] ?? []).map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select></Field>);
    return (<Dialog title="Change this idea" onClose={onClose} wide footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={saving} disabled={!draft.title.trim() || !draft.proposed_day}
          onClick={() => send(() => api.patch(`/instagram/ideas/${idea.id}`, { ...draft, version: idea.version }))}>Save</Button>
      </>}>
      <div className="col" style={{ gap: 10 }}>
        <Field label="Idea"><input className="input" aria-label="Idea" maxLength={300} value={draft.title} onChange={(e) => set('title', e.target.value)} data-autofocus/></Field>
        <Field label="What happens"><textarea className="input" aria-label="What happens" rows={4} maxLength={5000} value={draft.description} onChange={(e) => set('description', e.target.value)}/></Field>
        <Field label="Who it is for"><input className="input" aria-label="Who it is for" maxLength={500} value={draft.who_for} onChange={(e) => set('who_for', e.target.value)}/></Field>
        <div className="row-wrap" style={{ gap: 8 }}>{pick('Format', 'format')}{pick('Purpose', 'purpose')}
          <Field label="Post date"><input type="date" className="input" aria-label="Post date" min={today} value={draft.proposed_day} onChange={(e) => set('proposed_day', e.target.value)}/></Field></div>
        <p className="small muted">Products can be changed on the post after you approve.</p>
      </div>
    </Dialog>);
}

/** Ask before spending: what a read costs at most, what the week has used, and what happens to the ideas shown. */
function ReadAgain({ engine, onClose, onStarted }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const { spent_usd: spent, limit_usd: limit, read_usd: cost } = engine.budget;
    const start = async () => {
        setBusy(true);
        try { await api.post('/instagram/content/read-again', {}); toast.ok('Reading. The ideas appear here in about 10 minutes.'); onStarted(); }
        catch (e) { toast.error(e); setBusy(false); }
    };
    if (engine.cannot_read) return (<Dialog title="A read cannot start now" onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}><p>{engine.cannot_read}</p></Dialog>);
    return (<ConfirmDialog title="Read US trends and write new ideas?" confirmLabel="Read now" busy={busy} onConfirm={start} onClose={onClose}>
      <p>This costs up to ${cost.toFixed(2)} of Claude. This week has used ${spent.toFixed(2)} of its ${limit.toFixed(2)}.</p>
      <p>New ideas take the place of the ones nobody has changed. Ideas you changed or commented on stay.</p>
    </ConfirmDialog>);
}
