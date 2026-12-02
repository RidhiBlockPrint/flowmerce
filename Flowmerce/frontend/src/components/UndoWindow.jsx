'use client';
// Undo for the article editor: every change since the article was opened (step by step, not saved yet) and every
// saved version. Anything can be put back whole or one part at a time (a field, or one section of the text).
// Putting back only changes the editor: Save keeps it, and it can itself be undone.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useApi } from '../lib/api';
import { fmtDateTime } from '../lib/format';
import { compareSections, describeChange, putBackSection } from '../lib/sections.mjs';
import { Button, LoadingBlock, Pill } from './ui';
import { Dialog, useToast } from './overlays';
import { Icon } from './Icon';

export const PART_LABELS = {
    title: 'Title', handle: 'URL handle', primary_keyword: 'Primary keyword', meta_title: 'Meta title',
    meta_description: 'Meta description', summary_html: 'Listing summary', tags: 'Tags', author: 'Author',
    image_url: 'Featured picture', image_alt: 'Featured picture alt text', body_html: 'Text',
};
const KEYS = Object.keys(PART_LABELS);
const same = (a, b) => KEYS.every((k) => (a?.[k] ?? '') === (b?.[k] ?? ''));
const MAX_STEPS = 200;
const TYPING_MS = 1500;   // typing in one field within this time is one step

/** Every change to the draft since it was loaded, as steps that can be undone and redone.
 *  resetKey changes when the editor loads text from the server (not after its own save, so a save can be undone too). */
export function useEditHistory(draft, setDraft, resetKey) {
    const h = useRef({ steps: [], at: -1, key: null });
    const [, render] = useState(0);
    const s = h.current;
    if (draft && s.key !== resetKey) {
        s.key = resetKey;
        s.steps = [{ d: draft, time: Date.now(), label: 'When opened' }];
        s.at = 0;
    }
    useEffect(() => {
        const st = h.current;
        if (!draft || st.at < 0)
            return;
        if (same(st.steps[st.at].d, draft)) {
            st.settle = false;
            return;
        }
        const top = st.steps[st.at];
        if (st.settle) {   // the server's copy of what was just saved: the same step, not a new one
            st.settle = false;
            top.d = draft;
            return;
        }
        const changed = KEYS.filter((k) => (top.d[k] ?? '') !== (draft[k] ?? ''));
        st.steps = st.steps.slice(0, st.at + 1);
        const now = Date.now();
        if (st.at > 0 && changed.length === 1 && top.field === changed[0] && now - top.time < TYPING_MS) {
            top.d = draft;
            top.time = now;
            top.label = describeChange(st.steps[st.at - 1].d, draft, PART_LABELS);
        }
        else {
            st.steps.push({ d: draft, time: now, field: changed.length === 1 ? changed[0] : null, label: describeChange(top.d, draft, PART_LABELS) });
            if (st.steps.length > MAX_STEPS)
                st.steps.splice(1, st.steps.length - MAX_STEPS);   // keep "When opened"
            st.at = st.steps.length - 1;
        }
        render((n) => n + 1);
    }, [draft]);
    const go = (i) => {
        const st = h.current;
        if (i < 0 || i >= st.steps.length || i === st.at)
            return;
        st.at = i;
        setDraft(st.steps[i].d);
        render((n) => n + 1);
    };
    return { steps: s.steps, at: s.at, canUndo: s.at > 0, canRedo: s.at >= 0 && s.at < s.steps.length - 1,
        undo: () => go(s.at - 1), redo: () => go(s.at + 1), go, settle: () => { h.current.settle = true; } };
}

const clip = (t, n = 240) => { const x = String(t || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim(); return x.length > n ? x.slice(0, n) + '…' : x || '(empty)'; };
const clock = (t) => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });

/** What differs between an earlier state and the editor now, each with its own Put back. */
function Differences({ from, now, canEdit, onPut }) {
    const fields = KEYS.filter((k) => k !== 'body_html' && (from[k] ?? '') !== (now[k] ?? ''));
    const secs = useMemo(() => compareSections(from.body_html, now.body_html), [from.body_html, now.body_html]);
    if (!fields.length && !secs.length)
        return <div className="callout ok"><Icon name="check"/>Same as the editor now. Nothing to put back.</div>;
    return (<div className="undo-diffs">
      {fields.map((k) => (<div key={k} className="undo-diff">
          <div className="undo-diff-head"><span className="small strong">{PART_LABELS[k]}</span>
            {canEdit ? <Button size="sm" icon="undo" onClick={() => onPut({ [k]: from[k] ?? '' }, PART_LABELS[k])}>Put back</Button> : null}</div>
          {k === 'image_url' ? (<div className="undo-pics">
              {from[k] ? <img src={from[k]} alt=""/> : <span className="muted xs">No picture</span>}<Icon name="arrowRight" size="sm"/>
              {now[k] ? <img src={now[k]} alt=""/> : <span className="muted xs">No picture</span>}</div>)
            : (<><div className="small"><span className="diff-del">{clip(from[k])}</span></div>
              <div className="small"><span className="diff-ins">{clip(now[k])}</span></div></>)}
        </div>))}
      {secs.map((x) => {
          const name = x.key === '' ? 'Opening (before the first heading)' : `Section “${x.heading}”`;
          const what = x.kind === 'removed' ? 'Deleted since then' : x.kind === 'added' ? 'Added since then' : x.pictures && !x.removed.length && !x.added.length ? 'Picture changed' : 'Changed';
          return (<div key={'s' + x.key} className="undo-diff">
            <div className="undo-diff-head"><span className="small strong">{name}</span><Pill tone={x.kind === 'removed' ? 'warn' : x.kind === 'added' ? 'info' : 'neutral'}>{what}</Pill>
              {canEdit ? <Button size="sm" icon={x.kind === 'added' ? 'x' : 'undo'} onClick={() => onPut({ body_html: putBackSection(now.body_html, from.body_html, x.key) }, name)}>{x.kind === 'added' ? 'Take out' : 'Put back'}</Button> : null}</div>
            {x.removed.slice(0, 4).map((b, i) => <div key={'r' + i} className="small diff-del undo-block">{clip(b, 400)}</div>)}
            {x.added.slice(0, 4).map((b, i) => <div key={'a' + i} className="small diff-ins undo-block">{clip(b, 400)}</div>)}
            {x.removed.length + x.added.length > 8 ? <div className="xs muted">and more paragraphs</div> : null}
          </div>);
      })}
    </div>);
}

/** The Undo window: unsaved steps and saved versions down the side, the differences with the editor on the right. */
export function UndoWindow({ article, revisions, draft, history, editable, apply, onClose }) {
    const toast = useToast();
    const older = revisions.filter((r) => r.version !== article.version);
    const [pick, setPick] = useState(() => (history.canUndo ? { kind: 'step', i: history.at - 1 } : older[0] ? { kind: 'rev', id: older[0].id } : null));
    const rev = useApi(pick?.kind === 'rev' ? `/articles/${article.id}/revisions/${pick.id}` : null);
    const from = pick?.kind === 'step' ? history.steps[pick.i]?.d : pick?.kind === 'rev' ? rev.data?.data : null;
    const put = (patch, what) => { apply(patch); toast.ok(`${what} put back in the editor. Save to keep it.`); };
    const whole = () => {
        if (pick.kind === 'step') { history.go(pick.i); toast.ok('The editor is back to that point. Save to keep it.'); return; }
        apply(Object.fromEntries(KEYS.map((k) => [k, from[k] ?? ''])));
        toast.ok(`Version ${rev.data.version} is in the editor. Save to keep it.`);
    };
    const steps = history.steps.map((x, i) => ({ ...x, i })).slice(1).reverse();
    const title = !pick ? 'Nothing to undo yet' : pick.kind === 'step'
        ? (pick.i === 0 ? 'As it was when you opened it' : `After: ${history.steps[pick.i]?.label}`)
        : rev.data ? `Saved version ${rev.data.version}` : 'Saved version';
    return (<Dialog wide title="Undo changes" sub="Put back a whole earlier state, or one part of it. Putting back only changes the editor: Save to keep it, or undo it again." onClose={onClose}
      footer={<>
        {editable ? <><Button icon="undo" disabled={!history.canUndo} onClick={history.undo}>Undo</Button>
          <Button icon="undo" className="undo-redo" disabled={!history.canRedo} onClick={history.redo}>Redo</Button></> : null}
        <Button variant="primary" onClick={onClose} style={{ marginLeft: 'auto' }}>Done</Button>
      </>}>
      <div className="pics">
        <nav className="pics-list" aria-label="Earlier states">
          <div className="label undo-group">Not saved yet</div>
          {steps.length ? steps.map((x) => (<button key={'s' + x.i} type="button" className={`pics-row undo-row${pick?.kind === 'step' && pick.i === x.i ? ' on' : ''}${x.i > history.at ? ' undone' : ''}`}
              onClick={() => setPick({ kind: 'step', i: x.i })}>
              <span className="pics-row-text"><span className="small strong">{x.label}</span>
                <span className="xs muted">{clock(x.time)}{x.i === history.at ? ' · now' : x.i > history.at ? ' · undone' : ''}</span></span>
            </button>)) : <div className="xs muted undo-none">No changes since you opened this article.</div>}
          {steps.length ? (<button type="button" className={`pics-row undo-row${pick?.kind === 'step' && pick.i === 0 ? ' on' : ''}`} onClick={() => setPick({ kind: 'step', i: 0 })}>
              <span className="pics-row-text"><span className="small strong">When you opened it</span><span className="xs muted">{clock(history.steps[0].time)}{history.at === 0 ? ' · now' : ''}</span></span>
            </button>) : null}
          <div className="label undo-group">Saved versions</div>
          {revisions.map((r) => (<button key={r.id} type="button" disabled={r.version === article.version} className={`pics-row undo-row${pick?.kind === 'rev' && pick.id === r.id ? ' on' : ''}`}
              onClick={() => setPick({ kind: 'rev', id: r.id })}>
              <span className="pill outline">v{r.version}</span>
              <span className="pics-row-text"><span className="small strong">{r.note || 'Edited'}</span>
                <span className="xs muted">{r.user_name ?? 'System'} · {fmtDateTime(r.created_at)}{r.version === article.version ? ' · saved now' : ''}</span>
                <span className="row-wrap gap-4">{r.content_hash === article.approved_hash ? <Pill tone="ok">approved</Pill> : null}{r.content_hash === article.live_hash ? <Pill tone="live">live</Pill> : null}</span>
              </span>
            </button>))}
        </nav>
        <section className="pics-detail">
          <div className="undo-detail-head">
            <div className="strong">{title}</div>
            {editable && from && !same(from, draft) ? <Button variant="primary" icon="undo" onClick={whole}>{pick.kind === 'step' ? 'Go back to this point' : 'Put this whole version back'}</Button> : null}
          </div>
          {!pick ? <div className="muted small">Make a change, or save one, and it shows here.</div> : null}
          {pick?.kind === 'rev' && rev.loading ? <LoadingBlock rows={4}/> : null}
          {from ? <Differences from={from} now={draft} canEdit={editable} onPut={put}/> : null}
          {from && !editable ? <div className="muted xs">This article can't be edited now, so nothing can be put back.</div> : null}
        </section>
      </div>
    </Dialog>);
}

/** Ctrl+Z / Ctrl+Y (and Ctrl+Shift+Z) outside the text boxes undo and redo whole steps. Inside a text box the browser's own undo works. */
export function useUndoKeys(history, enabled) {
    const ref = useRef(history);
    ref.current = history;
    useEffect(() => {
        if (!enabled)
            return;
        const onKey = (e) => {
            if (!(e.ctrlKey || e.metaKey) || document.querySelector('.dialog'))
                return;
            const t = e.target;
            if (t instanceof HTMLElement && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)))
                return;
            const k = e.key.toLowerCase();
            if (k === 'z' && !e.shiftKey) { e.preventDefault(); ref.current.undo(); }
            else if (k === 'y' || (k === 'z' && e.shiftKey)) { e.preventDefault(); ref.current.redo(); }
        };
        document.addEventListener('keydown', onKey);
        return () => document.removeEventListener('keydown', onKey);
    }, [enabled]);
}
