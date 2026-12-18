'use client';
/* CRO > Action plan > "What to do now" (owner, 18 Dec 2026; docs/plans/cro-decisions.md): the decisions Flowmerce makes
 * from the store's own figures, each with why, who does it and a message ready to send. The server writes every word
 * (GET /api/cro/decisions, modules/cro/decisions.py) and the answer comes with the Action plan's own request. Nothing
 * here changes the store. Switched off (CRO_DECISIONS) it shows nothing; a failed read is a notice and the rest of the
 * page stays; a source that could not be read is named, so an empty list never hides it. */
import { copyLabel, decisionsLine } from '../lib/cro';
import { Notice } from './notices';
import { useToast } from './overlays';
import { Button, Card, Pill } from './ui';

export function Decisions({ q }) {
    const toast = useToast();
    if (q.error) return <Notice tone="warn" title="What to do now could not be read:">{q.error.message}</Notice>;
    if (!q.data?.on) return null;
    const d = q.data;
    const copy = async (x) => {
        try { await navigator.clipboard.writeText(x.message); toast.ok('Message copied. Paste it in WhatsApp or email.'); }
        catch { toast.error(new Error('The browser did not allow copying. Open "How to do it" and send the steps yourself.')); }
    };
    return (<Card className="dec-card" title="What to do now" sub={decisionsLine(d)}>
      {d.decisions.length ? (<ol className="dec-list">{d.decisions.map((x, i) => <Decision key={x.key} x={x} n={i + 1} onCopy={() => copy(x)}/>)}</ol>) : null}
      {d.not_checked.length ? <p className="dec-note" style={{ margin: '12px 0 0' }}><b>Could not be checked now:</b> {d.not_checked.join(', ')}.</p> : null}
      {d.decisions.length ? <p className="dec-note" style={{ margin: '12px 0 0' }}>Flowmerce does not change the store. When the team has made a change, its card goes away by itself: a code within about 3 hours, the homepage after its next weekly read (or about 15 minutes after <b>Check again now</b> on Homepage ideas).</p> : null}
    </Card>);
}

function Decision({ x, n, onCopy }) {
    return (<li className={`dec${x.sure ? '' : ' look'}`}>
      <span className="dec-n" aria-hidden="true">{n}</span>
      <div className="dec-body">
        <h3>{x.title}</h3>
        <p><b>Why:</b> {x.why}</p>
        {x.unsure ? <p><b>Not sure yet:</b> {x.unsure}</p> : null}
        <div className="dec-foot">
          <Button size="sm" variant="primary" icon="copy" onClick={onCopy}>{copyLabel(x)}</Button>
          <span className="dec-who"><b>Who:</b> {x.who}</span>
          {x.needs_yes ? <Pill tone="warn">Manager must say yes first</Pill> : null}
        </div>
        <details className="dec-how">
          <summary>How to do it</summary>
          <div>
            <ol>{x.steps.map((s) => <li key={s}>{s}</li>)}</ol>
            {x.watch ? <p><b>After that:</b> {x.watch}</p> : null}
            {x.facts.length ? <><p><b>The numbers:</b></p><ul>{x.facts.map((s) => <li key={s}>{s}</li>)}</ul></> : null}
          </div>
        </details>
      </div>
    </li>);
}
