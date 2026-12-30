'use client';
/*
 * Instagram: a post's script and shot plan (owner, 22 Dec 2026: "Build part B"; docs/plans/instagram-content-engine.md,
 * section 4), shown on the post's panel while INSTAGRAM_CONTENT_ENGINE is on. It comes with the post's own request.
 *
 * With INSTAGRAM_GEMINI_SCRIPT on (owner, 24 Dec 2026; docs/plans/instagram-gemini-script.md) Google Gemini writes it as plain
 * text in the post's own boxes instead (`script.as_text`): only the button and what to check stand here, no plan.
 *
 *   ScriptPart      "Write the script", "Flowmerce is writing" (asked again every 15 seconds; the person can leave),
 *                   Try again, and the plan: Big Idea, theme, opening lines, one line a shot that opens, what to have
 *                   ready. Each shot is changed by hand in RowDialog, or the whole plan by asking ("Change it").
 *                   At Editing the same rows read as a cut list. "Good to shoot" closes Idea and Script.
 *                   When somebody changed the post's boxes while the engine was off, a person says which words count.
 *   ShootView       one shot at a time over the whole screen, for the phone beside the camera.
 *   PlanOnPaper     the plan on the printed brief.
 *   ScriptsWaiting  on Content: the scripts to read, to try again and being written, each opening its post.
 * Every press sends the version read, so a change someone else made first is refused and the post read again; a press
 * that failed is a toast naming the post. A dialog saves on the copy of the plan it was opened with, so it never puts an
 * older plan over somebody's newer one: it says so instead, and what was typed stays there to copy. Writing spends money, so it always asks first and says how much.
 */
import { useEffect, useState } from 'react';
import { api } from '../lib/api';
import { fmtDateTime, fmtDay } from '../lib/format';
import { SCRIPT_STATE, addRow, changeRow, earlierText, emptyRow, moveRow, planSize, planStatus, problemsOf, removeRow, rowLines, rowTitle, secondsOf, withSeconds } from '../lib/instagramScript';
import { useSearchParams } from '../lib/nav';
import { Products } from './instagramPost';
import { Notice } from './notices';
import { Dialog } from './overlays';
import { BrandTag, Button, Field, Menu, Pill } from './ui';

const WRITING_MS = 15_000;
/** A box as tall as its words need, two to eight lines, so a long shot is read without scrolling inside it. */
const rowsFor = (words) => Math.min(8, 2 + Math.floor(words.length / 60));
/** Where a post without a plan still offers one; later its words are already filmed. */
const WRITE_STAGES = ['idea', 'script'];

export function ScriptPart({ page, canChange, save, stage, onReload, unsaved }) {
    const [open, setOpen] = useState(null);   // { kind: write | row | about | earlier | shoot, ... }
    const [lastRead, setLastRead] = useState(page.script);
    if (page.script?.available && page.script !== lastRead) setLastRead(page.script);
    // A re-read that failed must not close a dialog somebody is typing in: it goes on with the script read before.
    const script = open && page.script?.available === false ? lastRead : page.script;
    const writing = script?.state === 'writing';
    useEffect(() => {
        if (!writing) return undefined;
        const t = setInterval(onReload, WRITING_MS);
        return () => clearInterval(t);
    }, [writing, onReload]);
    if (!script) return null;   // the content engine is switched off
    if (!script.available) return <Notice tone="warn" title="This post's script cannot be shown.">{script.why}</Notice>;
    const press = (action, body, okText) => save.run(`script:${action}`,
        () => api.post(`/instagram/posts/${page.post.id}/script/${action}`, { version: script.version, ...body }), okText);
    const close = () => setOpen(null);
    const part = { page, script, stage, canChange, save, press, setOpen, waiting: script.boxes.some((b) => unsaved.includes(b)) };
    return (<section className="ig-script" aria-label="Script and shot plan">
      {writing ? <p className="callout info" role="status">Flowmerce is writing the script: about two minutes. You can close this and come back.</p> : <PlanOrOffer {...part}/>}
      {open?.kind === 'write' ? <WriteDialog {...part} onClose={close}/> : null}
      {open?.kind === 'row' ? <RowDialog {...part} at={open.at} onClose={close}/> : null}
      {open?.kind === 'about' ? <AboutDialog {...part} onClose={close}/> : null}
      {open?.kind === 'earlier' ? <EarlierDialog {...part} onClose={close}/> : null}
      {open?.kind === 'shoot' && script.plan ? <ShootView script={script} title={page.post.title} onClose={close}/> : null}
    </section>);
}

function PlanOrOffer(part) {
    const { script, stage, canChange, setOpen } = part;
    const mayWrite = canChange && !script.plan && (WRITE_STAGES.includes(stage) || script.form.row_name === 'Frame' || script.state === 'failed');
    return (<>
      {script.error ? (<div className="callout crit" role="alert"><div className="col" style={{ gap: 6 }}>
        <span><b>The script was not written.</b> {script.error}</span>
        {canChange ? <span><WriteButton {...part} label="Try again"/></span> : null}
      </div></div>) : null}
      {script.plan ? <Plan {...part}/> : mayWrite && !script.error ? <WriteOffer {...part}/> : null}
      {script.as_text && !script.plan ? script.notes.map((n) => <p key={n} className="callout warn small">{n}</p>) : null}
      {!script.plan && script.earlier.length ? <span><Button size="sm" variant="ghost" onClick={() => setOpen({ kind: 'earlier' })}>Earlier versions</Button></span> : null}
    </>);
}

/** The offer to write. A Gemini script already in the boxes is changed by asking, or simply by typing in them. */
function WriteOffer(part) {
    const { script } = part;
    const written = script.as_text && script.next_is_rewrite;
    const what = script.as_text ? 'Script, camera angles, voice and on-screen words, shot by shot, from the idea, notes and products.'
        : 'Flowmerce writes it from the post’s idea, notes and products.';
    return (<div className="row-wrap" style={{ gap: 8 }}>
      <WriteButton {...part} label={written ? 'Ask for a change' : 'Write the script'} primary={!written}/>
      <span className="muted small">{written ? 'Or change the words in the boxes yourself.' : what}</span>
    </div>);
}

function WriteButton({ label, primary, waiting, save, setOpen }) {
    return (<Button size="sm" variant={primary ? 'primary' : 'secondary'} icon="edit" disabled={!!save.busy || waiting}
      title={waiting ? 'Save or undo your changes first' : undefined} onClick={() => setOpen({ kind: 'write' })}>{label}</Button>);
}

/* ---------- The plan ---------- */
function Plan(part) {
    const { script, stage, canChange, save, press } = part;
    if (script.boxes_are === 'changed') return <WhichWords {...part}/>;
    const { plan, form } = script;
    const status = planStatus(script);
    const cut = stage === 'editing';
    const filming = stage === 'shoot';   // at the shoot the buttons stand on top, in reach on a phone
    return (<>
      <div className="row-wrap" style={{ gap: 8 }}>
        <h3 className="card-title">{cut ? 'Cut list' : 'Shot plan'}</h3>
        <Pill tone={status.tone}>{status.word}</Pill>
        <span className="muted small" style={{ flex: 1 }}>{planSize(form, plan)}</span>
        <PlanMenu {...part}/>
      </div>
      {script.boxes_are === 'behind' ? (<div className="callout warn" role="status"><div className="col" style={{ gap: 6 }}>
        <span>The post&rsquo;s boxes do not hold these words yet.</span>
        {canChange ? <span><Button size="sm" loading={save.busy === 'script:use-plan'} disabled={!!save.busy} onClick={() => press('use-plan', {}, 'The words are in the post.')}>Use the shot plan&rsquo;s words</Button></span> : null}
      </div></div>) : null}
      <Problems list={problemsOf(script, null)}/>
      {script.notes.map((n) => <p key={n} className="small muted">{n}</p>)}
      <div className="ig-script-idea"><b>{plan.big_idea}</b>{plan.theme ? <span className="muted">{plan.theme}</span> : null}</div>
      {filming ? <PlanActions {...part}/> : null}
      {plan.openings.length ? <Openings {...part}/> : null}
      <Rows {...part} cut={cut}/>
      <Before form={form} plan={plan}/>
      {filming ? null : <PlanActions {...part}/>}
    </>);
}

function PlanActions(part) {
    const { script, stage, canChange, save, press, setOpen } = part;
    return (<div className="row-wrap" style={{ gap: 8 }}>
      {canChange && !script.good_at ? <Button variant="primary" size="sm" icon="check" loading={save.busy === 'script:good'} disabled={!!save.busy}
        onClick={() => press('good', {}, 'Good to shoot.')}>Good to shoot</Button> : null}
      <Button size="sm" variant={script.good_at && stage === 'shoot' ? 'primary' : 'secondary'} onClick={() => setOpen({ kind: 'shoot' })}>Shoot view</Button>
      {canChange && script.rewrites_left ? <WriteButton {...part} label="Change it"/> : null}
    </div>);
}

function PlanMenu({ script, canChange, save, press, setOpen }) {
    if (!canChange && !script.earlier.length) return null;
    return (<Menu trigger={(toggle) => <Button size="sm" variant="ghost" iconOnly icon="more" aria-label="More for the shot plan" disabled={!!save.busy} onClick={toggle}/>}>
      {(close) => (<>
        {canChange ? <button type="button" className="menu-item" role="menuitem" onClick={() => { close(); setOpen({ kind: 'about' }); }}>Edit idea, theme and what to have ready</button> : null}
        {script.earlier.length ? <button type="button" className="menu-item" role="menuitem" onClick={() => { close(); setOpen({ kind: 'earlier' }); }}>Earlier versions</button> : null}
        {canChange ? <button type="button" className="menu-item" role="menuitem"
          onClick={() => { close(); press('put-away', {}, 'Put away. The words stay in the post for you to edit.'); }}>Write by hand instead</button> : null}
      </>)}
    </Menu>);
}

/** Somebody changed the post's boxes while the engine was off: a person says which words count. */
function WhichWords(part) {
    const { script, canChange, save, press } = part;
    return (<div className="callout warn" role="status"><div className="col" style={{ gap: 8 }}>
      <span><b>These words were changed by hand after the shot plan was written.</b> The post&rsquo;s boxes count until you choose.</span>
      {canChange ? (<div className="row-wrap" style={{ gap: 6 }}>
        {script.rewrites_left ? <WriteButton {...part} label="Rebuild the shot plan from these words"/> : null}
        <Button size="sm" loading={save.busy === 'script:use-plan'} disabled={!!save.busy} onClick={() => press('use-plan', {}, 'The shot plan counts again. The other words are under Earlier versions.')}>Use the shot plan&rsquo;s words</Button>
        <Button size="sm" variant="ghost" loading={save.busy === 'script:put-away'} disabled={!!save.busy} onClick={() => press('put-away', {}, 'The post’s own words count.')}>Keep these words</Button>
      </div>) : null}
    </div></div>);
}

function Problems({ list }) {
    if (!list.length) return null;
    return <ul className="ig-script-wrong">{list.map((p) => <li key={p.text}>{p.text}</li>)}</ul>;
}

/** A Reel's three opening lines; choosing one saves it. */
function Openings({ script, canChange, save, press }) {
    const { plan } = script;
    const choose = (opening) => press('save', { plan: { ...plan, opening } }, 'Opening line chosen.');
    return (<fieldset className="ig-script-openings"><legend>Opening line</legend>
      {plan.openings.map((line, i) => (<label key={i}><input type="radio" name="ig-opening" checked={plan.opening === i} disabled={!canChange || !!save.busy} onChange={() => choose(i)}/><span>{line}</span></label>))}
    </fieldset>);
}

function Rows({ script, canChange, save, setOpen, cut }) {
    const { plan, form } = script;
    return (<ol className="ig-script-rows">{plan.rows.map((row, i) => {
        const wrong = problemsOf(script, i);
        return (<li key={i}><details open={wrong.length > 0}>
          <summary><span className="ig-script-n">{rowTitle(form, row, i)}</span><span>{row.action || row.words}</span></summary>
          <Problems list={wrong}/>
          <dl>{rowLines(form, row, cut).map(([label, words]) => <div key={label}><dt>{label}</dt><dd>{words}</dd></div>)}</dl>
          {canChange ? <Button size="sm" variant="ghost" icon="edit" disabled={!!save.busy} onClick={() => setOpen({ kind: 'row', at: i })}>Edit {form.row_name.toLowerCase()}</Button> : null}
        </details></li>);
    })}</ol>);
}

function Before({ form, plan }) {
    const lines = form.before.filter((f) => plan.before[f.key]);
    if (!lines.length) return null;
    return (<details className="ig-script-before"><summary>Have ready before the shoot</summary>
      <dl>{lines.map((f) => <div key={f.key}><dt>{f.label}</dt><dd>{plan.before[f.key]}</dd></div>)}</dl>
    </details>);
}

/* ---------- Writing and changing ---------- */
/** Ask before spending: what to change or keep in mind, what it costs, and what happens to words already there. */
function WriteDialog({ page, script, save, press, onClose }) {
    const [ask, setAsk] = useState(script.error ? (script.ask ?? '') : '');
    const changing = (script.counts || (script.as_text && script.next_is_rewrite)) && !script.error;
    const rebuild = script.typed.length > 0;
    const again = script.next_is_rewrite;
    if (script.cannot_write || (again && !script.rewrites_left)) {
        return (<Dialog title="It cannot be written now" sub={page.post.title} onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
          <p>{script.cannot_write || 'Flowmerce already rewrote this post twice. Change the shots by hand, or bring back an earlier version.'}</p>
        </Dialog>);
    }
    const send = async () => { if (await press('write', { ask, use_my_words: rebuild }, 'Flowmerce is writing.')) onClose(); };
    return (<Dialog title={changing ? (script.as_text ? 'Change the script' : 'Change the shot plan') : 'Write the script'} sub={page.post.title} onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" loading={save.busy === 'script:write'} disabled={!!save.busy || (changing && !ask.trim())} onClick={send}>{changing ? 'Rewrite it' : 'Write it'}</Button>
      </>}>
      <div className="col" style={{ gap: 10 }}>
        <Field label={changing ? 'What to change' : 'Anything to keep in mind (optional)'} counter={{ n: ask.length, max: 500 }}>
          <textarea className="input" aria-label={changing ? 'What to change' : 'Anything to keep in mind'} rows={3} maxLength={500} value={ask} placeholder="Make it 15 seconds" onChange={(e) => setAsk(e.target.value)} data-autofocus/>
        </Field>
        {rebuild ? <p>{script.as_text ? 'The words now in the boxes are rewritten, and kept under Earlier versions.' : 'Somebody already wrote words for this post. Flowmerce builds the shot plan from them and keeps them under Earlier versions.'}</p> : null}
        <p className="small muted">{script.as_text ? `At most $${script.write_usd.toFixed(2)} of Google Gemini` : `About $${script.write_usd.toFixed(2)} of Claude`}, twice that if the first try fails a check.{again ? ` Rewrites left for this post: ${script.rewrites_left}.` : ''}</p>
      </div>
    </Dialog>);
}

/** The plan as it was when a dialog opened, and whether somebody changed it since: then the dialog cannot save. */
function useOpened(script) {
    const [opened] = useState(script);
    return { opened, outdated: opened.version !== script.version };
}
function OutdatedNote() {
    return (<p className="callout warn" role="alert">The shot plan changed while this was open, so it cannot be saved here. Copy the words you want to keep, close this and open it again.</p>);
}

/** One shot, changed by hand. Its seconds are a length: the shots after it move along. Moving it or adding one after it
 * keeps what was typed in it. */
function RowDialog({ page, script, save, press, at, onClose }) {
    const { opened, outdated } = useOpened(script);
    const { form } = opened;
    const [plan, setPlan] = useState(opened.plan);
    const [adding, setAdding] = useState(false);
    const [row, setRow] = useState(plan.rows[at]);
    const [seconds, setSeconds] = useState(String(secondsOf(plan.rows[at])));
    const name = form.row_name.toLowerCase();
    const store = async (next, okText) => { if (await press('save', { plan: next, version: opened.version }, okText)) onClose(); };
    const changed = form.timed ? withSeconds(row, Number(seconds)) : row;
    const badSeconds = form.timed && !(Number.isInteger(Number(seconds)) && Number(seconds) >= 1 && Number(seconds) <= 60);
    const edited = changeRow(plan, at, changed);
    const startNew = () => { const blank = emptyRow(form); setPlan(edited); setAdding(true); setRow(blank); setSeconds(String(secondsOf(blank))); };
    const busy = !!save.busy || outdated;
    const stuck = busy || badSeconds;
    return (<Dialog wide title={adding ? `New ${name} after ${form.row_name} ${at + 1}` : rowTitle(form, plan.rows[at], at)} onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={save.busy === 'script:save'} disabled={stuck} onClick={() => store(adding ? addRow(plan, at, changed) : edited, 'Shot plan saved.')}>Save</Button>
      </>}>
      <div className="col" style={{ gap: 10 }}>
        {outdated ? <OutdatedNote/> : null}
        {adding ? null : (<div className="row-wrap" style={{ gap: 6 }}>
          <Button size="sm" variant="ghost" disabled={stuck || at === 0} onClick={() => store(moveRow(edited, at, -1), 'Moved up.')}>Move up</Button>
          <Button size="sm" variant="ghost" disabled={stuck || at === plan.rows.length - 1} onClick={() => store(moveRow(edited, at, 1), 'Moved down.')}>Move down</Button>
          <Button size="sm" variant="ghost" icon="plus" disabled={stuck || plan.rows.length >= form.rows_at_most} onClick={startNew}>Add a {name} after it</Button>
          <Button size="sm" variant="ghost" disabled={busy || plan.rows.length === 1} onClick={() => store(removeRow(plan, at), 'Removed.')}>Remove</Button>
        </div>)}
        {form.timed ? <Field label="How many seconds"><input className="input" type="number" min={1} max={60} step={1} aria-label="How many seconds" value={seconds} onChange={(e) => setSeconds(e.target.value)}/></Field> : null}
        {form.fields.map((f) => (<Field key={f.key} label={f.label} counter={{ n: row[f.key].length, max: f.limit }}>
          <textarea className="input" aria-label={f.label} rows={rowsFor(row[f.key])} maxLength={f.limit} value={row[f.key]} onChange={(e) => setRow({ ...row, [f.key]: e.target.value })}/>
        </Field>))}
        <Products brand={page.post.brand} label={`Products in this ${name}`} value={row.products} onChange={(products) => setRow({ ...row, products })}/>
      </div>
    </Dialog>);
}

/** The Big Idea, theme, opening lines and what to have ready. */
function AboutDialog({ script, save, press, onClose }) {
    const { opened, outdated } = useOpened(script);
    const { plan, form } = opened;
    const [draft, setDraft] = useState({ big_idea: plan.big_idea, theme: plan.theme, openings: plan.openings, before: plan.before });
    const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }));
    const send = async () => { if (await press('save', { plan: { ...plan, ...draft }, version: opened.version }, 'Shot plan saved.')) onClose(); };
    const box = (label, max, value, change) => (<Field key={label} label={label} counter={{ n: value.length, max }}>
      <textarea className="input" aria-label={label} rows={rowsFor(value)} maxLength={max} value={value} onChange={(e) => change(e.target.value)}/></Field>);
    return (<Dialog wide title="Idea, theme and what to have ready" onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={save.busy === 'script:save'} disabled={!!save.busy || outdated} onClick={send}>Save</Button>
      </>}>
      <div className="col" style={{ gap: 10 }}>
        {outdated ? <OutdatedNote/> : null}
        {box('Big Idea', 600, draft.big_idea, (v) => set('big_idea', v))}
        {box('Theme', 800, draft.theme, (v) => set('theme', v))}
        {draft.openings.map((line, i) => box(`Opening line ${i + 1}`, 200, line, (v) => set('openings', draft.openings.map((o, j) => (j === i ? v : o)))))}
        {form.before.map((f) => box(f.label, f.limit, draft.before[f.key] ?? '', (v) => set('before', { ...draft.before, [f.key]: v })))}
      </div>
    </Dialog>);
}

/** The versions before this one: a plan can come back, words written by hand can be read and copied. */
function EarlierDialog({ script, canChange, save, press, onClose }) {
    const back = async (at) => { if (await press('bring-back', { at }, 'That version is back. The one before it is kept.')) onClose(); };
    return (<Dialog wide title="Earlier versions" onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
      <ul className="ig-script-earlier">{script.earlier.map((e, i) => (<li key={i}>
        <span className="muted small">{fmtDateTime(e.at)}</span>
        <details><summary>{earlierText(e, script.form)}</summary>
          {e.plan ? <ol>{e.plan.rows.map((r, j) => <li key={j}>{[r.action, r.voice, r.words].filter(Boolean).join(' · ')}</li>)}</ol>
            : Object.entries(e.words).map(([box, words]) => <p key={box}>{typeof words === 'string' ? words : words.map((f) => f.text).join('\n')}</p>)}
        </details>
        {canChange && e.plan ? <span><Button size="sm" loading={save.busy === 'script:bring-back'} disabled={!!save.busy} onClick={() => back(e.at)}>Bring back</Button></span> : null}
      </li>))}</ul>
    </Dialog>);
}

/* ---------- Where the plan is used ---------- */
/** One shot at a time, for the phone beside the camera: first what to have ready, then the shots in order. */
function ShootView({ script, title, onClose }) {
    const { plan, form } = script;
    const ready = form.before.filter((f) => plan.before[f.key]);
    const [at, setAt] = useState(ready.length ? -1 : 0);
    const row = plan.rows[at];
    const lines = row ? rowLines(form, row) : ready.map((f) => [f.label, plan.before[f.key]]);
    return (<Dialog wide title={row ? rowTitle(form, row, at) : 'Have ready'} sub={title} onClose={onClose} footer={(<div className="ig-shoot-nav">
        <Button disabled={at <= (ready.length ? -1 : 0)} icon="chevronLeft" onClick={() => setAt(at - 1)}>Back</Button>
        <span className="muted small">{row ? `${at + 1} of ${plan.rows.length}` : ''}</span>
        <Button variant="primary" disabled={at === plan.rows.length - 1} onClick={() => setAt(at + 1)}>Next</Button>
      </div>)}>
      <div className="ig-shoot">
        {row ? <p className="ig-shoot-action">{row.action || row.words}</p> : null}
        <dl>{lines.map(([label, words]) => <div key={label}><dt>{label}</dt><dd>{words}</dd></div>)}</dl>
      </div>
    </Dialog>);
}

/** The plan on the printed brief, in place of the boxes it fills. */
export function PlanOnPaper({ script: { plan, form } }) {
    const ready = form.before.filter((f) => plan.before[f.key]);
    const opening = plan.openings[plan.opening];
    return (<>
      <section><h2>Big Idea</h2><p>{plan.big_idea}</p><p>{plan.theme}</p>{opening ? <p>Opening line: {opening}</p> : null}</section>
      {ready.length ? <section><h2>Have ready</h2><ul>{ready.map((f) => <li key={f.key}>{f.label}: {plan.before[f.key]}</li>)}</ul></section> : null}
      {plan.rows.map((row, i) => (<section key={i}><h2>{rowTitle(form, row, i)}</h2><p>{row.action}</p>
        <ul>{rowLines(form, row).map(([label, words]) => <li key={label}>{label}: {words}</li>)}</ul></section>))}
    </>);
}

/** Content: the scripts that wait for somebody, each opening its post. */
export function ScriptsWaiting({ scripts }) {
    const [, setSp] = useSearchParams();
    if (!scripts.length) return null;
    const open = (id) => { const next = new URLSearchParams(window.location.search); next.set('post', id); setSp(next); };
    return (<ul className="ig-scripts" aria-label="Scripts">{scripts.map((s) => {
        const [word, tone] = SCRIPT_STATE[s.state];
        return (<li key={s.post_id}><button type="button" onClick={() => open(s.post_id)} title="Open the post">
          <span className="row-wrap" style={{ gap: 6 }}><Pill tone={tone}>{word}</Pill><BrandTag id={s.brand}/><span className="muted small">posts {fmtDay(s.publish_day)}</span></span>
          <b>{s.title}</b>
        </button></li>);
    })}</ul>);
}
