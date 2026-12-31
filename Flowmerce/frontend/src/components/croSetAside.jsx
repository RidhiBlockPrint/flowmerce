'use client';
/* CRO > Action plan: Fixed, Ignore (a reason and a note) and the History (owner, 31 Dec 2026). One set of buttons for the
 * three lists: What to do now, Claude's plan and All actions. Nothing here saves by itself: the tab saves
 * (POST /api/cro/recommendations/status) and says so when it fails; the card and what was typed then stay. */
import { useEffect, useId, useRef, useState } from 'react';
import { historyLine, IGNORE_REASONS, ignoreProblem, NOTE_MAX } from '../lib/cro';
import { Notice } from './notices';
import { Button, Card, Empty, LoadingBlock, Paged } from './ui';

/** A card's buttons. `lead` stands before them and `children` after; `onFixed` / `onIgnore` missing = no such button.
 *  `onIgnore(reason, note)`. `warn` is said in the ignore box. */
export function SetAsideBar({ title, saving, onFixed, onIgnore, warn, lead, children }) {
    const [open, setOpen] = useState(false);
    const again = useRef(null);
    const close = () => { setOpen(false); again.current?.querySelector('[data-ignore]')?.focus(); };
    return (<>
      <div className="dec-foot" ref={again}>
        {lead}
        {onFixed ? <Button size="sm" icon="check" disabled={saving} aria-label={`Fixed: ${title}`} onClick={onFixed}>Fixed</Button> : null}
        {onIgnore ? <Button size="sm" data-ignore="" disabled={saving} aria-expanded={open} aria-label={`Ignore: ${title}`} onClick={() => setOpen(!open)}>Ignore</Button> : null}
        {children}
      </div>
      {open && onIgnore ? <IgnoreForm title={title} saving={saving} warn={warn} onSave={onIgnore} onCancel={close}/> : null}
    </>);
}

function IgnoreForm({ title, saving, warn, onSave, onCancel }) {
    const [reason, setReason] = useState('');
    const [note, setNote] = useState('');
    const [wrong, setWrong] = useState('');
    const id = useId();
    const first = useRef(null);
    useEffect(() => { first.current?.querySelector('button')?.focus(); }, []);
    const save = () => {
        const p = ignoreProblem(reason, note);
        setWrong(p);
        if (!p) onSave(reason, note.trim());
    };
    return (<div className="ign" role="group" aria-label={`Ignore: ${title}`}>
      <b id={`${id}q`}>Why are you ignoring this?</b>
      <div className="ign-why" role="group" aria-labelledby={`${id}q`} ref={first}>
        {IGNORE_REASONS.map((r) => <button key={r.key} type="button" className={`cro-pill${reason === r.key ? ' on' : ''}`} aria-pressed={reason === r.key}
          onClick={() => { setReason(r.key); setWrong(''); }}>{r.label}</button>)}
      </div>
      <input className="input" value={note} maxLength={NOTE_MAX} placeholder="Add a note so the AI learns" aria-label="Note" aria-describedby={`${id}e`}
        onChange={(e) => { setNote(e.target.value); setWrong(''); }}/>
      {reason === 'not_now' ? <p>It comes back after 30 days.</p> : null}
      {warn ? <p>{warn}</p> : null}
      <p id={`${id}e`} className="ign-err" aria-live="polite">{wrong}</p>
      <div className="dec-foot"><Button size="sm" variant="primary" loading={saving} onClick={save}>Save and ignore</Button><Button size="sm" disabled={saving} onClick={onCancel}>Cancel</Button></div>
    </div>);
}

/** What was fixed or ignored, newest first. `onOpen(row)` puts a card back in the plan. */
export function ActionHistory({ rows, loading, error, saving, onOpen }) {
    return (<Card title="History" className="hist-card">
      {error ? <Notice tone="warn" title="The reasons and notes could not be read:">{error.message}</Notice> : null}
      {loading ? <LoadingBlock rows={3}/> : rows.length ? (<Paged rows={rows} size={20}>{(page) => (<ul className="hist">{page.map((r) => (<li key={r.key}>
        <div><b>{r.title}</b><p><span className={`hist-tag ${r.status}`}>{r.status === 'done' ? 'Fixed' : 'Ignored'}</span> {historyLine(r)}</p>{r.note ? <p>“{r.note}”</p> : null}</div>
        {onOpen ? <Button size="sm" disabled={saving === r.key} aria-label={`Open again: ${r.title}`} onClick={() => onOpen(r)}>Open again</Button> : null}
      </li>))}</ul>)}</Paged>) : error ? null : <Empty icon="checkCircle" title="Nothing here yet">Cards you mark Fixed or Ignore move here.</Empty>}
    </Card>);
}
