'use client';
/* Ads > Today (owner, 11 Dec 2026; docs/plans/ads-today.md): the media buyer's one list a day for the brand in the top
 * bar. First the answer (the store's sales per $1 of all ad spend against the break-even), then what to change today,
 * ranked by money per day, then one folded line for what waits. One request when the page opens (/api/ads/today); a
 * mark sends one POST and reads the list again.
 * Read-only towards Meta and Google: Done only records that the buyer made the change in Ads Manager.
 * Errors: a part the server could not check is listed under Updates (Notice) and the rest still shows; a mark that
 * cannot be saved shows the server's reason (for example, which database file to run) and the card stays as it was. */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { TODAY_HISTORY, TODAY_PAGE, TODAY_TONES, breakEvenWord, lookAgainDefault, todayDoneLabel, usd, waitingLine, x2 } from '../lib/ads';
import { addDays, fmtDate, fmtDateTime, fmtDay } from '../lib/format';
import { Seg } from './cro';
import { AdsGate } from './ads';
import { useToast } from './overlays';
import { Button, Card, Paged, Pill } from './ui';
import { Notice } from './notices';

const LATER_PARTS = [{ key: 'waiting', label: 'Waiting' }, { key: 'later', label: 'Snoozed' }, { key: 'marked', label: 'Marked' },
    { key: 'history', label: 'History' }];
const Line = ({ children }) => <div className="muted small" style={{ padding: '12px 16px' }}>{children}</div>;

export function AdsTodayTab({ brand, onTab }) {
    const q = useApi(`/ads/today${qs({ brand })}`);
    const [busy, setBusy] = useState(null);
    const toast = useToast();
    const canChange = useChangeable('ads');   // View-only people read the cards but cannot mark them
    // The card stays busy until the list is read again, so it cannot be marked twice while Today is worked out
    // (tester review, 18 Dec 2026).
    useEffect(() => setBusy(null), [q.data]);
    const mark = async (card, change) => {
        setBusy(card.id);
        try {
            await api.post(`/ads/today/mark${qs({ brand })}`, { id: card.id, ...change });
            q.reload();
            return true;
        } catch (e) {
            toast.error(e);
            setBusy(null);
            return false;
        }
    };
    return (<AdsGate query={q}>
      {(d) => (<>
        {d.notes.map((n) => <Notice key={n} tone="warn" title="Part of Today could not be checked.">{n}</Notice>)}
        <Notice tone="info" icon="lock" title="Suggestions only.">{d.read_only}</Notice>
        <div className="layout-grid">
          <StoreLine store={d.store} className="span-12"/>
          <Card flush className="span-12" title={d.cards.length ? `Do today · ${d.cards.length}` : 'Nothing to change today'}
            sub={`From the last 7 full days up to ${fmtDate(d.as_of)}, the most money per day first.`}>
            {d.cards.length ? (<Paged rows={d.cards} size={TODAY_PAGE} resetKey={brand}>{(page) => page.map((c) => <TodayCard key={c.id} card={c}
              groups={d.groups} today={d.today} busy={busy === c.id} onMark={canChange ? (change) => mark(c, change) : null} onTab={onTab}/>)}</Paged>)
                : <Line>No rule calls for a change. Ads still in their test wait below.</Line>}
            <HeldBack counts={d.held_back} groups={d.groups}/>
          </Card>
          <NotToday d={d} busy={busy} onMark={canChange ? mark : null} className="span-12"/>
        </div>
      </>)}
    </AdsGate>);
}

/** Cards of a kind past the most shown at once: they come up as these are marked (tester review, 18 Dec 2026). */
function HeldBack({ counts, groups }) {
    const parts = Object.entries(counts ?? {}).map(([g, n]) => `${n} more ${groups[g] ?? g}`);
    if (!parts.length) return null;
    return <Line>Also waiting: {parts.join(', ')}. They show here as you mark the cards above.</Line>;
}

/** The answer first: store sales per $1 of all ad spend (bulk orders left out) against the break-even. */
function StoreLine({ store, className }) {
    if (!store)
        return <Card className={className} title="Store sales against ad spend"><Line>Couldn't check it just now: see Updates.</Line></Card>;
    // While a platform's spend is not saved up to the last day the figure reads too high: say so instead of a verdict.
    const { tone, word } = store.complete === false ? { tone: 'warn', word: 'not final · break-even' } : breakEvenWord(store.state);
    return (<Card className={className} title="Store sales per $1 of ads" sub={`${fmtDate(store.from)} – ${fmtDate(store.to)}, bulk orders left out`}>
      <div className="row" style={{ gap: 12, flexWrap: 'wrap', alignItems: 'baseline' }}>
        <b style={{ fontSize: 32, lineHeight: 1 }}>{x2(store.mer)}</b>
        <Pill tone={tone}>{word} {x2(store.break_even)}</Pill>
      </div>
      <div className="small muted" style={{ marginTop: 8 }}>
        {usd(store.sales)} store sales on {usd(store.spend)} ad spend.
        {/* Each platform's claim on its own, as on Overview: both can claim the same order. */}
        {store.platforms.map((p) => ` ${p.platform === 'meta' ? 'Meta' : 'Google'} claims ${usd(p.value)} (ROAS ${x2(p.roas)}).`).join('')}
        {store.complete === false ? ' Ad spend for the last days is not read yet, so this figure is higher than it will be.' : ''}
      </div>
    </Card>);
}

/** One thing to change: what, where, now → proposed, the evidence, and Done / Dismiss / Look again. */
function TodayCard({ card: c, groups, today, busy, onMark, onTab }) {
    const [ask, setAsk] = useState(null); // null, 'dismiss' or 'later'
    const [reason, setReason] = useState('');
    const [day, setDay] = useState(() => lookAgainDefault(today));
    const save = async (change) => {
        if (await onMark(change))
            setAsk(null);
    };
    return (<div style={{ padding: '12px 16px', borderTop: '1px solid var(--line)' }}>
      <div className="row" style={{ gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
        <Pill tone={TODAY_TONES[c.group] ?? 'neutral'}>{groups[c.group] ?? c.group}</Pill>
        {c.platform === 'google' ? <Pill tone="outline">Google</Pill> : null}
        {c.money_label ? <b className="small" style={{ marginLeft: 'auto' }}>{c.money_label}</b> : null}
      </div>
      <div style={{ fontWeight: 650, marginTop: 6, overflowWrap: 'anywhere' }}>{c.title}</div>
      {c.where ? <div className="muted small" style={{ overflowWrap: 'anywhere' }}>{c.where}</div> : null}
      <div className="small" style={{ marginTop: 6 }}>{c.current} <span className="muted">→</span> <b>{c.proposed}</b></div>
      <div className="small muted" style={{ marginTop: 4 }}>{c.evidence} Confidence: {c.confidence.toLowerCase()}.</div>
      {ask === 'dismiss' ? (<div className="row" style={{ gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
          <label className="sr-only" htmlFor={`why-${c.id}`}>Why dismiss it</label>
          <input id={`why-${c.id}`} className="input sm" style={{ flex: '1 1 220px' }} maxLength={300} placeholder="Why? (the team sees this)"
            value={reason} onChange={(e) => setReason(e.target.value)}/>
          <Button size="sm" loading={busy} disabled={reason.trim().length < 3} onClick={() => save({ status: 'dismissed', reason })}>Dismiss</Button>
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => setAsk(null)}>Cancel</Button>
        </div>)
        : ask === 'later' ? (<div className="row" style={{ gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
          <label className="small" htmlFor={`day-${c.id}`} title="A day in the ad account's own time zone, the same days the figures use. Cotton Print Club's day starts about half a day after India's.">Look again on (ad account's day)</label>
          <input id={`day-${c.id}`} className="input sm" type="date" style={{ width: 150 }} min={addDays(today, 1)} max={addDays(today, 60)}
            value={day} onChange={(e) => setDay(e.target.value)}/>
          <Button size="sm" loading={busy} disabled={!day} onClick={() => save({ status: 'later', look_again: day })}>Snooze</Button>
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => setAsk(null)}>Cancel</Button>
        </div>)
        : (<div className="row" style={{ gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
          {onMark ? <>
            <Button size="sm" icon="check" loading={busy} onClick={() => save({ status: 'done' })}>{todayDoneLabel(c)}</Button>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => setAsk('dismiss')}>Dismiss</Button>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => setAsk('later')}>Look again later</Button>
          </> : null}
          {c.tab ? <Button size="sm" variant="ghost" icon="arrowRight" onClick={() => onTab(c.tab, c.part ? { part: c.part } : {})}>Open {groups[c.group] ?? c.tab}</Button> : null}
        </div>)}
    </div>);
}

/** Everything not to act on today, folded into one line that opens on a press: ads and tests still waiting for data,
 * snoozed cards, cards marked in the last week (with Undo) and the history of marks. */
function NotToday({ d, busy, onMark, className }) {
    const [open, setOpen] = useState(false);
    const [part, setPart] = useState('waiting');
    const counts = { waiting: d.waiting_count, later: d.later.length, marked: d.marked.length, history: d.history.length };
    return (<Card flush className={className} title="Not today" sub={waitingLine(d.waiting_count, d.waiting, fmtDay)}
      actions={<Button size="sm" variant="ghost" icon={open ? 'arrowUp' : 'chevronDown'} aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? 'Hide' : 'Show'}</Button>}>
      {open ? (<>
        <div style={{ padding: '0 16px 8px' }}>
          <Seg label="Show" options={LATER_PARTS.map((p) => ({ key: p.key, label: `${p.label} ${counts[p.key]}` }))} value={part} onChange={setPart}/>
        </div>
        {part === 'waiting' ? <Waiting d={d}/>
            : part === 'later' ? <Marked cards={d.later} groups={d.groups} busy={busy} onMark={onMark} empty="No card is snoozed."
              what={(c) => `Back on ${fmtDay(c.look_again)}`}/>
            : part === 'marked' ? <Marked cards={d.marked} groups={d.groups} busy={busy} onMark={onMark} empty={`Nothing marked in the last ${d.rule.mark_holds_days} days.`}
              what={(c) => (c.state === 'done' ? 'Done' : 'Dismissed')}/>
            : <History lines={d.history} groups={d.groups}/>}
      </>) : null}
    </Card>);
}

function Waiting({ d }) {
    if (!d.waiting.length)
        return <Line>Nothing is waiting for more data.</Line>;
    return (<>
      {d.waiting.map((w) => (<div key={w.id} style={{ padding: '10px 16px', borderTop: '1px solid var(--line)' }}>
        <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <b style={{ overflowWrap: 'anywhere' }}>{w.title}</b>
          <span className="small muted" style={{ marginLeft: 'auto' }}>{w.look_again ? `Look again ${fmtDay(w.look_again)}` : 'No set day'}</span>
        </div>
        <div className="small muted" style={{ overflowWrap: 'anywhere' }}>{w.where}</div>
        <div className="small">{w.why}{w.days_live ? ` ${w.days_live} full day${w.days_live === 1 ? '' : 's'} so far.` : ''}</div>
      </div>))}
      {d.waiting_count > d.waiting.length ? <Line>And {d.waiting_count - d.waiting.length} more, the least spent last.</Line> : null}
    </>);
}

function Marked({ cards, groups, busy, onMark, empty, what }) {
    if (!cards.length)
        return <Line>{empty}</Line>;
    return (<Paged rows={cards} size={TODAY_PAGE}>{(page) => page.map((c) => (<div key={c.id} className="row" style={{ gap: 8, padding: '10px 16px', borderTop: '1px solid var(--line)', flexWrap: 'wrap' }}>
      <Pill tone={TODAY_TONES[c.group] ?? 'neutral'}>{groups[c.group] ?? c.group}</Pill>
      <span style={{ flex: '1 1 200px', overflowWrap: 'anywhere' }}>{c.title}</span>
      <span className="small muted">{what(c)}</span>
      {onMark ? <Button size="sm" variant="ghost" loading={busy === c.id} onClick={() => onMark(c, { status: 'open' })}>Undo</Button> : null}
    </div>))}</Paged>);
}

function History({ lines, groups }) {
    if (!lines.length)
        return <Line>Nothing has been marked yet.</Line>;
    return (<Paged rows={lines} size={TODAY_PAGE}>{(page) => page.map((h) => (<div key={h.id} style={{ padding: '10px 16px', borderTop: '1px solid var(--line)' }}>
      <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
        <Pill tone={h.status === 'done' ? 'ok' : 'neutral'}>{h.look_again ? 'Snoozed' : TODAY_HISTORY[h.status] ?? h.status}</Pill>
        <span style={{ flex: '1 1 200px', overflowWrap: 'anywhere' }}><span className="muted">{groups[h.group] ?? h.group}:</span> {h.title}</span>
      </div>
      <div className="small muted">{fmtDateTime(h.at)} · {h.by}{h.reason ? ` · “${h.reason}”` : ''}{h.look_again ? ` · until ${fmtDay(h.look_again)}` : ''}</div>
    </div>))}</Paged>);
}
