'use client';
/* CRO > Action plan > "What to do now" (owner, 18 Dec 2026; docs/plans/cro-decisions.md): the decisions Flowmerce makes
 * from the store's own figures, the gaps found by looking at other stores, and the payment alerts (red, first), each with why, who does it and a message
 * ready to send. The server writes every word (GET /api/cro/decisions, modules/cro/decisions.py, store_gaps.py and payment_alert.py) and
 * the answer comes with the Action plan's own request. The first few stand open, the rest behind "Show more". Nothing
 * here changes the store. Switched off (CRO_DECISIONS) it shows nothing; a failed read is a notice and the rest of the
 * page stays; a source that could not be read is named, so an empty list never hides it. "Fixed" (only on a gap the team
 * looks at, `seen`) and "Ignore" (never on a payment alert, `urgent`) are saved by the tab, which moves the card to its
 * History (components/croSetAside.jsx). */
import { useState } from 'react';
import { afterFirst, copyLabel, DECISIONS_OPEN, decisionsLine, firstSentence } from '../lib/cro';
import { fmtDay } from '../lib/format';
import { InfoMark } from './croOverview';
import { SetAsideBar } from './croSetAside';
import { Notice } from './notices';
import { useToast } from './overlays';
import { Button, Card, Pill } from './ui';

const ABOUT = 'Flowmerce does not change the store. A card with a Fixed button is checked by the team: press it when the change is live. The others go away by themselves: a code within about 3 hours, the homepage and the chat after the next weekly read (or about 15 minutes after "Check again now" on Homepage ideas), heavy product pages within a week.';

/** `onSetAside(card, 'done' | 'ignored', { reason, note })` saves; missing = the person may only look. */
export function Decisions({ q, saving, onSetAside }) {
    const toast = useToast();
    const [all, setAll] = useState(false);
    if (q.error) return <Notice tone="warn" title="What to do now could not be read:">{q.error.message}</Notice>;
    if (!q.data?.on) return null;
    const d = q.data;
    const shown = all ? d.decisions : d.decisions.slice(0, DECISIONS_OPEN);
    const more = d.decisions.length - DECISIONS_OPEN;
    const copy = async (x) => {
        try { await navigator.clipboard.writeText(x.message); toast.ok('Message copied. Paste it in WhatsApp or email.'); }
        catch { toast.error(new Error('The browser did not allow copying. Open "How to do it" and send the steps yourself.')); }
    };
    return (<Card className="dec-card" title={<>What to do now {d.decisions.length ? <InfoMark text={ABOUT}/> : null}</>} sub={decisionsLine(d)}><div className="dec-box">
      {shown.length ? (<ol className="dec-list">{shown.map((x, i) => <Decision key={x.key} x={x} n={i + 1} onCopy={() => copy(x)} saving={saving === x.key} 
        onFixed={onSetAside && x.seen ? () => onSetAside(x, 'done') : null} onIgnore={onSetAside && !x.urgent ? (reason, note) => onSetAside(x, 'ignored', { reason, note }) : null}/>)}</ol>) : null}
      {more > 0 ? <div className="dec-more"><Button size="sm" onClick={() => setAll(!all)} aria-expanded={all}>{all ? 'Show less' : `Show ${more} more`}</Button></div> : null}
      {d.not_checked.length ? <p className="dec-note"><b>Could not be checked now:</b> {d.not_checked.join(', ')}.</p> : null}
    </div></Card>);
}

function Decision({ x, n, onCopy, onFixed, onIgnore, saving }) {
    return (<li className={`dec${x.urgent ? ' urgent' : ''}${x.sure ? '' : ' look'}${x.wait ? ' wait' : ''}`}>
      <span className="dec-n" aria-hidden="true">{n}</span>
      <div className="dec-body">
        <h3>{x.title}</h3>
        <p>{firstSentence(x.why)}</p>
        {x.unsure ? <p><b>Not sure yet:</b> {x.unsure}</p> : null}
        {x.seen ? <p>Seen on {fmtDay(x.seen)}, not checked since.</p> : null}
        <SetAsideBar title={x.title} saving={saving} onFixed={onFixed} onIgnore={onIgnore}
          lead={<Button size="sm" variant="primary" icon="copy" onClick={onCopy}>{copyLabel(x)}</Button>}>
          <span className="dec-who"><b>Who:</b> {x.who}</span>
          {x.urgent ? <Pill tone="crit">Do this first</Pill> : null}
          {x.needs_yes ? <Pill tone="warn">Manager must say yes first</Pill> : null}
          {x.wait ? <Pill>{x.wait}</Pill> : null}
        </SetAsideBar>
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
