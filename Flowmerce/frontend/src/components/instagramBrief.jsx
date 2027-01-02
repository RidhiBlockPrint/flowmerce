'use client';
/*
 * Instagram: the Edit brief box on a Reel (owner, 22 Dec 2026: "a in detailed frame by frame description for editing the
 * reels"; docs/plans/instagram-edit-brief.md). Shown while INSTAGRAM_EDIT_BRIEF is on, at Shoot and Editing and in the
 * full post.
 *   EditBrief   the closed line (whether a brief exists, from the post's own answer) and, once opened, the box.
 *   AskForm     which Dropbox folder, a tick per clip, the length and beat, a note, and the confirmation without which
 *               nothing is sent to Google.
 *   Brief       a finished brief: copy, download, print, what a person must check, the rows; Ask for a change.
 * Opening a post asks for nothing more; opening the box is one request, the clip form one more, and while a brief is being
 * written it looks again every 20 seconds. Asking, changing and trying again cost money: they fail loudly in a toast naming the post, keep what
 * was typed, and carry an id made once per form, so a double click makes one brief. View-only people read, copy and print.
 */
import { useEffect, useRef, useState } from 'react';
import { api, useApi } from '../lib/api';
import { fmtDateTime } from '../lib/format';
import { newId } from '../lib/instagram';
import { LOOK_AGAIN_SECONDS, askBody, briefFileName, briefLine, changeBody, chosenClips, clipsProblem, isOpen, progressText, realSeconds, sizeText } from '../lib/instagramBrief';
import { OnPaper } from './instagramPaper';
import { useToast } from './overlays';
import { Button, ErrorState, Field, LoadingBlock, Pill } from './ui';

export function EditBrief({ page, canChange }) {
    const [open, setOpen] = useState(false);
    const [newest, setNewest] = useState(page.edit_brief);
    const [words, tone] = briefLine(newest);
    return (<section className="ig-eb" aria-label="Edit brief">
      <div className="row-wrap" style={{ gap: 8 }}>
        <b>Edit brief</b><Pill tone={tone}>{words}</Pill>
        <span style={{ marginLeft: 'auto' }}><Button size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Close brief' : 'Open brief'}</Button></span>
      </div>
      {open ? <Box post={page.post} canChange={canChange} onNewest={setNewest}/> : null}
    </section>);
}

function Box({ post, canChange, onNewest }) {
    const q = useApi(`/instagram/posts/${encodeURIComponent(post.id)}/edit-brief`, { remember: false });
    const { data, error, reload } = q;
    const newest = data?.versions[0];
    const writing = isOpen(newest);
    // Words or links saved on the post meanwhile change what is missing: look again, keeping what was typed here.
    const seenVersion = useRef(post.version);
    useEffect(() => {
        if (seenVersion.current === post.version) return;
        seenVersion.current = post.version;
        reload();
    }, [post.version, reload]);
    useEffect(() => { if (data) onNewest(data.versions[0] ?? {}); }, [data, onNewest]);
    useEffect(() => {
        if (!writing) return undefined;
        const timer = setTimeout(reload, LOOK_AGAIN_SECONDS * 1000);
        return () => clearTimeout(timer);
    }, [writing, data, error, reload]);
    if (!data) return error ? <ErrorState error={error} onRetry={reload}/> : <LoadingBlock rows={4}/>;
    const canAsk = canChange && !writing;
    return (<div className="col" style={{ gap: 14 }}>
      {error ? <div className="callout warn" role="status">Could not look again: {error.message}</div> : null}
      {writing ? <Progress version={newest}/> : null}
      {newest?.state === 'failed' ? <Stopped post={post} version={newest} canChange={canChange} onDone={reload}/> : null}
      {data.brief ? <Brief key={data.brief.id} post={post} data={data} canAsk={canAsk} onDone={reload}/> : null}
      {canAsk ? <NewBrief post={post} data={data} onDone={reload}/> : null}
      {!canChange && !data.brief && !writing ? <span className="muted small">No brief has been written for this reel yet.</span> : null}
    </div>);
}

function Progress({ version }) {
    return (<div className="callout info" role="status"><div>
      <b>{progressText(version)}</b>
      <div>Asked by {version.asked_by}, {fmtDateTime(version.asked_at)}. You can close this post: the brief is written without it.</div>
    </div></div>);
}

/** A request that costs money: busy while it runs, a toast naming the post when it fails. True when it was taken. */
function useAsk(post) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const send = async (path, body, done) => {
        setBusy(true);
        try { await api.post(path, body); toast.ok(done); return true; }
        catch (e) { toast.error(new Error(`${post.title}: ${e.message}`)); return false; }
        finally { setBusy(false); }
    };
    return [busy, send];
}

function Stopped({ post, version, canChange, onDone }) {
    const [busy, send] = useAsk(post);
    const again = async () => { if (await send(`/instagram/edit-briefs/${version.id}/again`, {}, 'Trying again.')) onDone(); };
    return (<div className="callout crit" role="alert"><div className="col" style={{ gap: 8 }}>
      <span><b>Version {version.version} stopped.</b> {version.error}</span>
      {canChange ? <span><Button size="sm" icon="refresh" loading={busy} onClick={again}>Try again</Button></span> : null}
    </div></div>);
}

/** The form, or what the post still needs. Folded once a brief exists, so the brief comes first. */
function NewBrief({ post, data, onDone }) {
    const [seen, setSeen] = useState(false); // the folder is listed once somebody unfolds the form, not before
    const form = () => (data.missing.length ? <Missing what={data.missing}/> : <AskForm post={post} data={data} onDone={onDone}/>);
    if (!data.versions.length) return form();
    return (<details className="more" onToggle={(e) => { if (e.currentTarget.open) setSeen(true); }}><summary>Write a new brief from the clips</summary>
      {seen ? <div style={{ marginTop: 10 }}>{form()}</div> : null}</details>);
}

function Missing({ what }) {
    return (<div><p style={{ margin: 0 }}>Before a brief can be written, this post needs:</p>
      <ul className="ig-eb-list">{what.map((x) => <li key={x}>{x}</li>)}</ul></div>);
}

function AskForm({ post, data, onDone }) {
    const { folders, options, limits, usd } = data;
    const [id] = useState(newId);
    const [folder, setFolder] = useState(folders[0].n);
    const [left, setLeft] = useState([]);
    const [seconds, setSeconds] = useState(options.start.seconds);
    const [bpm, setBpm] = useState(options.start.bpm);
    const [note, setNote] = useState('');
    const [confirmed, setConfirmed] = useState(false);
    const [busy, send] = useAsk(post);
    const clips = useApi(`/instagram/posts/${encodeURIComponent(post.id)}/edit-brief/clips?folder=${folder}`, { remember: false });
    // The confirmation is about exactly these clips: another folder or another tick asks for it again.
    const pick = (change) => { change(); setConfirmed(false); };
    const found = clips.loading ? null : clips.data?.clips;
    const chosen = chosenClips(found ?? [], left);
    const problem = clipsProblem(chosen, limits);
    const write = async () => {
        const body = askBody({ id, folder, chosen, confirmed, seconds, bpm, note });
        if (await send(`/instagram/posts/${post.id}/edit-brief`, body, 'The edit brief is being written.')) onDone();
    };
    return (<div className="col" style={{ gap: 12 }}>
      {folders.length > 1 ? (<Field label="Folder with the raw clips">
        <select className="input" aria-label="Folder with the raw clips" value={folder} onChange={(e) => pick(() => { setFolder(Number(e.target.value)); setLeft([]); })}>
          {folders.map((f) => <option key={f.n} value={f.n}>{f.label}</option>)}
        </select></Field>) : null}
      {clips.error ? <ErrorState error={clips.error} onRetry={clips.reload}/> : !found ? <LoadingBlock rows={3}/>
        : <Clips clips={found} left={left} onLeft={(ids) => pick(() => setLeft(ids))} onReload={() => pick(clips.reload)}/>}
      <div className="row-wrap" style={{ gap: 12 }}>
        <Pick label="Length" value={seconds} onChange={setSeconds} choices={lengthsOf(options)} text={(s) => `About ${s} s (${realSeconds(options, s, bpm)} s)`}/>
        <Pick label="Beats a minute" value={bpm} onChange={setBpm} choices={temposOf(options)} text={(b) => String(b)}/>
      </div>
      <Field label="Note for the brief (optional)" counter={{ n: note.length, max: options.note_max }}>
        <textarea className="input" aria-label="Note for the brief" rows={2} maxLength={options.note_max} value={note} onChange={(e) => setNote(e.target.value)}/>
      </Field>
      <label className="ig-eb-confirm"><input type="checkbox" checked={confirmed} disabled={!!problem} onChange={(e) => setConfirmed(e.target.checked)}/>
        <span>Everyone in these clips is an adult who agreed to be filmed, and nothing private is shown.</span></label>
      <span className="small muted">{found && problem ? problem : `The ${chosen.length} ticked clips are sent to Google Gemini, with their sound, and deleted there afterwards. A brief costs at most about $${usd.most.toFixed(2)}.`}</span>
      <span><Button variant="primary" icon="sparkle" loading={busy} disabled={!confirmed || !!problem || !found} onClick={write}>Write edit brief</Button></span>
    </div>);
}

const lengthsOf = (options) => [...new Set(options.lengths.map((x) => x.seconds))];
const temposOf = (options) => [...new Set(options.lengths.map((x) => x.bpm))];

function Pick({ label, value, choices, text, onChange }) {
    return (<Field label={label}><select className="input" aria-label={label} value={value} onChange={(e) => onChange(Number(e.target.value))}>
      {choices.map((c) => <option key={c} value={c}>{text(c)}</option>)}
    </select></Field>);
}

/** The folder's videos, all ticked at first; unticking one leaves it out. */
function Clips({ clips, left, onLeft, onReload }) {
    const flip = (id) => onLeft(left.includes(id) ? left.filter((x) => x !== id) : [...left, id]);
    return (<fieldset className="ig-eb-clips">
      <legend>Clips to use: {clips.length - left.length} of {clips.length}</legend>
      <div className="row" style={{ gap: 6 }}>
        <Button size="sm" variant="ghost" disabled={!left.length} onClick={() => onLeft([])}>Tick all</Button>
        <Button size="sm" variant="ghost" disabled={left.length === clips.length} onClick={() => onLeft(clips.map((c) => c.id))}>Untick all</Button>
        <Button size="sm" variant="ghost" icon="refresh" onClick={onReload}>Load clips again</Button>
      </div>
      <ul>{clips.map((c) => (<li key={c.id}><label>
        <input type="checkbox" checked={!left.includes(c.id)} onChange={() => flip(c.id)}/><span>{c.name}</span><span className="muted small">{sizeText(c.size)}</span>
      </label></li>))}</ul>
    </fieldset>);
}

/** A finished brief. Earlier versions stay readable; only the newest can be changed. */
function Brief({ post, data, canAsk, onDone }) {
    const newest = data.brief;
    const [id, setId] = useState(newest.id);
    const older = useApi(id === newest.id ? null : `/instagram/edit-briefs/${id}`, { remember: false });
    const finished = data.versions.filter((v) => v.state === 'ready');
    const shown = id === newest.id ? newest : older.data?.id === id ? older.data : null;
    return (<div className="col" style={{ gap: 14 }}>
      {data.outdated ? <div className="callout warn" role="status">The post&rsquo;s words changed after this brief was written.{canAsk ? ' Ask for a change below to use the new words.' : ''}</div> : null}
      {finished.length > 1 ? <Pick label="Version" value={finished.find((v) => v.id === id).version} choices={finished.map((v) => v.version)}
        text={(n) => versionText(finished.find((v) => v.version === n))} onChange={(n) => setId(finished.find((v) => v.version === n).id)}/> : null}
      {older.error && !shown ? <ErrorState error={older.error} onRetry={older.reload}/> : !shown ? <LoadingBlock rows={5}/> : (<>
        <Take title={post.title} brief={shown}/>
        <Rows rows={shown.rows}/>
      </>)}
      {canAsk && id === newest.id ? <Change post={post} brief={newest} data={data} onDone={onDone}/> : null}
    </div>);
}

const versionText = (v) => `Version ${v.version}, ${fmtDateTime(v.finished_at)}${v.change ? `: ${v.change}` : ''}`;

/** Copy for Claude, Download and Print; with the day plan on (owner, 29 Dec 2026) first of all Copy for Higgsfield, the
 * same edit as a prompt for its footage editor. Paper shows only the brief: it is drawn into the page body while printing. */
function Take({ title, brief }) {
    const toast = useToast();
    const [printing, setPrinting] = useState(false);
    const copy = async () => {
        try { await navigator.clipboard.writeText(brief.text); toast.ok('Brief copied. Paste it to Claude, with the clips in its folder.'); }
        catch { toast.error(new Error('The browser did not allow copying. Use Download instead.')); }
    };
    const forHiggsfield = async () => {
        try { await navigator.clipboard.writeText(brief.higgsfield); toast.ok('Prompt copied. Paste it into Higgsfield, with the clips and the music.'); }
        // Download saves the editor's brief, which is not the text for Higgsfield.
        catch { toast.error(new Error('The browser did not allow copying. Allow copying for this page, then press Copy for Higgsfield again.')); }
    };
    return (<div className="row-wrap" style={{ gap: 6 }}>
      {brief.higgsfield ? <Button size="sm" variant="primary" icon="copy" onClick={forHiggsfield}>Copy for Higgsfield</Button> : null}
      <Button size="sm" variant={brief.higgsfield ? undefined : 'primary'} icon="copy" onClick={copy}>Copy for Claude</Button>
      <Button size="sm" icon="download" onClick={() => saveText(briefFileName(title, brief.version), brief.text)}>Download</Button>
      <Button size="sm" icon="sheet" onClick={() => setPrinting(true)}>Print</Button>
      {printing ? <OnPaper className="ig-eb-paper" onDone={() => setPrinting(false)}><h1>Edit brief: {title}</h1><Rows rows={brief.rows}/></OnPaper> : null}
    </div>);
}

function saveText(name, text) {
    const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
}

function Rows({ rows }) {
    const { music } = rows;
    return (<div className="ig-eb-rows">
      <p><b>{rows.seconds} seconds</b> ({rows.frames} frames) · {rows.shots.length} shots · {rows.bpm} beats a minute</p>
      <p>{rows.idea}</p>
      {rows.to_check.length ? <section><h3>A person must check</h3><List items={rows.to_check}/></section> : null}
      <section><h3>Shots</h3><Shots shots={rows.shots}/></section>
      <section><h3>Words on screen</h3><RowTable head={['Reel frames', 'Words', 'Place']} rows={rows.words.map((w) => [w.reel, w.lines.join(' / '), w.place])}/><List items={rows.style}/></section>
      <section><h3>Music and beat drops</h3><p>{music.look_for}</p>
        {music.search_words.length ? <p>Search for: {music.search_words.join(', ')}</p> : null}
        <List items={[...music.drops, ...music.notes]}/>
        <RowTable head={['Bar', 'Reel frames', 'Music']} rows={music.bars.map((b) => [b.bar, b.reel, b.music])}/></section>
      <section><h3>Do not use</h3><List items={rows.leave_out.length ? rows.leave_out : ['Nothing marked. Look for faces and papers yourself.']}/></section>
      {rows.spare.length ? <section><h3>Spare shots</h3><List items={rows.spare}/></section> : null}
      <section><h3>Settings</h3><List items={rows.settings}/></section>
      <section><h3>Check before posting</h3><List items={rows.checks}/></section>
    </div>);
}

const List = ({ items }) => <ul className="ig-eb-list">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>;

/** A table on a computer, one card a row where the box is narrow (globals.css, .ig-eb-t). */
function RowTable({ head, rows }) {
    return (<table className="t compact ig-eb-t"><thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((cells, i) => <tr key={i}>{cells.map((c, k) => <td key={head[k]} data-label={head[k]}><div>{c}</div></td>)}</tr>)}</tbody></table>);
}

function Shots({ shots }) {
    return <RowTable head={['Shot', 'Reel frames', 'Time', 'Clip', 'Clip frames', 'What we see']} rows={shots.map((s) => [s.n, s.reel, s.time, s.clip, s.frames, <Seen key="seen" shot={s}/>])}/>;
}

function Seen({ shot }) {
    return (<>{shot.see}{shot.moments.map((m, i) => (<div key={i} className="ig-eb-moment">
      {m.beat ? <b>{m.text}</b> : m.text}{m.drop ? <> <Pill tone="warn">The drop</Pill></> : null}
    </div>))}</>);
}

/** Ask for a change: Claude rewrites from what is known about the clips, so nothing is sent to Google again for watching. */
function Change({ post, brief, data, onDone }) {
    const [id] = useState(newId);
    const [change, setChange] = useState('');
    const [seconds, setSeconds] = useState(0);
    const [busy, send] = useAsk(post);
    if (!brief.rewrites_left) return <span className="muted small">This brief was changed as often as allowed. Write a new one below.</span>;
    const write = async () => {
        if (await send(`/instagram/edit-briefs/${brief.id}/change`, changeBody({ id, change, seconds }), 'The change is being written.')) onDone();
    };
    return (<div className="col" style={{ gap: 10 }}>
      <Field label="Ask for a change" counter={{ n: change.length, max: data.options.note_max }} hint={`${brief.rewrites_left} left. A change costs at most about $${data.usd.rewrite_most.toFixed(2)}.`}>
        <textarea className="input" aria-label="Ask for a change" rows={2} maxLength={data.options.note_max} placeholder="Start with the pink cloth" value={change} onChange={(e) => setChange(e.target.value)}/>
      </Field>
      <div className="row-wrap" style={{ gap: 12, alignItems: 'end' }}>
        <Pick label="Length" value={seconds} onChange={setSeconds} choices={[0, ...lengthsOf(data.options)]} text={(s) => (s ? `About ${s} s` : 'Keep the length')}/>
        <Button loading={busy} disabled={!change.trim() && !seconds && !data.outdated} onClick={write}>Write the change</Button>
      </div>
    </div>);
}
