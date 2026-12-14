'use client';
/* CRO Homepage ideas, phase 1 (owner, 11 Dec 2026; docs/plans/cro-homepage-ideas.md): our homepage against the brands
 * we watch. Nobody can see another brand's clicks, so the page shows what each brand puts on its homepage (read once a
 * week from the public page, with what changed since the read before) next to our own homepage's figures: where
 * visitors go next and how homepage visits buy (GA4, US visitors) and how far they scroll (Clarity). One request when
 * the page opens: /api/cro/homepage-ideas (modules/cro/homepage_ideas.py), stored answers only. The words come from
 * lib/cro.js. Phone layout: one brand at a time, picked from a list (the computer layout shows them side by side).
 * The Offers calendar card (12 Dec 2026) asks for /api/cro/homepage-offers only when opened. "They do it, we don't"
 * (12 Dec 2026) comes in the same answer; "From the competitor list" asks /api/cro/homepage-sites/suggest only when
 * pressed. "Did it work?" (14 Dec 2026): "We did this" / "Not for us" on each idea post to /api/cro/homepage-ideas/mark
 * when pressed; the marks and "Changes we made" come in the page's one answer. Claude's "Ideas for this week" (phase B,
 * 14 Dec 2026; cro/homepage_claude.py) come in the same answer; "Make new ideas" posts /api/cro/homepage-ideas/make and
 * then asks the same address every 5 seconds only while Claude is writing. */
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDate, fmtDay, fmtInt, fmtZoned } from '../lib/format';
import { HOMEPAGE_DEVICES, HOMEPAGE_STATUS, IDEA_CONFIDENCE, attentionEmpty, checkText, claudeIdeasByMark, gapCount, gapsText, homepageFigures, ideaFigureText, ideaMeasureText, ideasByMark, ideasMadeText, linkedFrom, offerLines, offersCompareText, offerTags, pageName, sectionName, shareText, signalWhere, storeTimezone, todayIn, weeklyText } from '../lib/cro';
import { ClarityLinks } from './croAttention';
import { CroEmpty, CroGate, Seg } from './cro';
import { Notice } from './notices';
import { useToast } from './overlays';
import { Button, Card, Pill } from './ui';

const NOTE_TITLE = { switch: 'Homepage read.', brands: 'No brands watched.', ga4: 'GA4 figures missing.', clarity: 'Clarity figures still few.', gaps: 'Nothing to compare yet.', ideas: 'Claude’s ideas not made.' };
const MARK = { new: { tone: 'accent', label: 'New' }, changed: { tone: 'info', label: 'Changed' } };
const COLUMNS = { display: 'grid', gridAutoFlow: 'column', gridAutoColumns: 'minmax(230px, 1fr)', gap: 14, overflowX: 'auto', padding: '4px 2px 8px' };

/** CRO > Homepage ideas: one request, when opened. */
export function HomepageIdeas({ brand }) {
    const q = useApi(`/cro/homepage-ideas${qs({ brand })}`);
    return (<CroGate query={q}>
      {(d) => (<>
        {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
        <ClaudeIdeas ideas={d.ideas} marks={d.marks} brand={brand} onSaved={q.reload}/>
        <ChangesMade changes={d.changes} brand={brand} onSaved={q.reload}/>
        <TheyDoWeDont gaps={d.gaps} marks={d.marks} brand={brand} onSaved={q.reload}/>
        <VisitorsGo attention={d.attention} figures={d.figures}/>
        <OurNumbers figures={d.figures}/>
        {d.sites.length ? <SideBySide sites={d.sites}/> : null}
        <OffersCalendar brand={brand}/>
        <WatchList brand={brand} watch={d.watch} onSaved={q.reload}/>
      </>)}
    </CroGate>);
}

/** "They do it, we don't" (owner, 12 Dec 2026): ten things a homepage can do to sell, ours against the brands read this
 * week, what they show and we don't first. Every tick keeps the words it came from, under "See the words". */
// Large, plain type on purpose (owner, 12 Dec 2026: the small 11-12 px text was too hard to read).
const BIG = { h2: { fontSize: 21, fontWeight: 650, margin: 0 }, h3: { fontSize: 17, fontWeight: 650, margin: '22px 0 10px' },
    lead: { fontSize: 16, lineHeight: 1.5, margin: '6px 0 0', color: 'var(--ink-2)' }, body: { fontSize: 15, lineHeight: 1.55 },
    note: { fontSize: 14, lineHeight: 1.5, color: 'var(--muted)' } };
const BTN = { fontSize: 15, height: 38, padding: '0 16px' }; // the marks' buttons, as large as the card's text
const LIST = { listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 12 };

/** What the watched brands' homepages do that ours doesn't, as ideas to try, then what we already do. */
function TheyDoWeDont({ gaps, marks, brand, onSaved }) {
    if (!gaps || !gaps.read) return null;
    const { toTry: ideas, notForUs } = ideasByMark(gaps.rows, marks);
    const done = gaps.ours_read ? gaps.rows.filter((r) => r.ours) : [];
    const nobody = gaps.ours_read ? gaps.rows.filter((r) => !r.ours && !r.brands.length) : [];
    return (<Card>
      <h2 style={BIG.h2}>What other brands do that we don&rsquo;t</h2>
      <p style={BIG.lead}>{gapsText(gaps)}</p>
      <p style={{ ...BIG.note, margin: '4px 0 0' }}>Checked every week from each brand&rsquo;s homepage. Open &ldquo;See what they wrote&rdquo; for the proof.</p>
      {ideas.length ? (<>
        <h3 style={BIG.h3}>Ideas to try ({ideas.length})</h3>
        <ol style={LIST}>{ideas.map((r) => <IdeaRow key={r.key} r={r} read={gaps.read} brand={brand} onSaved={onSaved}/>)}</ol>
      </>) : null}
      {notForUs.length ? (<details style={{ marginTop: 18 }}>
        <summary style={{ fontSize: 15, cursor: 'pointer', color: 'var(--ink-2)' }}>Not for us ({notForUs.length})</summary>
        <ul style={{ ...LIST, marginTop: 10 }}>{notForUs.map((r) => (<li key={r.key} className="row" style={{ ...BIG.body, gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <span>{r.label}</span>
          <MarkButton brand={brand} body={{ key: r.key, state: 'undone' }} done="Brought back to the ideas." onSaved={onSaved}>Bring back</MarkButton>
        </li>))}</ul>
      </details>) : null}
      {done.length ? (<>
        <h3 style={BIG.h3}>We already do this ({done.length})</h3>
        <ul style={LIST}>{done.map((r) => (<li key={r.key} style={{ ...BIG.body, background: 'var(--ok-soft)', borderRadius: 10, padding: '12px 14px' }}>
          <b style={{ color: 'var(--ok)' }}>&#10003; {r.label}</b>
          <span style={{ color: 'var(--ink-2)' }}> &middot; on our page {signalWhere(r.ours)}{r.brands.length ? ` · ${gapCount(r, gaps.read)} too` : ''}</span>
        </li>))}</ul>
      </>) : null}
      {nobody.length ? <p style={{ ...BIG.note, margin: '18px 0 0' }}>No brand shows these yet: {nobody.map((r) => r.label).join(', ')}.</p> : null}
    </Card>);
}

/**
 * Where our homepage visitors go (owner, 12 Dec 2026; cro/homepage_attention.py): GA4's most-opened next pages, each
 * with the parts of our homepage that link to it, and the parts whose links lead to none of them. Comes in the page's
 * one answer.
 */
function VisitorsGo({ attention, figures }) {
    const [device, setDevice] = useState('mobile');
    const empty = attentionEmpty(attention);
    const got = attention?.devices?.[device];
    const scroll = homepageFigures(figures, device).scroll;
    const label = device === 'mobile' ? 'phones' : 'computers';
    return (<Card>
      <div className="row" style={{ gap: 12, flexWrap: 'wrap', alignItems: 'flex-start' }}>
        <div style={{ flex: '1 1 320px' }}>
          <h2 style={BIG.h2}>Where our homepage visitors go</h2>
          <p style={BIG.lead}>The pages people open most after our homepage, and the parts of our homepage that link to them.</p>
        </div>
        {!empty ? <Seg label="Device" options={HOMEPAGE_DEVICES} value={device} onChange={setDevice}/> : null}
      </div>
      {empty ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>{empty}</p> : null}
      {!empty && scroll !== null ? <p style={{ ...BIG.body, margin: '12px 0 0', padding: '10px 14px', background: 'var(--info-soft)', borderRadius: 8 }}>
        On {label} the average visitor sees about <b>{Math.round(scroll)}%</b> of our homepage before leaving or moving on (Clarity).
      </p> : null}
      {!empty && !got ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>GA4 has no pages opened after the homepage on {label}.</p> : null}
      {got ? (<>
        <h3 style={BIG.h3}>Pages opened next</h3>
        <ol style={LIST}>{got.pages.map((p) => (<li key={p.path} style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '12px 16px' }}>
          <div className="row" style={{ gap: 12, alignItems: 'baseline', justifyContent: 'space-between' }}>
            <b style={{ fontSize: 17, minWidth: 0 }}>{pageName(p.path)}</b>
            <b style={{ fontSize: 20 }}>{shareText(p.share)}</b>
          </div>
          <div style={{ ...BIG.note, overflowWrap: 'anywhere' }}>{p.path}</div>
          <p style={{ ...BIG.body, margin: '6px 0 0', color: 'var(--ink-2)' }}>
            {linkedFrom(p.parts) ? <>Linked from: {linkedFrom(p.parts)}</> : 'No part of our homepage (as last read) links here: probably reached through the menu, search or the footer.'}
          </p>
        </li>))}</ol>
        <p style={{ ...BIG.note, margin: '10px 0 0' }}>These pages take {shareText(got.covered)} of the {fmtInt(got.views)} pages opened after the homepage.</p>
        {got.quiet.length ? (<>
          <h3 style={BIG.h3}>Parts whose links lead to none of these pages ({got.quiet.length})</h3>
          <p style={{ ...BIG.body, margin: '0 0 10px', color: 'var(--ink-2)' }}>They may still send a few visitors to other pages, but not to the ones people open most. A stronger reason to click, or a place higher up the page, may help.</p>
          <ul style={{ ...LIST, gap: 8 }}>{got.quiet.map((q) => (<li key={q.at} style={{ ...BIG.body, background: 'var(--warn-soft)', borderRadius: 10, padding: '10px 14px' }}>
            <b>{q.name}</b> <span style={{ color: 'var(--ink-2)' }}>&middot; {signalWhere(q)}</span>
          </li>))}</ul>
        </>) : null}
        <p style={{ ...BIG.note, margin: '16px 0 8px' }}>GA4 counts the page opened next, not the link pressed, so a page linked from two parts is shown under both.{attention.clarity ? ' Clarity\u2019s heatmap shows the real clicks:' : ''}</p>
        {attention.clarity ? <ClarityLinks links={attention.clarity} home={attention.home} path="/"/> : null}
      </>) : null}
    </Card>);
}

/** "Ideas for this week" (phase B, owner 14 Dec 2026): Claude's ideas for our homepage, each kept only when the brands'
 * quoted words and our figures match what is stored (cro/homepage_claude.py). Marks work as on "They do it, we don't". */
function ClaudeIdeas({ ideas, marks, brand, onSaved }) {
    const canChange = useChangeable('cro');   // "Make new ideas" spends the Claude budget: never for View-only people
    if (!ideas || (!ideas.switched_on && !ideas.items?.length)) return null;
    const { toTry, notForUs } = claudeIdeasByMark(ideas.items, marks);
    const made = ideasMadeText(ideas, ideas.made_at ? fmtZoned(ideas.made_at, storeTimezone(brand)) : '');
    return (<Card>
      <h2 style={BIG.h2}>Ideas for this week</h2>
      <p style={BIG.lead}>Claude&rsquo;s ideas for our homepage. Each one quotes what other brands really show and one of our own figures; ideas that could not be checked are left out.</p>
      {!ideas.made_at ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>No ideas yet. They are made each week once the homepages are read{canChange ? <>, or press &ldquo;Make new ideas&rdquo;</> : null}.</p> : null}
      {ideas.made_at && !ideas.items.length ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>No idea passed the check this time.</p> : null}
      {ideas.made_at && ideas.items.length && !toTry.length && !notForUs.length ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>Every idea is marked. The ones we did are under &ldquo;Changes we made&rdquo;.</p> : null}
      {toTry.length ? <ol style={{ ...LIST, marginTop: 16 }}>{toTry.map((x) => <ClaudeIdeaRow key={x.key} x={x} brand={brand} onSaved={onSaved}/>)}</ol> : null}
      {notForUs.length ? (<details style={{ marginTop: 18 }}>
        <summary style={{ fontSize: 15, cursor: 'pointer', color: 'var(--ink-2)' }}>Not for us ({notForUs.length})</summary>
        <ul style={{ ...LIST, marginTop: 10 }}>{notForUs.map((x) => (<li key={x.key} className="row" style={{ ...BIG.body, gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <span>{x.title}</span>
          <MarkButton brand={brand} body={{ key: x.key, state: 'undone' }} done="Brought back to the ideas." onSaved={onSaved}>Bring back</MarkButton>
        </li>))}</ul>
      </details>) : null}
      {made ? <p style={{ ...BIG.note, margin: '16px 0 0' }}>{made} A brand showing something is a sign it may work for them, not proof.</p> : null}
      {ideas.switched_on && canChange ? <MakeIdeas brand={brand} running={ideas.running} onDone={onSaved}/> : null}
    </Card>);
}

/** One of Claude's ideas: what to change and where, why (our figures), the brands' words, how we will know. */
function ClaudeIdeaRow({ x, brand, onSaved }) {
    const [open, setOpen] = useState(false);
    const sure = IDEA_CONFIDENCE[x.confidence] ?? IDEA_CONFIDENCE.low;
    const canChange = useChangeable('cro');
    return (<li style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '14px 16px', background: 'var(--surface)' }}>
      <div className="row" style={{ gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <b style={{ fontSize: 18 }}>{x.title}</b>
        <span style={{ fontSize: 14, fontWeight: 600, color: `var(--${sure.tone === 'neutral' ? 'ink-2' : sure.tone})`, background: `var(--${sure.tone === 'neutral' ? 'surface-3' : `${sure.tone}-soft`})`, borderRadius: 999, padding: '3px 12px' }}>{sure.label}</span>
      </div>
      {x.where ? <p style={{ ...BIG.body, margin: '6px 0 0', color: 'var(--ink-2)' }}>Where: {x.where}</p> : null}
      <p style={{ ...BIG.body, margin: '10px 0 0', padding: '10px 14px', background: 'var(--surface-3)', borderRadius: 8 }}><b>What to change:</b> {x.change}</p>
      <p style={{ ...BIG.body, margin: '10px 0 0' }}><b>Why:</b> {x.why}</p>
      <ul style={{ ...LIST, gap: 4, marginTop: 6 }}>{x.figures.map((f) => <li key={f.name} style={{ ...BIG.body, color: 'var(--ink-2)' }}>&bull; {ideaFigureText(f.name, f.value)}</li>)}</ul>
      <p style={{ ...BIG.body, margin: '10px 0 0' }}><b>How we&rsquo;ll know:</b> {ideaMeasureText(x.measure)}</p>
      {x.confidence_why ? <p style={{ ...BIG.note, margin: '6px 0 0' }}>{sure.label}: {x.confidence_why}</p> : null}
      <details style={{ marginTop: 10 }}>
        <summary style={{ fontSize: 15, cursor: 'pointer', color: 'var(--ink-2)' }}>See what they wrote ({x.evidence.length})</summary>
        <ul style={{ ...LIST, gap: 8, marginTop: 10 }}>{x.evidence.map((e, n) => (<li key={`${e.site}-${n}`} style={{ ...BIG.body, borderLeft: '3px solid var(--line)', paddingLeft: 12 }}>
          <b>{e.site}</b>
          <div style={{ color: 'var(--ink-2)' }}>&ldquo;{e.words}&rdquo;</div>
        </li>))}</ul>
      </details>
      {!canChange ? null : open ? <DidThis r={x} brand={brand} onSaved={onSaved} onCancel={() => setOpen(false)}/> : (<div className="row" style={{ gap: 10, marginTop: 12, flexWrap: 'wrap' }}>
        <Button variant="primary" icon="check" onClick={() => setOpen(true)} style={BTN}>We did this</Button>
        <MarkButton brand={brand} body={{ key: x.key, state: 'not_for_us' }} done="Moved to Not for us." onSaved={onSaved}>Not for us</MarkButton>
      </div>)}
    </li>);
}

/** "Make new ideas": asks Claude now (at most once a day per store), then asks every 5 seconds only while it writes. */
function MakeIdeas({ brand, running, onDone }) {
    const toast = useToast();
    const [busy, setBusy] = useState(Boolean(running));
    useEffect(() => {
        if (!busy) return undefined;
        let stop = false;
        let timer;
        const ask = async () => {
            try {
                const r = await api.get(`/cro/homepage-ideas/make${qs({ brand })}`);
                if (stop) return;
                if (r?.running) {
                    timer = setTimeout(ask, 5000);
                    return;
                }
                setBusy(false);
                onDone();
            } catch (e) {
                if (!stop) {
                    setBusy(false);
                    toast.error(e);
                }
            }
        };
        timer = setTimeout(ask, 5000);
        return () => {
            stop = true;
            clearTimeout(timer);
        };
    }, [busy, brand]); // eslint-disable-line react-hooks/exhaustive-deps
    const press = async () => {
        setBusy(true);
        try {
            await api.post(`/cro/homepage-ideas/make${qs({ brand })}`);
            toast.ok('Claude is writing new ideas. This takes about a minute.');
        } catch (e) {
            setBusy(false);
            toast.error(e);
        }
    };
    return (<div className="row" style={{ gap: 12, marginTop: 14, flexWrap: 'wrap', alignItems: 'center' }}>
      <Button onClick={press} loading={busy} disabled={busy} style={BTN}>{busy ? 'Claude is writing…' : 'Make new ideas'}</Button>
      <span style={BIG.note}>Uses Claude (about $0.15). At most once a day.</span>
    </div>);
}

/** One idea: what it is, why it helps, what we can do, and the brands' own words. */
function IdeaRow({ r, read, brand, onSaved }) {
    const [open, setOpen] = useState(false);
    const canChange = useChangeable('cro');
    return (<li style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '14px 16px', background: 'var(--surface)' }}>
      <div className="row" style={{ gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <b style={{ fontSize: 18 }}>{r.label}</b>
        <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--warn)', background: 'var(--warn-soft)', borderRadius: 999, padding: '3px 12px' }}>{gapCount(r, read)}</span>
      </div>
      <p style={{ ...BIG.body, margin: '6px 0 0', color: 'var(--ink-2)' }}>{r.hint}</p>
      {r.todo ? <p style={{ ...BIG.body, margin: '10px 0 0', padding: '10px 14px', background: 'var(--surface-3)', borderRadius: 8 }}><b>What we can do:</b> {r.todo}</p> : null}
      <details style={{ marginTop: 10 }}>
        <summary style={{ fontSize: 15, cursor: 'pointer', color: 'var(--ink-2)' }}>See what they wrote</summary>
        <ul style={{ ...LIST, gap: 8, marginTop: 10 }}>
          {r.brands.map((b) => (<li key={b.site} style={{ ...BIG.body, borderLeft: '3px solid var(--line)', paddingLeft: 12 }}>
            <b>{b.site}</b> <span style={{ color: 'var(--muted)' }}>({signalWhere(b)})</span>
            <div style={{ color: 'var(--ink-2)' }}>&ldquo;{b.words}&rdquo;</div>
          </li>))}
        </ul>
      </details>
      {!canChange ? null : open ? <DidThis r={r} brand={brand} onSaved={onSaved} onCancel={() => setOpen(false)}/> : (<div className="row" style={{ gap: 10, marginTop: 12, flexWrap: 'wrap' }}>
        <Button variant="primary" icon="check" onClick={() => setOpen(true)} style={BTN}>We did this</Button>
        <MarkButton brand={brand} body={{ key: r.key, state: 'not_for_us' }} done="Moved to Not for us." onSaved={onSaved}>Not for us</MarkButton>
      </div>)}
    </li>);
}

/** One mark sent when pressed (Not for us, Bring back, Undo). */
function MarkButton({ brand, body, done, onSaved, children }) {
    const toast = useToast();
    const [saving, setSaving] = useState(false);
    const canChange = useChangeable('cro');
    const send = async () => {
        setSaving(true);
        try {
            await api.post(`/cro/homepage-ideas/mark${qs({ brand })}`, body);
            toast.ok(done);
            onSaved();
        } catch (e) {
            toast.error(e);
        } finally {
            setSaving(false);
        }
    };
    return canChange ? <Button loading={saving} onClick={send} style={BTN}>{children}</Button> : null;
}

/** "We did this": the day the change went live on the store (today unless changed) and a short note. */
function DidThis({ r, brand, onSaved, onCancel }) {
    const toast = useToast();
    // the store's own day (New York for Ridhi), as the server checks it, not the viewer's day in India
    const today = todayIn(storeTimezone(brand));
    const [live, setLive] = useState(today);
    const [note, setNote] = useState('');
    const [saving, setSaving] = useState(false);
    const save = async () => {
        setSaving(true);
        try {
            await api.post(`/cro/homepage-ideas/mark${qs({ brand })}`, { key: r.key, state: 'done', live, note });
            toast.ok('Saved. A 14-day check has started in Experiments.');
            onSaved();
        } catch (e) {
            toast.error(e);
            setSaving(false);
        }
    };
    const field = { ...BIG.body, display: 'flex', flexDirection: 'column', gap: 6 };
    return (<div style={{ marginTop: 12, padding: '14px 16px', background: 'var(--surface-3)', borderRadius: 10, display: 'flex', flexDirection: 'column', gap: 12 }}>
      <label style={field}><b>When did it go live on the store?</b>
        <input className="input" type="date" value={live} max={today} onChange={(e) => setLive(e.target.value)} style={{ fontSize: 15, maxWidth: 220 }}/>
      </label>
      <label style={field}><b>What did we change? <span style={{ fontWeight: 400, color: 'var(--muted)' }}>(optional)</span></b>
        <input className="input" value={note} maxLength={300} placeholder="For example: Gifts under $50 below the main photo" onChange={(e) => setNote(e.target.value)} style={{ fontSize: 15 }}/>
      </label>
      <p style={{ ...BIG.note, margin: 0 }}>Saving adds a line to the CRO change log and starts a 14-day check of how many homepage visitors buy.</p>
      <div className="row" style={{ gap: 10, flexWrap: 'wrap' }}>
        <Button variant="primary" loading={saving} disabled={!live} onClick={save} style={BTN}>Save</Button>
        <Button onClick={onCancel} disabled={saving} style={BTN}>Cancel</Button>
      </div>
    </div>);
}

/** "Changes we made" (owner, 14 Dec 2026): each idea marked "We did this", with its 14-day check (the result is on the
 * Experiments tab, which reads Shopify) and GA4's weekly homepage order rate before and after. */
function ChangesMade({ changes, brand, onSaved }) {
    const [device, setDevice] = useState('mobile');
    if (!changes?.length) return null;
    return (<Card>
      <h2 style={BIG.h2}>Changes we made</h2>
      <p style={BIG.lead}>Did our homepage changes work? Each one is checked for 14 days against the 14 days before it.</p>
      <div style={{ marginTop: 14 }}><Seg value={device} onChange={setDevice} options={HOMEPAGE_DEVICES}/></div>
      <ul style={{ ...LIST, marginTop: 14 }}>{changes.map((c) => {
        const weekly = weeklyText(c.weekly, device, fmtDate(c.weekly?.after_from));
        return (<li key={c.key} style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '14px 16px', background: 'var(--surface)' }}>
          <b style={{ fontSize: 18 }}>{c.label}</b>
          <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>Live since {fmtDate(c.live)}{c.note ? `: ${c.note}` : ''}.</p>
          <p style={{ ...BIG.body, margin: '10px 0 0', padding: '10px 14px', background: c.check.ready ? 'var(--ok-soft)' : 'var(--info-soft)', borderRadius: 8 }}>
            <b>{checkText(c.check)}</b>{' '}<Link href={`/cro?tab=experiments&brand=${brand}`}>Open Experiments</Link>
          </p>
          {weekly ? <p style={{ ...BIG.body, margin: '10px 0 0' }}>{weekly}</p> : null}
          <div className="row" style={{ gap: 10, marginTop: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <span style={BIG.note}>Marked by {c.by} on {fmtZoned(c.at, storeTimezone(brand))}.</span>
            <MarkButton brand={brand} body={{ key: c.key, state: 'undone' }} done="Mark removed. The check in Experiments stays until you delete it there." onSaved={onSaved}>Undo</MarkButton>
          </div>
        </li>);
      })}</ul>
      <p style={{ ...BIG.note, margin: '14px 0 0' }}>A before and after is not a fair test: the Christmas weeks, sales and ads change sales too. The CRO change log shows what else changed. Changes made in a normal month give a clearer answer.</p>
    </Card>);
}

/** Our homepage's own figures for one device at a time. */
function OurNumbers({ figures }) {
    const [device, setDevice] = useState('mobile');
    if (!figures) return <CroEmpty icon="inbox" title="No homepage figures yet">They are read once a week with the homepages. The reason is under Updates.</CroEmpty>;
    const f = homepageFigures(figures, device);
    const c = figures.clarity;
    const sub = `GA4, US visitors, ${fmtDate(figures.period.from)} – ${fmtDate(figures.period.to)}${c ? `. Clarity, ${fmtDate(c.from)} – ${fmtDate(c.to)} (${c.days} day${c.days === 1 ? '' : 's'})` : ''}.`;
    return (<Card title="Our homepage in numbers" sub={sub} actions={<Seg label="Device" options={HOMEPAGE_DEVICES} value={device} onChange={setDevice}/>}>
      <div className="vj-steps" role="list">
        <div className="vj-step" role="listitem" title="Of the visits that started on the homepage, the share that ordered (GA4 transactions per visit)">
          <span className="muted xs">Visits starting here that order</span><b className="num">{shareText(f.homeRate, 1)}</b>
          <span className="muted xs">whole store {shareText(f.storeRate, 1)}{f.homeVisits !== null ? ` · ${fmtInt(f.homeVisits)} visits` : ''}</span></div>
        <div className="vj-step" role="listitem" title="How far down the homepage visitors scrolled, on average (Clarity)">
          <span className="muted xs">Scrolled, on average</span><b className="num">{f.scroll === null ? '—' : `${Math.round(f.scroll)}%`}</b>
          <span className="muted xs">of the page{f.clarityVisits ? ` · ${fmtInt(f.clarityVisits)} Clarity visits` : ''}</span></div>
        <div className="vj-step" role="listitem" title="Visits that left the homepage and came straight back (Clarity)">
          <span className="muted xs">Came straight back</span><b className="num">{shareText(f.quickBacks)}</b></div>
        <div className="vj-step" role="listitem" title="Visits where a script on the homepage failed, often an app or a tracking tag (Clarity)">
          <span className="muted xs">Script error</span><b className="num">{shareText(f.scriptErrors)}</b></div>
      </div>
      <h3 className="mt-16" style={{ fontSize: 15, margin: '16px 0 6px' }}>Where visitors go next</h3>
      {f.next.length ? (<div className="table-wrap"><table className="t compact">
        <thead><tr><th>Page opened after the homepage</th><th className="r">Share</th><th className="r hide-sm">Page views</th></tr></thead>
        <tbody>{f.next.map((p) => (<tr key={p.path}>
          <td style={{ maxWidth: 360 }}><div className="ellipsis" title={p.path}>{p.path}</div></td>
          <td className="r num">{shareText(p.share)}</td>
          <td className="r num hide-sm">{fmtInt(p.views)}</td>
        </tr>))}</tbody>
      </table></div>) : <div className="muted small">GA4 has no next pages for this device.</div>}
      <div className="muted xs mt-8">GA4 shows which page visitors opened next, not which homepage link they pressed; Clarity&rsquo;s heatmap (Page attention) shows that.</div>
    </Card>);
}

/** Every site's sections top to bottom: side by side on a computer, one at a time on a phone. */
function SideBySide({ sites }) {
    const [pick, setPick] = useState(sites[0].site);
    const picked = sites.find((s) => s.site === pick) ?? sites[0];
    return (<Card title="Homepages, top to bottom"
      sub="Read once a week from each public homepage. New and Changed compare with the read before. A section that stays week after week is probably working for that brand.">
      <div className="hide-sm" style={COLUMNS}>{sites.map((s) => <SiteColumn key={s.site} s={s}/>)}</div>
      <div className="only-sm">
        <select className="select" aria-label="Brand" value={picked.site} onChange={(e) => setPick(e.target.value)} style={{ width: '100%', marginBottom: 12 }}>
          {sites.map((s) => <option key={s.site} value={s.site}>{s.is_ours ? `${s.site} (ours)` : s.site}</option>)}
        </select>
        <SiteColumn s={picked}/>
      </div>
    </Card>);
}

function SiteColumn({ s }) {
    const status = HOMEPAGE_STATUS[s.status];
    return (<div style={{ minWidth: 0 }}>
      <div className="row" style={{ gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
        <a className="strong" href={s.url} target="_blank" rel="noopener noreferrer">{s.site}</a>
        {s.is_ours ? <Pill tone="ok">Ours</Pill> : null}
      </div>
      <div className="muted xs">{s.week_start ? `Week of ${fmtDate(s.week_start)}` : 'Not read yet'}</div>
      {status ? <div className="muted small mt-8">{status}{s.message ? ` ${s.message}` : ''}</div> : null}
      <ol style={{ listStyle: 'none', padding: 0, margin: '10px 0 0', display: 'flex', flexDirection: 'column', gap: 8 }}>
        {s.sections.map((x, i) => <SectionItem key={x.id} x={x} n={i + 1}/>)}
      </ol>
      {s.removed.length ? <div className="muted xs mt-8">Gone since {fmtDate(s.compared_with)}: {s.removed.map((r) => r.headings[0] ?? sectionName(r)).join(', ')}</div> : null}
    </div>);
}

function SectionItem({ x, n }) {
    const name = sectionName(x);
    const heads = x.headings.filter((h) => h !== name).slice(0, 2);
    const mark = MARK[x.mark];
    return (<li style={{ border: '1px solid var(--line-2)', borderRadius: 10, padding: '8px 10px', background: x.role === 'top_bar' ? 'var(--surface-2)' : undefined }}>
      <div className="row" style={{ gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
        <span className="muted xs num">{x.role === 'top_bar' ? '' : n}</span><b className="small">{name}</b>
        {mark ? <Pill tone={mark.tone}>{mark.label}</Pill> : null}
      </div>
      {x.role === 'top_bar' ? <div className="small">{x.text}</div> : null}
      {heads.length ? <div className="small">{heads.join(' · ')}</div> : null}
      {x.buttons.length ? <div className="muted xs">{x.buttons.slice(0, 3).join(' · ')}</div> : null}
      {x.prices.length ? <div className="muted xs num">{x.prices.slice(0, 4).join(' · ')}</div> : null}
      {!heads.length && !x.buttons.length && x.role !== 'top_bar' ? <div className="muted xs">{x.images ? `${x.images} picture${x.images === 1 ? '' : 's'}, no words` : x.text.slice(0, 90)}</div> : null}
    </li>);
}

/** Offers calendar (owner, 12 Dec 2026): what each homepage offered, week by week. Its request is made only when the
 * card is opened (light pages rule), so the page itself still makes one request on open. */
function OffersCalendar({ brand }) {
    const [open, setOpen] = useState(false);
    const q = useApi(open ? `/cro/homepage-offers${qs({ brand })}` : null);
    const sub = 'What each homepage offered, week by week, from the weekly read. Only what the homepage shows: offers in the cart, emails or pop-ups are not seen.';
    if (!open)
        return (<Card title="Offers calendar" sub={sub}><Button icon="calendar" onClick={() => setOpen(true)}>Show offers calendar</Button></Card>);
    return (<Card title="Offers calendar" sub={sub}>
      <CroGate query={q}>
        {(d) => (<>
          {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title="Offers calendar.">{msg}</Notice>)}
          {offersCompareText(d.compare) ? <div className="small" style={{ marginBottom: 12 }}><b>Week of {fmtDate(d.compare.week)}:</b> {offersCompareText(d.compare)}</div> : null}
          {d.sites.length ? <OffersTable d={d}/> : <CroEmpty icon="calendar" title="No offers yet">The calendar fills week by week.</CroEmpty>}
        </>)}
      </CroGate>
    </Card>);
}

function OffersTable({ d }) {
    const [pick, setPick] = useState(d.sites[0].site);
    const picked = d.sites.find((s) => s.site === pick) ?? d.sites[0];
    const shown = d.weeks.filter((w) => d.sites.some((s) => s.cells[w])).reverse(); // newest week first
    if (!shown.length)
        return <CroEmpty icon="calendar" title="No weeks read yet">The calendar fills week by week.</CroEmpty>;
    return (<>
      <div className="hide-sm table-wrap"><table className="t compact">
        <thead><tr><th>Brand</th>{shown.map((w) => <th key={w}>{fmtDay(w)}</th>)}</tr></thead>
        <tbody>{d.sites.map((s) => (<tr key={s.site}>
          <td className="strong" style={{ whiteSpace: 'nowrap' }}>{s.site}{s.is_ours ? <> <Pill tone="ok">Ours</Pill></> : null}</td>
          {shown.map((w) => <td key={w} style={{ minWidth: 150, verticalAlign: 'top' }}><OfferCell cell={s.cells[w]}/></td>)}
        </tr>))}</tbody>
      </table></div>
      <div className="only-sm">
        <select className="select" aria-label="Brand for offers" value={picked.site} onChange={(e) => setPick(e.target.value)} style={{ width: '100%', marginBottom: 12 }}>
          {d.sites.map((s) => <option key={s.site} value={s.site}>{s.is_ours ? `${s.site} (ours)` : s.site}</option>)}
        </select>
        <ol style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 8 }}>
          {shown.map((w) => (<li key={w} style={{ border: '1px solid var(--line-2)', borderRadius: 10, padding: '8px 10px' }}>
            <div className="muted xs">Week of {fmtDate(w)}</div><OfferCell cell={picked.cells[w]}/>
          </li>))}
        </ol>
      </div>
    </>);
}

function OfferCell({ cell }) {
    if (!cell)
        return <span className="muted xs">Not read</span>;
    if (cell.status !== 'read')
        return <span className="muted xs">{cell.status === 'refused' ? 'Refused' : 'Could not be read'}</span>;
    if (!cell.offers)
        return <span className="muted xs">Offers not read yet</span>;
    const lines = offerLines(cell.offers);
    const tags = offerTags(cell.offers);
    if (!lines.length && !tags.length)
        return <span className="muted xs">No offer shown</span>;
    return (<div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      {lines.map((l, i) => <div key={l} className={i ? 'muted xs' : 'small strong'}>{l}</div>)}
      {tags.length ? <div className="row" style={{ gap: 4, flexWrap: 'wrap', marginTop: 2 }}>{tags.map((t) => <Pill key={t} tone="neutral">{t}</Pill>)}</div> : null}
    </div>);
}

/** "From the competitor list": the store's direct competitors with a website, to add with one press. */
function Suggestions({ suggest, shown, full, onAdd }) {
    if (suggest.off) return <div className="muted small mt-16">{suggest.off}</div>;
    const left = suggest.brands.filter((b) => !shown.includes(b.site));
    const empty = !suggest.brands.length ? 'No direct competitor has a website yet.' : !left.length ? 'All of them are already watched.' : null;
    return (<div className="mt-16">
      <div className="muted xs">Direct competitors with a website{suggest.no_website ? `; ${suggest.no_website} still have none (add it in CRO › Competitors, Edit list)` : ''}:</div>
      <div className="row" style={{ gap: 8, flexWrap: 'wrap', marginTop: 6 }}>
        {left.map((b) => (<button key={b.site} type="button" className="chip" disabled={full} title={`Watch ${b.site}`} onClick={() => onAdd(b.site)}>+ {b.name}</button>))}
        {empty ? <span className="muted small">{empty}</span> : null}
      </div>
    </div>);
}

/** The brands watched for this store: add or remove websites, then save. */
function WatchList({ brand, watch, onSaved }) {
    const toast = useToast();
    const [list, setList] = useState(null);
    const [typed, setTyped] = useState('');
    const [saving, setSaving] = useState(false);
    const [suggest, setSuggest] = useState(null);
    const [asking, setAsking] = useState(false);
    const canChange = useChangeable('cro');
    const shown = list ?? watch.sites;
    const full = shown.length >= watch.max;
    const fromList = async () => {
        setAsking(true);
        try {
            setSuggest(await api.get(`/cro/homepage-sites/suggest${qs({ brand })}`));
        } catch (e) {
            toast.error(e);
        } finally {
            setAsking(false);
        }
    };
    const add = () => {
        const v = typed.trim();
        if (!v || shown.includes(v) || shown.length >= watch.max) return;
        setList([...shown, v]);
        setTyped('');
    };
    const save = async () => {
        setSaving(true);
        try {
            await api.put(`/cro/homepage-sites${qs({ brand })}`, { sites: shown });
            toast.ok('Brands saved. They are read with the next weekly read.');
            setList(null);
            onSaved();
        } catch (e) {
            toast.error(e);
        } finally {
            setSaving(false);
        }
    };
    const who = watch.saved ? `Saved${watch.updated_by ? ` by ${watch.updated_by}` : ''}${watch.updated_at ? ` on ${fmtDate(String(watch.updated_at).slice(0, 10))}` : ''}.` : 'A suggested list until the team saves one.';
    return (<Card title="Brands we watch" sub={`At most ${watch.max}, as websites (for example brooklinen.com). ${who}`}>
      <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
        {shown.map((s) => (canChange ? <button key={s} type="button" className="chip" title={`Stop watching ${s}`} onClick={() => setList(shown.filter((x) => x !== s))}>{s} ✕</button>
            : <span key={s} className="chip">{s}</span>))}
        {!shown.length ? <span className="muted small">No brands watched.</span> : null}
      </div>
      {canChange ? <div className="row mt-16" style={{ gap: 8, flexWrap: 'wrap' }}>
        <input className="input" style={{ flex: '1 1 200px' }} placeholder="Add a website" value={typed} aria-label="Add a website"
          onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') add(); }} disabled={shown.length >= watch.max}/>
        <Button icon="plus" onClick={add} disabled={!typed.trim() || shown.length >= watch.max}>Add</Button>
        <Button icon="users" loading={asking} onClick={fromList}>From the competitor list</Button>
        <Button variant="primary" loading={saving} onClick={save} disabled={list === null}>Save</Button>
      </div> : null}
      {suggest ? <Suggestions suggest={suggest} shown={shown} full={full} onAdd={(site) => setList([...shown, site])}/> : null}
    </Card>);
}
