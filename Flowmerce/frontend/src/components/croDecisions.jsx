'use client';
/* CRO > Action plan > "What to do now" (owner, 18 Dec 2026; docs/plans/cro-decisions.md): the decisions Flowmerce makes
 * from the store's own figures, the gaps found by looking at other stores, and the payment alerts (red, first), each with why, who does it and a message
 * ready to send. The server writes every word (GET /api/cro/decisions, modules/cro/decisions.py, store_gaps.py and payment_alert.py) and
 * the answer comes with the Action plan's own request. The first few stand open, the rest behind "Show more". Nothing
 * here changes the store. Switched off (CRO_DECISIONS) it shows nothing; a failed read is a notice and the rest of the
 * page stays; a source that could not be read is named, so an empty list never hides it. "Fixed" (only on a gap the team
 * looks at, `seen`) saves the recommendation status the plan already has; if that fails it says so and the card stays. */
import { useRef, useState } from 'react';
import { api, qs } from '../lib/api';
import { afterFirst, copyLabel, DECISIONS_OPEN, decisionsLine, firstSentence, openAgain, withFixed } from '../lib/cro';
import { fmtDay } from '../lib/format';
import { InfoMark } from './croOverview';
import { Notice } from './notices';
import { useToast } from './overlays';
import { Button, Card, Pill } from './ui';

const ABOUT = 'Flowmerce does not change the store. A card with a Fixed button is checked by the team: press it when the change is live. The others go away by themselves: a code within about 3 hours, the homepage and the chat after the next weekly read (or about 15 minutes after "Check again now" on Homepage ideas), heavy product pages within a week.';

export function Decisions({ q, brand, canChange }) {
    const toast = useToast();
    const [all, setAll] = useState(false);
    const [saving, setSaving] = useState(null);
    const box = useRef(null);
    if (q.error) return <Notice tone="warn" title="What to do now could not be read:">{q.error.message}</Notice>;
    if (!q.data?.on) return null;
    const d = q.data;
    const fixed = d.fixed ?? [];   // an answer remembered from before an update has no such list
    const shown = all ? d.decisions : d.decisions.slice(0, DECISIONS_OPEN);
    const more = d.decisions.length - DECISIONS_OPEN;
    const copy = async (x) => {
        try { await navigator.clipboard.writeText(x.message); toast.ok('Message copied. Paste it in WhatsApp or email.'); }
        catch { toast.error(new Error('The browser did not allow copying. Open "How to do it" and send the steps yourself.')); }
    };
    const save = async (x, done) => {
        setSaving(x.key);
        try {
            await api.post(`/cro/recommendations/status${qs({ brand })}`, { key: x.key, status: done ? 'done' : 'open' });
            q.setData((now) => (done ? withFixed(now, x.key) : openAgain(now, x.key)));
            if (q.loading) q.reload();   // an answer already on its way may hold the old status: ask again instead
            box.current?.focus({ preventScroll: true });   // the pressed button is gone; keep the keyboard here
            toast.ok(done ? 'Marked as fixed. You can open it again at the end of this list.' : 'Opened again.');
        } catch (e) { toast.error(e); }
        finally { setSaving(null); }
    };
    return (<Card className="dec-card" title={<>What to do now {d.decisions.length ? <InfoMark text={ABOUT}/> : null}</>} sub={decisionsLine(d)}><div ref={box} tabIndex={-1} className="dec-box">
      {shown.length ? (<ol className="dec-list">{shown.map((x, i) => <Decision key={x.key} x={x} n={i + 1} onCopy={() => copy(x)} saving={saving === x.key} onFixed={canChange && x.seen ? () => save(x, true) : null}/>)}</ol>) : null}
      {more > 0 ? <div className="dec-more"><Button size="sm" onClick={() => setAll(!all)} aria-expanded={all}>{all ? 'Show less' : `Show ${more} more`}</Button></div> : null}
      {fixed.length ? (<details className="dec-how dec-done">
        <summary>Marked as fixed ({fixed.length})</summary>
        <ul>{fixed.map((x) => (<li key={x.key}><span><b>{x.title}</b>{x.fixed_on ? ` · ${fmtDay(x.fixed_on)}` : ''}</span>
          {canChange ? <Button size="sm" disabled={saving === x.key} aria-label={`Open again: ${x.title}`} onClick={() => save(x, false)}>Open again</Button> : null}</li>))}</ul>
      </details>) : null}
      {d.not_checked.length ? <p className="dec-note"><b>Could not be checked now:</b> {d.not_checked.join(', ')}.</p> : null}
    </div></Card>);
}

function Decision({ x, n, onCopy, onFixed, saving }) {
    return (<li className={`dec${x.urgent ? ' urgent' : ''}${x.sure ? '' : ' look'}${x.wait ? ' wait' : ''}`}>
      <span className="dec-n" aria-hidden="true">{n}</span>
      <div className="dec-body">
        <h3>{x.title}</h3>
        <p>{firstSentence(x.why)}</p>
        {x.unsure ? <p><b>Not sure yet:</b> {x.unsure}</p> : null}
        {x.seen ? <p>Seen on {fmtDay(x.seen)}, not checked since.</p> : null}
        <div className="dec-foot">
          <Button size="sm" variant="primary" icon="copy" onClick={onCopy}>{copyLabel(x)}</Button>
          {onFixed ? <Button size="sm" icon="check" disabled={saving} aria-label={`Fixed: ${x.title}`} onClick={onFixed}>Fixed</Button> : null}
          <span className="dec-who"><b>Who:</b> {x.who}</span>
          {x.urgent ? <Pill tone="crit">Do this first</Pill> : null}
          {x.needs_yes ? <Pill tone="warn">Manager must say yes first</Pill> : null}
          {x.wait ? <Pill>{x.wait}</Pill> : null}
        </div>
        <details className="dec-how">
          <summary>How to do it</summary>
          <div>
            {afterFirst(x.why) ? <p><b>Why:</b> {afterFirst(x.why)}</p> : null}
            <ol>{x.steps.map((s) => <li key={s}>{s}</li>)}</ol>
            {x.check ? <p><b>Check it in 1 minute:</b> {x.check}</p> : null}
            {x.watch ? <p><b>After that:</b> {x.watch}</p> : null}
            {x.facts.length ? <><p><b>The numbers:</b></p><ul>{x.facts.map((s) => <li key={s}>{s}</li>)}</ul></> : null}
          </div>
        </details>
      </div>
    </li>);
}
