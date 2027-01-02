'use client';
/* Creative Strategist · This week: the weekly agent's plan (at most five pieces of work per brand), approved or
 * skipped here, with the agent's switch and what it has spent. One request; asked again only while a plan is being
 * written. Opening the page never spends money. */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { fmtDateTime, fmtDay, fmtInt } from '../lib/format';
import { Button, Card, Empty, ErrorState, LoadingBlock, Pill } from './ui';
import { useToast } from './overlays';
import { tagsChanged } from './creativeTags';

const KIND = {
    new_ad: ['New ad', 'ok'],
    new_version: ['New version', 'info'],
    stop_ad: ['Stop this ad', 'crit'],
    other: ['To do', 'neutral'],
};
const STATUS = { approved: ['Approved', 'ok'], skipped: ['Skipped', 'neutral'], done: ['Done', 'ok'] };
const REASONS = [['not_now', 'Not now'], ['not_useful', 'Not useful'], ['already_done', 'Already done'], ['wrong', 'The facts are wrong'], ['', 'No reason']];
const RUNNING_MS = 10000;
const usd = (v) => `$${Number(v ?? 0).toFixed(2)}`;   // with cents: the whole week is $1.50

/** Where a finding of the monthly study of outside trends was proven: the page, and its own words (CREATIVE_TREND_STUDY). */
export function FoundOn({ link }) {
    return link ? <div className="xs muted">Found on <a href={link.url} target="_blank" rel="noopener noreferrer">{link.site}</a>: &ldquo;{link.quote}&rdquo;</div> : null;
}

function Work({ n, item, week, busy, onDecide, onBrief, briefs }) {
    const [skipping, setSkipping] = useState(false);
    const [showBrief, setShowBrief] = useState(false);
    const [label, tone] = KIND[item.kind] ?? KIND.other;
    const open = item.status === 'open';
    const todo = item.status === 'approved' && !item.concept;
    const writing = busy === `brief-${item.id}`;
    // The claims guard (owner, 17 Dec 2026): words that claim something not confirmed on Ads > Rules stop an approval.
    const claims = open ? item.claimProblems ?? [] : [];
    return (<section className={`card cc-concept${item.status === 'skipped' || item.status === 'done' ? ' cc-closed' : ''}`}>
      <div className="cc-concept-head">
        <span className="cc-concept-n">{n}</span>
        <h3 className="cc-concept-title">{item.title}</h3>
        {item.week !== week ? <Pill>From {fmtDay(item.week)}</Pill> : null}
        {item.fresh ? <Pill tone="info">Fresh: not tested yet</Pill> : null}
        <Pill tone={tone}>{label}</Pill>
        {STATUS[item.status] ? <Pill tone={STATUS[item.status][1]} title={item.decidedBy ? `${item.decidedBy}, ${fmtDateTime(item.decidedAt)}` : undefined}>{STATUS[item.status][0]}</Pill> : null}
      </div>
      <div className="cc-concept-body">
        {item.adName ? <div className="small muted mb-12">Ad: {item.adName}</div> : null}
        <div className="cc-fields cc-fields-first">
          <div><span className="cc-field-label">Why</span><div className="small">{item.why}</div></div>
          <div><span className="cc-field-label">What to do</span><div className="small">{item.action}</div></div>
        </div>
        {item.concept ? <blockquote className="cc-hook" style={{ marginTop: 14 }}><span className="cc-field-label">Hook</span>&ldquo;{item.concept.hook}&rdquo;</blockquote> : null}
        {claims.length ? (<div className="callout warn mt-12"><span className="small"><b>Not confirmed, so it cannot be approved:</b> {claims.join(' ')} Skip it, or confirm the claim on Ads › Rules if it is true.</span></div>) : null}
        <div className="cc-why"><span className="cc-field-label">{item.fresh ? 'Why now, from Flowmerce' : 'Figures from Flowmerce'}</span>
          <ul className="cc-list ok">{item.evidence.map((e) => <li key={e}>{e}</li>)}</ul><FoundOn link={item.freshLink}/></div>
        {showBrief && item.conceptId ? <div className="mt-12">{briefs(item.conceptId)}</div> : null}
      </div>
      <div className="card-foot row-wrap" style={{ gap: 8 }}>
        {open && !skipping ? (<>
            <Button size="sm" variant="primary" icon="check" loading={busy === item.id} disabled={Boolean(busy) || claims.length > 0} onClick={() => onDecide(item, 'approve')}>Approve</Button>
            <Button size="sm" variant="ghost" disabled={Boolean(busy)} onClick={() => setSkipping(true)}>Skip</Button>
            <span className="small muted">{item.concept ? 'Approve saves the idea in Concepts, and Claude writes a designer brief.' : 'Approve keeps it as a job for the team. Flowmerce changes nothing in Meta.'}</span>
          </>) : null}
        {open && skipping ? (<>
            <span className="small">Why skip it?</span>
            {REASONS.map(([k, l]) => <Button key={l} size="sm" disabled={Boolean(busy)} onClick={() => { setSkipping(false); onDecide(item, 'skip', k); }}>{l}</Button>)}
            <Button size="sm" variant="ghost" onClick={() => setSkipping(false)}>Cancel</Button>
          </>) : null}
        {todo ? (<>
            <Button size="sm" variant="primary" icon="check" loading={busy === item.id} disabled={Boolean(busy)} onClick={() => onDecide(item, 'done')}>Done</Button>
            <span className="small muted">Do this yourself, then mark it done.</span>
          </>) : null}
        {item.conceptId && item.briefId ? <Button size="sm" icon="edit" onClick={() => setShowBrief(!showBrief)}>{showBrief ? 'Hide brief' : 'View brief'}</Button> : null}
        {item.conceptId && !item.briefId ? (<>
            <Button size="sm" icon="sparkle" loading={writing} disabled={Boolean(busy)} onClick={() => onBrief(item)}>{writing ? 'Writing the brief…' : 'Write the brief'}</Button>
            <span className="small muted">{writing ? 'This takes about a minute.' : 'The idea is saved in Concepts; its brief is not written yet.'}</span>
          </>) : null}
        {item.status === 'skipped' ? <Button size="sm" variant="ghost" icon="undo" disabled={Boolean(busy)} onClick={() => onDecide(item, 'reopen')}>Bring back</Button> : null}
      </div>
    </section>);
}

export function WeekTab({ brand, briefs }) {
    const q = useApi(`/creative/agent${qs({ brand })}`);
    const { reload, setData } = q;
    const { me } = useApp();
    const boardOn = !(me.pagesOff ?? []).includes('creativeToMake');
    const toast = useToast();
    const [busy, setBusy] = useState(null);   // the item or button whose request is running
    const running = Boolean(q.data?.running);
    useEffect(() => {
        if (!running)
            return undefined;
        const t = setInterval(reload, RUNNING_MS);
        return () => { clearInterval(t); tagsChanged(); };   // written: the Tasks list counts the new plan
    }, [running, reload]);
    const send = async (key, call, ok) => {
        setBusy(key);
        try {
            const d = await call();
            setData(d);
            if (ok) toast.ok(ok);
            return d;
        }
        catch (e) {
            toast.error(e);
            return null;
        }
        finally {
            setBusy(null);
        }
    };
    const brief = (item) => send(`brief-${item.id}`, () => api.post(`/creative/agent/brief${qs({ brand })}`, { id: item.id }), 'Designer brief written.');
    const decide = async (item, action, reason = '') => {
        const d = await send(item.id, () => api.post(`/creative/agent/decide${qs({ brand })}`, { id: item.id, action, reason }),
            action === 'approve' && item.concept ? `Saved in Concepts${boardOn ? '; find it on To make' : ''}. Claude is writing the brief.` : null);
        if (d && action === 'approve' && item.concept)
            await brief(item);
        if (d)
            tagsChanged();
    };
    if (q.error) return <ErrorState error={q.error} onRetry={reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    const b = d.budget;
    if (d.demo) return <Empty icon="sparkle" title="No plan in the demo">The weekly agent needs a connected ad account.</Empty>;
    const left = d.items.filter((i) => i.status === 'open').length;
    const current = d.week === d.thisWeek;
    return (<>
      <div className="cc-toolbar mb-16">
        <div className="seg sm" role="group" aria-label="Weekly agent">
          {[[true, 'On'], [false, 'Off']].map(([on, l]) => (<button key={l} type="button" aria-pressed={d.enabled === on} disabled={Boolean(busy)}
              onClick={() => (d.enabled === on ? null : send('switch', () => api.patch(`/creative/agent${qs({ brand })}`, { enabled: on }), on ? 'The agent writes a plan for both brands every Monday.' : 'The weekly agent is off.'))}>{l}</button>))}
        </div>
        <span className="small muted">{d.enabled ? (current ? 'Next plan: Monday 8:00, both brands' : 'This week’s plan is written within 15 minutes, both brands') : 'Weekly agent is off: a plan is written only with Run now'}</span>
        <span className="small muted" style={{ marginLeft: 'auto' }} title={`Its own limit, for both brands together. ${usd(b.reservedUsd)} of the ${usd(b.weekLeftUsd)} Claude budget left this week is kept for blogs (${b.blogsDue} still to write).`}>Spent this week: <b>{usd(b.spentUsd)}</b> of {usd(b.limitUsd)}</span>
        <Button size="sm" icon="sparkle" loading={running || busy === 'run'} disabled={!d.configured || Boolean(busy)}
          title={`Reads the products, tags what is new and writes a plan (about ${usd(b.planUsd)} at most)`}
          onClick={() => send('run', () => api.post(`/creative/agent/run${qs({ brand })}`))}>{running ? 'Writing the plan…' : 'Run now'}</Button>
      </div>
      {d.items.length ? (<>
          <Card title={left ? `${fmtInt(left)} to decide` : 'Everything is decided'} sub={`Plan of ${fmtDay(d.week)} · ads from ${fmtDay(d.from)} to ${fmtDay(d.to)}`}>
            <div className="small">{d.summary}</div>
          </Card>
          <div className="col mt-16" style={{ gap: 16 }}>
            {d.items.map((i, n) => <Work key={i.id} n={n + 1} item={i} week={d.week} busy={busy} onDecide={decide} onBrief={brief} briefs={briefs}/>)}
          </div>
        </>) : running ? <LoadingBlock rows={6}/> : <Empty icon="sparkle" title="No plan yet">Run now writes this week&rsquo;s plan: up to five pieces of work, each with its figures. You approve or skip each one.</Empty>}
      <div className="small muted mt-16">
        {d.error ? <div style={{ color: 'var(--crit)' }}>Last run: {d.error}</div> : null}
        {!d.configured ? <div>ANTHROPIC_API_KEY is not set, so no plan can be written yet.</div> : null}
        {d.notes.map((t) => <div key={t}>{t}</div>)}
        {b.uses.length ? <div>Claude this week, all of Flowmerce: {b.uses.map((u) => `${u.name} ${usd(u.usd)}`).join(' · ')}. {usd(b.weekLeftUsd)} left, {usd(b.reservedUsd)} of it kept for blogs.</div> : null}
        {d.generatedAt ? <div>Written {fmtDateTime(d.generatedAt)} by {d.by}. The agent never changes an ad, a budget or the shop.</div> : null}
      </div>
    </>);
}
