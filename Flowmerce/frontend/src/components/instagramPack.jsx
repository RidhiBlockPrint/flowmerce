'use client';
/*
 * Instagram: a post's final pack (owner, 22 Dec 2026: "Build part C"; docs/plans/instagram-content-engine.md, sections 1, 5
 * and 6), shown on the post's panel while INSTAGRAM_CONTENT_ENGINE is on. It comes with the post's own request.
 *
 *   PostLinks  at Shoot and Editing: one box for the folder with the raw clips, one for the final cut. Saving the final cut
 *              closes the making steps still open and starts the pack; the box says so, and what it costs, before.
 *   PackPart   at Verification and Post: caption, hashtags, alt text and music in the post's own boxes, each with Copy
 *              and what is wrong beside it. Where a person wrote the words, Flowmerce's stand under them with "Use these
 *              words". Then who to mention, the bio link while the one last noted is another (at Post, "Bio changed"
 *              notes it), the Amazon link, and the two ready replies: one with the link for a private message, one without
 *              for a public comment (instagram-content-planner-fixes.md, 3.5). Once posted, only mention, link and replies.
 * Every press sends the version read, so a change someone else made first is refused and the post read again; a press
 * that failed is a toast naming the post, and what was typed stays. Nothing here posts to Instagram: a person copies and
 * pastes. Writing again spends money, so it asks first and says how much.
 */
import { useEffect, useState } from 'react';
import { api } from '../lib/api';
import { amazonChoices, bioLast, bioToChange, captionToPaste, isChecked, packProblems, packStatus, replyToPaste, showsWords } from '../lib/instagramPack';
import { Notice } from './notices';
import { Dialog, useToast } from './overlays';
import { Button, Field, Pill } from './ui';

const WRITING_MS = 15_000;

const pressPack = (page, save, action, body, okText) => save.run(`pack:${action}`, (version) => api.post(`/instagram/posts/${page.post.id}/pack/${action}`, { version, ...body }), okText);

export function CopyButton({ text, label = 'Copy', disabled, primary }) {
    const toast = useToast();
    const copy = async () => {
        try { await navigator.clipboard.writeText(text); toast.ok('Copied.'); }
        catch { toast.error(new Error('This browser did not allow copying: select the words and copy them.')); }
    };
    return <Button size="sm" variant={primary ? 'primary' : 'ghost'} icon="copy" disabled={disabled || !text} onClick={copy}>{label}</Button>;
}

/* ---------- Shoot and Editing: the two links ---------- */
export function PostLinks({ page, canChange, save, waiting }) {
    const box = { page, canChange, save, waiting };
    const { pack } = page;
    const pays = pack.captioned && !pack.words;
    const cost = pays && !pack.cannot_write ? ` Flowmerce then writes the caption and the rest (about $${pack.write_usd.toFixed(2)}, twice that if the first try fails a check).` : '';
    return (<section className="ig-pack" aria-label="Footage and final cut">
      <LinkBox {...box} action="footage" label="Folder with the raw clips" value={pack.footage}/>
      <LinkBox {...box} action="final-cut" label="Final cut" value={pack.final_cut} hint={`Saving it closes Shoot and Editing.${cost}`}/>
      {pays && pack.cannot_write ? <p className="small muted">The final pack cannot be written now: {pack.cannot_write}</p> : null}
    </section>);
}

function LinkBox({ page, canChange, save, waiting, action, label, value, hint }) {
    const [url, setUrl] = useState(value);
    const [stored, setStored] = useState(value);
    if (stored !== value) { setStored(value); setUrl(value); }   // saved by somebody else meanwhile
    if (!canChange) return <Field label={label}>{value ? <SafeLink url={value}/> : <span className="muted small">None yet.</span>}</Field>;
    const send = (e) => { e.preventDefault(); pressPack(page, save, action, { url: url.trim() }, `${label}: saved.`); };
    return (<form onSubmit={send}><Field label={label} hint={hint}>
      <div className="row" style={{ gap: 6 }}>
        <input className="input" style={{ flex: 1, minWidth: 0 }} type="url" maxLength={500} placeholder="https://www.dropbox.com/…" aria-label={label} value={url} onChange={(e) => setUrl(e.target.value)}/>
        <Button size="sm" type="submit" variant={url.trim() && url.trim() !== value ? 'primary' : 'secondary'} loading={save.busy === `pack:${action}`} disabled={!!save.busy || waiting || !url.trim() || url.trim() === value} title={waiting ? 'Save or undo your changes first' : undefined}>Save</Button>
      </div>
    </Field></form>);
}

const SafeLink = ({ url, children }) => (/^https:\/\//.test(url) ? <a href={url} target="_blank" rel="noopener noreferrer" style={{ overflowWrap: 'anywhere' }}>{children ?? url}</a> : <span>{url}</span>);

/* ---------- Verification and Post: the pack ---------- */
export function PackPart({ page, stage, canChange, save, onReload, form, unsaved, field }) {
    const { pack } = page;
    const [dialog, setDialog] = useState('');
    const writing = pack.state === 'writing';
    useEffect(() => {
        if (!writing) return undefined;
        const t = setInterval(onReload, WRITING_MS);
        return () => clearInterval(t);
    }, [writing, onReload]);
    const words = showsWords(pack, stage) && pack.captioned;
    const status = packStatus(pack);
    const waiting = Object.values(pack.boxes).some((b) => unsaved.includes(b));
    const part = { page, pack, stage, canChange, save, waiting, setDialog };
    return (<section className="ig-pack" aria-label="Final pack">
      <div className="row-wrap" style={{ gap: 8 }}>
        <h3 className="card-title">{words ? 'Final pack' : 'Links and reply'}</h3>
        {words ? <Pill tone={status.tone}>{status.word}</Pill> : null}
        <span style={{ flex: 1 }}/>
        {pack.final_cut ? <SafeLink url={pack.final_cut}>Open the final cut</SafeLink> : null}
      </div>
      {words ? <Words {...part} form={form} field={field} writing={writing}/> : null}
      {pack.credit.length ? <div className="row-wrap" style={{ gap: 8 }}><span>Mention {pack.credit.map((h) => `@${h}`).join(', ')}</span><CopyButton text={pack.credit.map((h) => `@${h}`).join(' ')}/></div> : null}
      {bioToChange(pack, stage) ? <BioLink {...part}/> : null}
      {pack.links ? <AmazonLinks {...part}/> : null}
      {dialog === 'write' ? <WriteDialog {...part} onClose={() => setDialog('')}/> : null}
      {dialog === 'amazon' ? <AmazonDialog {...part} onClose={() => setDialog('')}/> : null}
    </section>);
}

export function PackMissing({ pack }) {
    return <Notice tone="warn" title="This post's final pack cannot be shown.">{pack.why}</Notice>;
}

function Words({ page, pack, canChange, save, waiting, setDialog, form, field, writing }) {
    const write = (label, primary) => (<Button size="sm" variant={primary ? 'primary' : 'secondary'} icon="edit" disabled={!!save.busy || waiting}
      title={waiting ? 'Save or undo your changes first' : undefined} onClick={() => setDialog('write')}>{label}</Button>);
    return (<>
      {writing ? <p className="callout info" role="status">Flowmerce is writing the caption and the rest: about a minute. You can close this and come back.</p> : null}
      {pack.error ? (<div className="callout crit" role="alert"><div className="col" style={{ gap: 6 }}>
        <span><b>The final pack was not written.</b> {pack.error}</span>
        {canChange && pack.writes_left ? <span>{write('Try again')}</span> : null}
      </div></div>) : null}
      {canChange && !writing && !pack.error && !pack.words ? <span>{write('Write the final pack', true)}</span> : null}
      {pack.notes.map((n) => <p key={n} className="small muted">{n}</p>)}
      {Object.entries(pack.boxes).map(([name, box]) => (<PackBox key={name} name={name} box={box} pack={pack} form={form} canChange={canChange}>{field(box)}</PackBox>))}
      <div className="row-wrap" style={{ gap: 8 }}>
        <CopyButton primary={page.pack.state !== 'writing'} text={captionToPaste(form.draft)} label="Copy caption and hashtags"/>
        {canChange && pack.words && !writing && !pack.error && pack.writes_left ? write('Change it') : null}
      </div>
    </>);
}

/** One of the post's own boxes: Copy, what is wrong, and Flowmerce's words where the team wrote its own. */
function PackBox({ name, box, pack, form, canChange, children }) {
    const wrong = packProblems(pack, name);
    const theirs = pack.beside.includes(name) && form.draft[box] !== pack.words[name] ? pack.words[name] : '';
    return (<div className="ig-pack-box">
      {children}
      {wrong.length ? <ul className="ig-script-wrong">{wrong.map((p) => <li key={p.text}>{p.text}</li>)}</ul> : null}
      <span><CopyButton text={form.draft[box]}/></span>
      {theirs ? (<details><summary>{form.draft[box] ? 'Flowmerce wrote other words' : 'Flowmerce’s words are not in the box'}</summary>
        <p>{theirs}</p>
        {canChange ? <Button size="sm" onClick={() => form.set(box, theirs)}>Use these words</Button> : null}
      </details>) : null}
    </div>);
}

/* ---------- The bio link, the Amazon link and the ready replies ---------- */
/** The caption says the link is in the bio: change it there by hand, then note it here. */
function BioLink({ page, pack, canChange, save }) {
    const { last, needs, version } = pack.bio;
    const noted = () => pressPack(page, save, 'bio-changed', { version, url: needs }, 'Bio link noted.');
    return (<div className="ig-pack-links">
      <h4>Bio link</h4>
      <p>{bioLast(last)}</p>
      <p>This post needs <SafeLink url={needs}/></p>
      <div className="row-wrap" style={{ gap: 8 }}>
        <CopyButton text={needs} label="Copy bio link"/>
        {canChange ? <Button size="sm" icon="check" loading={save.busy === 'pack:bio-changed'} disabled={!!save.busy} onClick={noted}>Bio changed</Button> : null}
      </div>
    </div>);
}

function AmazonLinks({ page, pack, canChange, setDialog }) {
    const { links } = pack;
    const others = links.products.filter((p) => p.url && p.url !== links.main?.url);
    const story = page.post.format === 'story';
    return (<div className="ig-pack-links">
      <h4>Amazon link</h4>
      {links.main ? <LinkLine {...links.main}/> : null}
      {links.why ? <p className="small muted">{links.why}</p> : null}
      {others.map((p) => <LinkLine key={p.id} {...p}/>)}
      {links.main ? <p className="small muted">{story ? 'Put it on a link sticker.' : 'Put it in the bio, on a Story link sticker, or in a private message. A link in a caption or a public comment cannot be tapped.'} Open it once to see that it shows the right product.</p> : null}
      {canChange ? <span><Button size="sm" variant={links.main ? 'ghost' : 'primary'} icon="edit" onClick={() => setDialog('amazon')}>{links.store_page ? 'Change the Amazon links' : 'Add the Amazon store page'}</Button></span> : null}
      {pack.words?.reply ? (<>
        <h4>Ready reply for a private message</h4>
        <p>{replyToPaste(pack)}</p>
        {packProblems(pack, 'reply').map((p) => <p key={p.text} className="small ig-pack-wrong">{p.text}</p>)}
        <span><CopyButton text={replyToPaste(pack)} label="Copy reply"/></span>
        {pack.public_reply ? (<>
          <h4>Then, for their public comment</h4>
          <p>{pack.public_reply}</p>
          <span><CopyButton text={pack.public_reply} label="Copy comment"/></span>
        </>) : null}
      </>) : null}
    </div>);
}

function LinkLine({ title, url }) {
    return (<div className="row-wrap" style={{ gap: 8 }}>
      <span style={{ flex: '1 1 160px', minWidth: 0 }}>{title}</span>
      <CopyButton text={url} label="Copy link"/><a className="btn ghost sm" href={url} target="_blank" rel="noopener noreferrer" aria-label={`Open ${title} on Amazon`}>Open</a>
    </div>);
}

/* ---------- Dialogs ---------- */
/** Ask before spending: what to change, and what it costs. */
function WriteDialog({ page, pack, save, onClose }) {
    const [ask, setAsk] = useState(pack.error ? (pack.ask ?? '') : '');
    const changing = Boolean(pack.words) && !pack.error;
    if (pack.cannot_write) {
        return <Dialog title="It cannot be written now" sub={page.post.title} onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}><p>{pack.cannot_write}</p></Dialog>;
    }
    const send = async () => { if (await pressPack(page, save, 'write', { version: pack.version, ask }, 'Flowmerce is writing.')) onClose(); };
    const label = changing ? 'What to change' : 'Anything to keep in mind (optional)';
    return (<Dialog title={changing ? 'Change the final pack' : 'Write the final pack'} sub={page.post.title} onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" loading={save.busy === 'pack:write'} disabled={!!save.busy || (changing && !ask.trim())} onClick={send}>{changing ? 'Rewrite it' : 'Write it'}</Button>
      </>}>
      <div className="col" style={{ gap: 10 }}>
        <Field label={label} counter={{ n: ask.length, max: 500 }}>
          <textarea className="input" aria-label={label} rows={3} maxLength={500} value={ask} placeholder="Make the first line shorter" onChange={(e) => setAsk(e.target.value)} data-autofocus/>
        </Field>
        <p className="small muted">{isChecked(page.post) ? 'This post is checked already: the new words stand beside the boxes, and nobody has read them yet.' : 'Words somebody typed stay as they are, and a box somebody emptied stays empty.'} About ${pack.write_usd.toFixed(2)} of Claude, twice that if the first try fails a check. Left for this post: {pack.writes_left}.</p>
      </div>
    </Dialog>);
}

/** Paste the store's Amazon page once, or a product's tagged link; an empty box takes it away. */
function AmazonDialog({ page, pack, save, onClose }) {
    const choices = amazonChoices(pack.links);
    const [key, setKey] = useState('');
    const [url, setUrl] = useState(choices[0].url);
    const now = choices.find((c) => c.key === key);
    const choose = (k) => { setKey(k); setUrl(choices.find((c) => c.key === k).url); };
    const send = async () => { if (await pressPack(page, save, 'amazon-link', { product: key, url: url.trim() }, url.trim() ? 'Amazon link saved.' : 'Amazon link taken away.')) onClose(); };
    return (<Dialog title="Amazon links" sub={page.post.title} onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" loading={save.busy === 'pack:amazon-link'} disabled={!!save.busy || url.trim() === now.url} onClick={send}>{url.trim() || !now.url ? 'Save' : 'Take it away'}</Button>
      </>}>
      <div className="col" style={{ gap: 10 }}>
        <Field label="Which link">
          <select className="input" aria-label="Which link" value={key} onChange={(e) => choose(e.target.value)}>{choices.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select>
        </Field>
        <Field label="Address on Amazon" hint={key ? 'Made in Amazon Attribution: only a tagged link lets Amazon count what a post sold.' : 'Used when a post shows no product, or one Amazon cannot sell now.'}>
          <input className="input" type="url" maxLength={500} aria-label="Address on Amazon" placeholder="https://www.amazon.com/…" value={url} onChange={(e) => setUrl(e.target.value)} data-autofocus/>
        </Field>
        {now.why ? <p className="small muted">{now.why}</p> : null}
      </div>
    </Dialog>);
}
