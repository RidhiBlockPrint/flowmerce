'use client';
/*
 * Where a gift round stands and what to press next (owner, 24 Dec 2026: as little effort as possible, no dates to type).
 * The server (modules/instagram/round_steps.py) sends the six steps, the likeliest next press and what else may have
 * happened, each with what it saves; the server fills in the date on the day of the press. "They posted" asks for the post's link first,
 * "Send the gift" opens the gift form. The last press can be undone while nothing else changed. Saves fail loudly.
 */
import { useState } from 'react';
import { fmtDay } from '../lib/format';
import { fillIn, handleText, printsText, undoOf } from '../lib/instagramCreators';
import { giftParams } from '../lib/instagramGifts';
import { useSearchParams } from '../lib/nav';
import { useCopyText } from './instagramCreators';
import { Button, Field, Pill } from './ui';

export function RoundNow({ page, canChange, save, saving }) {
    const r = page.collab;
    const [, setSp] = useSearchParams();
    const [linkFor, setLinkFor] = useState(null);   // the "They posted" press waiting for its link
    const [undo, setUndo] = useState(null);         // { label, version, body } of the last press
    const send = async (step, more = {}) => {
        const saves = { ...step.saves, ...more };
        if (!(await save('step', saves, { ok: `${handleText(r.handle)}: ${step.label}. Saved.` }))) return;
        setLinkFor(null);
        setUndo({ label: step.label, version: r.version + 1, body: undoOf(r, saves) });
    };
    const press = (step) => {
        if (step.opens === 'gift') setSp(giftParams(window.location.search, r.id));
        else if (step.opens === 'link') setLinkFor(step);
        else send(step);
    };
    const takeBack = async () => { if (await save('step', undo.body, { ok: `${handleText(r.handle)}: “${undo.label}” undone.` })) setUndo(null); };
    const busy = saving === 'step';
    return (<section aria-label="Next step" className="col" style={{ gap: 10 }}>
      <StepLine path={r.steps.path}/>
      <DueNext round={r} today={page.today}/>
      {canChange && linkFor ? <PostLink busy={busy} onSave={(url) => send(linkFor, url ? { posted_url: url } : {})} onBack={() => setLinkFor(null)}/> : null}
      {canChange && !linkFor && r.steps.main ? <Presses page={page} busy={busy} onPress={press}/> : null}
      {canChange && !linkFor && undo?.version === r.version ? (<span className="small">Saved: {undo.label}. <button type="button" className="link-btn" disabled={busy} onClick={takeBack}>Undo</button></span>) : null}
    </section>);
}

/** Six dots with the date Flowmerce filled in under each. It shows where the round is; it is not a menu. */
function StepLine({ path }) {
    return (<ol className="ig-stages ig-round-line" aria-label="Where the round is">{path.map((s) => (
      <li key={s.key} className={`ig-stage ${s.state}`} aria-current={s.state === 'current' ? 'step' : undefined}>
        <span className="ig-dot" aria-hidden="true"/><span>{s.label}</span>
        {s.on ? <span className="muted" style={{ fontWeight: 400 }}>{fmtDay(s.on)}</span> : null}
        <span className="sr-only">{s.state === 'later' ? '' : `: ${s.state}`}</span>
      </li>))}</ol>);
}

function DueNext({ round: r, today }) {
    if (!r.next.length) return null;
    return (<ul className="col small" style={{ margin: 0, paddingLeft: 18, gap: 2 }}>
      {r.next.map((n) => <li key={n.kind}>{n.label} {handleText(r.handle)} · {fmtDay(n.due_on)}{n.due_on < today ? <> <Pill tone="crit">Late</Pill></> : null}</li>)}</ul>);
}

/** The one button for the next step, the message that goes with it, and smaller buttons for what else happened. */
function Presses({ page, busy, onPress }) {
    const r = page.collab;
    const copy = useCopyText();
    const { main, others } = r.steps;
    const template = main.message ? page.templates[main.message] : '';
    const words = () => fillIn(template, { name: r.creator?.display_name, handle: r.handle, product: printsText(r.products), brand: r.brand });
    return (<div className="col" style={{ gap: 8 }}>
      <div className="row-wrap" style={{ gap: 8 }}>
        <Button variant="primary" icon={main.opens === 'gift' ? 'truck' : 'check'} loading={busy} disabled={busy} onClick={() => onPress(main)}>{main.label}</Button>
        {template ? <Button variant="ghost" icon="copy" onClick={() => copy(words())}>Copy the message</Button> : null}
      </div>
      {others.length ? (<div className="row-wrap" style={{ gap: 6 }}><span className="muted small">Or:</span>
        {others.map((s) => <Button key={s.key} size="sm" disabled={busy} onClick={() => onPress(s)}>{s.label}</Button>)}</div>) : null}
    </div>);
}

function PostLink({ busy, onSave, onBack }) {
    const [url, setUrl] = useState('');
    return (<div className="col" style={{ gap: 8 }}>
      <Field label="Paste the link to their post (leave empty for a Story)">
        <input className="input" type="url" aria-label="Link to their post" placeholder="https://www.instagram.com/p/…" value={url} autoFocus onChange={(e) => setUrl(e.target.value)}/></Field>
      <div className="row" style={{ gap: 8 }}>
        <Button variant="primary" icon="check" loading={busy} disabled={busy} onClick={() => onSave(url.trim())}>Save, they posted</Button>
        <Button variant="ghost" disabled={busy} onClick={onBack}>Back</Button>
      </div>
    </div>);
}
