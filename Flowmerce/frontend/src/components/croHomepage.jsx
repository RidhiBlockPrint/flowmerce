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
 * then asks the same address every 5 seconds only while Claude is writing. "Quick fixes for our homepage" and the
 * plainer page (owner, 14 Dec 2026: "user friendly karo"): what to do first, figures with what they mean, the parts of
 * each homepage folded away and named in plain words; the checks are lib/cro.js homepageChecks, from the same answer.
 * "Check again now" (owner, 18 Dec 2026) posts /api/cro/homepage-ideas/check when pressed: our own homepage only. */
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDate, fmtDay, fmtInt, fmtZoned } from '../lib/format';
import { HOMEPAGE_DEVICES, HOMEPAGE_STATUS, IDEA_CONFIDENCE, attentionEmpty, checkText, claudeIdeasByMark, gapCount, ideasFirst, gapsText, homepageChecks, homepageFigures, ideaFigureText, ideaMeasureText, ideasByMark, ideasMadeText, linkedFrom, offerLines, offersCompareText, offerTags, orderRateVerdict, pageName, pricesText, sectionName, shareText, signalWhere, storeTimezone, todayIn, topStripText, weeklyText } from '../lib/cro';
import { ClarityLinks } from './croAttention';
import { Icon } from './Icon';
import { InfoMark } from './croOverview';
import { CroEmpty, CroGate } from './cro';
import { Notice } from './notices';
import { useToast } from './overlays';
import { Button, Card } from './ui';

const NOTE_TITLE = { switch: 'Homepage read.', brands: 'No brands watched.', ga4: 'GA4 figures missing.', clarity: 'Clarity figures still few.', gaps: 'Nothing to compare yet.', ideas: 'Claude’s ideas not made.' };
const MARK = { new: { tone: 'accent', label: 'New' }, changed: { tone: 'info', label: 'Changed' } };
const COLUMNS = { display: 'grid', gridAutoFlow: 'column', gridAutoColumns: 'minmax(230px, 1fr)', gap: 14, overflowX: 'auto', padding: '4px 2px 8px' };

/** CRO > Homepage ideas: one request, when opened. */
export function HomepageIdeas({ brand }) {
    const q = useApi(`/cro/homepage-ideas${qs({ brand })}`);
    return (<CroGate query={q}>
      {(d) => (<>
        {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
        <QuickFixes sites={d.sites} brand={brand} on={d.switched_on} onSaved={q.reload}/>
        <ClaudeIdeas ideas={d.ideas} marks={d.marks} brand={brand} onSaved={q.reload}/>
        <ChangesMade changes={d.changes} brand={brand} onSaved={q.reload}/>
        <TheyDoWeDont gaps={d.gaps} marks={d.marks} brand={brand} onSaved={q.reload}/>
        <VisitorsGo attention={d.attention} figures={d.figures}/>
        <OurNumbers figures={d.figures}/>
        {d.sites.length ? <SideBySide sites={d.sites} brand={brand}/> : null}
        <OffersCalendar brand={brand}/>
        <WatchList brand={brand} watch={d.watch} onSaved={q.reload}/>
      </>)}
    </CroGate>);
}

/** "Quick fixes for our homepage" (owner, 14 Dec 2026): Flowmerce's own three checks on our newest read, first on the
 * page because each one is a small change the team can make today, with when it was read (owner, 18 Dec 2026: "is this
 * old?"). When our homepage was not read, the reason shows with "Check again now". */
function QuickFixes({ sites, brand, on, onSaved }) {
    const ours = sites.find((s) => s.is_ours);
    const fixes = homepageChecks(ours, todayIn(storeTimezone(brand)));
    if (!ours || (!fixes && !on)) return null;
    return (<Card>
      <h2 style={BIG.h2}>Quick fixes for our homepage <InfoMark text="Flowmerce checks three things every week, at no cost: words and a button on the main photo, one offer instead of several, and no words from a season that is over. The part numbers match “Each homepage, part by part” below."/></h2>
      <p style={BIG.lead}>{!fixes ? `${HOMEPAGE_STATUS[ours.status]} ${ours.message ?? ''}` : `${fixes.length ? `${fixes.length} to fix` : 'Nothing to fix'} · last checked ${fmtZoned(ours.read_at, storeTimezone(brand))}`}</p>
      {on ? <CheckAgain brand={brand} onSaved={onSaved}/> : null}
      {fixes?.length ? <ol style={{ ...LIST, marginTop: 16 }}>{fixes.map((x) => (<li key={x.key} style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '14px 16px', background: 'var(--warn-soft)' }}>
        <b style={{ fontSize: 18 }}>{x.title}</b>
        <p style={{ ...BIG.body, margin: '6px 0 0' }}><b>Page:</b> <a href={ours.url || `https://${ours.site}/`} target="_blank" rel="noopener noreferrer">Homepage · {ours.site} <Icon name="external" size="sm"/></a></p>
        <div style={{ ...BIG.body, margin: '6px 0 0' }}><b>Where:</b>
          <ul style={{ ...LIST, gap: 4, marginTop: 4 }}>{x.where.map((w) => (<li key={w.place} style={{ color: 'var(--ink-2)', overflowWrap: 'anywhere' }}>
            &bull; <b style={{ color: 'var(--ink)' }}>{w.place}</b>{w.said.length === 1 ? `: ${w.quoted ? `“${w.said[0]}”` : w.said[0]}` : w.said.length ? ':' : ''}
            {w.said.length > 1 ? w.said.map((q) => <div key={q} style={{ paddingLeft: 18 }}>{w.quoted ? `“${q}”` : q}</div>) : null}
          </li>))}</ul>
        </div>
        <p style={{ ...BIG.body, margin: '10px 0 0', padding: '10px 14px', background: 'var(--surface)', borderRadius: 8 }}><b>What to do:</b> {x.todo}</p>
      </li>))}</ol> : null}
    </Card>);
}

/** "Check again now": reads our own homepage at once, so a fix shows without waiting for the weekly read. */
function CheckAgain({ brand, onSaved }) {
    const toast = useToast();
    const canChange = useChangeable('cro');
    const [busy, setBusy] = useState(false);
    const press = async () => {
        setBusy(true);
        try {
            await api.post(`/cro/homepage-ideas/check${qs({ brand })}`);
            toast.ok('Homepage checked. This list is now up to date.');
            onSaved();
        } catch (e) {
            toast.error(e);
        } finally {
            setBusy(false);
        }
    };
    return (<div className="row" style={{ gap: 12, marginTop: 12, flexWrap: 'wrap', alignItems: 'center' }}>
      {canChange ? <Button icon="refresh" onClick={press} loading={busy} disabled={busy} style={BTN}>{busy ? 'Checking…' : 'Check again now'}</Button> : null}
      <span style={BIG.body}>Checked every Tuesday.{canChange ? ' Fixed something? Check again now.' : ''}</span>
    </div>);
}

/** "They do it, we don't" (owner, 12 Dec 2026): ten things a homepage can do to sell, ours against the brands read this
 * week, what they show and we don't first. Every tick keeps the words it came from, under "See the words". */
// Large, plain type on purpose (owner, 12 Dec 2026: the small 11-12 px text was too hard to read).
const BIG = { h2: { fontSize: 21, fontWeight: 650, margin: 0 }, h3: { fontSize: 17, fontWeight: 650, margin: '22px 0 10px' },
    lead: { fontSize: 16, lineHeight: 1.5, margin: '6px 0 0', color: 'var(--ink-2)' }, body: { fontSize: 15, lineHeight: 1.55 },
    note: { fontSize: 15, lineHeight: 1.5, color: 'var(--muted)' } };
const BTN = { fontSize: 15, height: 38, padding: '0 16px' }; // the marks' buttons, as large as the card's text
const LIST = { listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 12 };
const CHIP = { fontSize: 15, height: 34, padding: '0 14px' };

/** Phones / Computers, as the shared Seg but at the page's readable size (the shared one is 12 px). */
function DeviceSwitch({ value, onChange }) {
    return (<div className="seg" role="group" aria-label="Device" style={{ flexWrap: 'wrap', maxWidth: '100%' }}>
      {HOMEPAGE_DEVICES.map((o) => (<button key={o.key} type="button" aria-pressed={o.key === value} onClick={() => onChange(o.key)} style={{ fontSize: 15, height: 34, padding: '0 14px' }}>{o.label}</button>))}
    </div>);
}

/** The shared Pill's look at a readable size (the shared one is 11.5 px). */
function Tag({ tone = 'neutral', children }) {
    return <span className={`pill ${tone}`} style={{ fontSize: 15, height: 28, padding: '0 11px' }}>{children}</span>;
}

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
    const { scroll, next } = homepageFigures(figures, device);
    const label = device === 'mobile' ? 'phones' : 'computers';
    // Until the parts are linked (the next weekly read), GA4's next pages alone still answer "where do they go".
    const plain = empty && next.length ? next : null;
    const anyNext = HOMEPAGE_DEVICES.some((o) => homepageFigures(figures, o.key).next.length);
    return (<Card>
      <div className="row" style={{ gap: 12, flexWrap: 'wrap', alignItems: 'flex-start' }}>
        <div style={{ flex: '1 1 320px' }}>
          <h2 style={BIG.h2}>Where our homepage visitors go <InfoMark text="The pages people open most after our homepage, and the parts of our homepage that link to them."/></h2>
        </div>
        {!empty || (empty && anyNext) ? <DeviceSwitch value={device} onChange={setDevice}/> : null}
      </div>
      {empty && !anyNext ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>{empty}</p> : null}
      {empty && anyNext && !plain ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>GA4 has no pages opened after the homepage on {label}.</p> : null}
      {plain ? (<>
        <h3 style={BIG.h3}>Pages opened next on {label}</h3>
        <ol style={{ ...LIST, gap: 8 }}>{plain.map((p) => (<li key={p.path} className="row" style={{ ...BIG.body, gap: 12, justifyContent: 'space-between', border: '1px solid var(--line)', borderRadius: 10, padding: '10px 14px' }}>
          <span style={{ minWidth: 0, overflowWrap: 'anywhere' }}>{pageName(p.path)}</span><b>{shareText(p.share)}</b>
        </li>))}</ol>
        <p style={{ ...BIG.note, margin: '10px 0 0' }}>Which parts of our homepage link to each page fills in after the next weekly read.</p>
      </>) : null}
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
    const { top, more } = ideasFirst(toTry);
    const made = ideasMadeText(ideas, ideas.made_at ? fmtZoned(ideas.made_at, storeTimezone(brand)) : '');
    return (<Card>
      <h2 style={BIG.h2}>Ideas for this week {ideas.made_at ? <InfoMark text="Claude's ideas for our homepage. Each one quotes what other brands really show and one of our own figures; ideas that could not be checked are left out."/> : null}</h2>
      {!ideas.made_at ? <p style={BIG.lead}>No ideas from Claude yet. They come each week after the homepages are read{canChange ? <>, or press &ldquo;Make new ideas&rdquo;</> : null}.</p> : null}
      {ideas.made_at && !ideas.items.length ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>No idea passed the check this time.</p> : null}
      {ideas.made_at && ideas.items.length && !toTry.length && !notForUs.length ? <p style={{ ...BIG.body, margin: '14px 0 0', color: 'var(--ink-2)' }}>Every idea is marked. The ones we did are under &ldquo;Changes we made&rdquo;.</p> : null}
      {top.length ? <ol style={{ ...LIST, marginTop: 16 }}>{top.map((x) => <ClaudeIdeaRow key={x.key} x={x} brand={brand} onSaved={onSaved}/>)}</ol> : null}
      {more.length ? (<details style={{ marginTop: 14 }}>
        <summary style={{ fontSize: 15, cursor: 'pointer', color: 'var(--ink-2)' }}>More ideas ({more.length})</summary>
        <ol style={{ ...LIST, marginTop: 10 }}>{more.map((x) => <ClaudeIdeaRow key={x.key} x={x} brand={brand} onSaved={onSaved}/>)}</ol>
      </details>) : null}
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
        <span style={{ fontSize: 15, fontWeight: 600, color: `var(--${sure.tone === 'neutral' ? 'ink-2' : sure.tone})`, background: `var(--${sure.tone === 'neutral' ? 'surface-3' : `${sure.tone}-soft`})`, borderRadius: 999, padding: '3px 12px' }}>{sure.label}</span>
      </div>
      {x.where ? <p style={{ ...BIG.body, margin: '6px 0 0', color: 'var(--ink-2)' }}>Where: {x.where}</p> : null}
      <p style={{ ...BIG.body, margin: '10px 0 0', padding: '10px 14px', background: 'var(--surface-3)', borderRadius: 8 }}><b>What to change:</b> {x.change}</p>
      <details style={{ marginTop: 10 }}>
        <summary style={{ fontSize: 15, cursor: 'pointer', color: 'var(--ink-2)' }}>Why this helps</summary>
        <p style={{ ...BIG.body, margin: '8px 0 0' }}>{x.why}</p>
        <ul style={{ ...LIST, gap: 4, marginTop: 6 }}>{x.figures.map((f) => <li key={f.name} style={{ ...BIG.body, color: 'var(--ink-2)' }}>&bull; {ideaFigureText(f.name, f.value)}</li>)}</ul>
        <p style={{ ...BIG.body, margin: '10px 0 0' }}><b>How we&rsquo;ll know:</b> {ideaMeasureText(x.measure)}</p>
        {x.confidence_why ? <p style={{ ...BIG.note, margin: '6px 0 0' }}>{sure.label}: {x.confidence_why}</p> : null}
        <p style={{ ...BIG.body, margin: '10px 0 0' }}><b>What other brands wrote ({x.evidence.length}):</b></p>
        <ul style={{ ...LIST, gap: 8, marginTop: 6 }}>{x.evidence.map((e, n) => (<li key={`${e.site}-${n}`} style={{ ...BIG.body, borderLeft: '3px solid var(--line)', paddingLeft: 12 }}>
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
        <span style={{ fontSize: 15, fontWeight: 600, color: 'var(--warn)', background: 'var(--warn-soft)', borderRadius: 999, padding: '3px 12px' }}>{gapCount(r, read)}</span>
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
      <h2 style={BIG.h2}>Changes we made <InfoMark text="Each change is checked for 14 days against the 14 days before it."/></h2>
      <p style={BIG.lead}>Did our homepage changes work?</p>
      <div style={{ marginTop: 14 }}><DeviceSwitch value={device} onChange={setDevice}/></div>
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

/** Our homepage's own figures for one device at a time, each with what it means. The pages opened next are in "Where
 * our homepage visitors go" above, so they are not repeated here. */
function OurNumbers({ figures }) {
    const [device, setDevice] = useState('mobile');
    if (!figures) return <CroEmpty icon="inbox" title="No homepage figures yet">They are read once a week with the homepages. The reason is under Updates.</CroEmpty>;
    const f = homepageFigures(figures, device);
    const c = figures.clarity;
    const tiles = [
        { key: 'order', label: 'Conversion rate', value: shareText(f.homeRate, 1),
            meaning: f.homeRate === null ? 'Not known yet.' : `Of the sessions that start on our homepage${f.homeVisits !== null ? ` (${fmtInt(f.homeVisits)})` : ''}.${f.storeRate ? ` The whole store: ${shareText(f.storeRate, 1)}. ${orderRateVerdict(f.homeRate, f.storeRate)}` : ''}` },
        { key: 'scroll', label: 'How much of the page people see', value: f.scroll === null ? '—' : `${Math.round(f.scroll)}%`,
            meaning: f.scroll === null ? 'Not known yet.' : f.scroll < 50 ? `The average visitor sees only the top ${Math.round(f.scroll)}% of the page, so put what matters most near the top.` : `The average visitor sees the top ${Math.round(f.scroll)}% of the page.` },
        { key: 'back', label: 'Came straight back', value: shareText(f.quickBacks),
            meaning: f.quickBacks === null ? 'Not known yet.' : 'Sessions that opened a page from the homepage and came straight back: the page was not what they expected.' },
        { key: 'errors', label: 'Sessions with a broken script', value: shareText(f.scriptErrors),
            meaning: f.scriptErrors === null ? 'Not known yet.' : 'A script (usually an app or a tracking code) failed on the homepage. If this is high, ask the developer to check the apps on the homepage.' },
    ];
    return (<Card>
      <div className="row" style={{ gap: 12, flexWrap: 'wrap', alignItems: 'flex-start' }}>
        <div style={{ flex: '1 1 320px' }}>
          <h2 style={BIG.h2}>Our homepage in numbers</h2>
          <p style={BIG.lead}>Our homepage, on {device === 'mobile' ? 'phones' : 'computers'}</p>
        </div>
        <DeviceSwitch value={device} onChange={setDevice}/>
      </div>
      <ul style={{ ...LIST, marginTop: 16, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: 12 }}>{tiles.map((t) => (<li key={t.key} style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '14px 16px' }}>
        <div style={{ ...BIG.body, color: 'var(--ink-2)' }}>{t.label}</div>
        <div style={{ fontSize: 28, fontWeight: 700, margin: '4px 0 6px' }}>{t.value}</div>
        <div style={BIG.body}>{t.meaning}</div>
      </li>))}</ul>
      <p style={{ ...BIG.note, margin: '14px 0 0' }}>From GA4 (US visitors, {fmtDate(figures.period.from)} to {fmtDate(figures.period.to)}){c ? ` and Clarity (${fmtDate(c.from)} to ${fmtDate(c.to)}, ${c.days} day${c.days === 1 ? '' : 's'}${f.clarityVisits ? `, ${fmtInt(f.clarityVisits)} visits` : ''})` : ''}.</p>
    </Card>);
}

/** Every site's parts top to bottom, folded until opened (it is the detail behind the cards above): side by side on a
 * computer, one at a time on a phone. The data is already in the page's one answer, so opening asks nothing. */
function SideBySide({ sites, brand }) {
    const [open, setOpen] = useState(false);
    const [pick, setPick] = useState(sites[0].site);
    const picked = sites.find((s) => s.site === pick) ?? sites[0];
    return (<Card>
      <h2 style={BIG.h2}>Each homepage, part by part <InfoMark text="Our homepage and the brands we watch, from top to bottom, as read this week. “New” and “Changed” compare with the week before; a part a brand keeps week after week is probably working for them."/></h2>
      {!open ? <div style={{ marginTop: 14 }}><Button icon="eye" onClick={() => setOpen(true)} style={BTN}>Show the homepages</Button></div> : (<>
        <div className="hide-sm" style={{ ...COLUMNS, marginTop: 14 }}>{sites.map((s) => <SiteColumn key={s.site} s={s} brand={brand}/>)}</div>
        <div className="only-sm" style={{ marginTop: 14 }}>
          <select className="select" aria-label="Brand" value={picked.site} onChange={(e) => setPick(e.target.value)} style={{ width: '100%', marginBottom: 12, fontSize: 15 }}>
            {sites.map((s) => <option key={s.site} value={s.site}>{s.is_ours ? `${s.site} (ours)` : s.site}</option>)}
          </select>
          <SiteColumn s={picked} brand={brand}/>
        </div>
        <div style={{ marginTop: 10 }}><Button onClick={() => setOpen(false)} style={BTN}>Hide the homepages</Button></div>
      </>)}
    </Card>);
}

function SiteColumn({ s, brand }) {
    const status = HOMEPAGE_STATUS[s.status];
    return (<div style={{ minWidth: 0 }}>
      <div className="row" style={{ gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
        <a href={s.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 17, fontWeight: 650 }}>{s.site}</a>
        {s.is_ours ? <Tag tone="ok">Ours</Tag> : null}
      </div>
      <div style={BIG.note}>{s.read_at ? `Last read ${fmtZoned(s.read_at, storeTimezone(brand))}` : 'Not read yet'}</div>
      {status ? <div style={{ ...BIG.body, marginTop: 8, color: 'var(--ink-2)' }}>{status}{s.message ? ` ${s.message}` : ''}</div> : null}
      <ol style={{ listStyle: 'none', padding: 0, margin: '10px 0 0', display: 'flex', flexDirection: 'column', gap: 8 }}>
        {s.sections.map((x, i) => <SectionItem key={x.id} x={x} n={i + 1}/>)}
      </ol>
      {s.removed.length ? <div style={{ ...BIG.note, marginTop: 8 }}>Taken off since {fmtDate(s.compared_with)}: {s.removed.map((r) => r.headings[0] ?? sectionName(r)).join(', ')}</div> : null}
    </div>);
}

/** One part: its number, plain name and marks, then what it says (the strip at the top as one line, repeats dropped). */
function SectionItem({ x, n }) {
    const name = sectionName(x);
    const strip = x.role === 'top_bar';
    const heads = x.headings.filter((h) => h !== name).slice(0, 2);
    const mark = MARK[x.mark];
    const prices = strip ? null : pricesText(x.prices);
    return (<li style={{ border: '1px solid var(--line-2)', borderRadius: 10, padding: '10px 12px', background: strip ? 'var(--surface-2)' : undefined }}>
      <div className="row" style={{ gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
        <span style={{ ...BIG.note, fontVariantNumeric: 'tabular-nums' }}>{n}</span><b style={{ fontSize: 15 }}>{name}</b>
        {mark ? <Tag tone={mark.tone}>{mark.label}</Tag> : null}
      </div>
      {strip ? <div style={{ ...BIG.body, marginTop: 4 }}>{topStripText(x.text)}</div> : null}
      {heads.length ? <div style={{ ...BIG.body, marginTop: 4 }}>{heads.join(' · ')}</div> : null}
      {!strip && x.buttons.length ? <div style={{ ...BIG.note, marginTop: 2 }}>Buttons: {x.buttons.slice(0, 3).join(' · ')}</div> : null}
      {prices ? <div style={{ ...BIG.note, marginTop: 2 }}>{prices}</div> : null}
      {!heads.length && !x.buttons.length && !strip ? <div style={{ ...BIG.note, marginTop: 2 }}>{x.images ? `${x.images} picture${x.images === 1 ? '' : 's'}, no words` : x.text.slice(0, 90)}</div> : null}
    </li>);
}

/** Offers calendar (owner, 12 Dec 2026): what each homepage offered, week by week. Its request is made only when the
 * card is opened (light pages rule), so the page itself still makes one request on open. */
function OffersCalendar({ brand }) {
    const [open, setOpen] = useState(false);
    const q = useApi(open ? `/cro/homepage-offers${qs({ brand })}` : null);
    const head = (<>
      <h2 style={BIG.h2}>Offers calendar <InfoMark text="Only what the homepage shows: offers in the cart, emails or pop-ups are not seen."/></h2>
      <p style={BIG.lead}>What each homepage offered, week by week</p>
    </>);
    if (!open)
        return (<Card>{head}<div style={{ marginTop: 14 }}><Button icon="calendar" onClick={() => setOpen(true)} style={BTN}>Show offers calendar</Button></div></Card>);
    return (<Card>{head}<div style={{ marginTop: 14 }}>
      <CroGate query={q}>
        {(d) => (<>
          {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title="Offers calendar.">{msg}</Notice>)}
          {offersCompareText(d.compare) ? <div style={{ ...BIG.body, marginBottom: 12 }}><b>Week of {fmtDate(d.compare.week)}:</b> {offersCompareText(d.compare)}</div> : null}
          {d.sites.length ? <OffersTable d={d}/> : <CroEmpty icon="calendar" title="No offers yet">The calendar fills week by week.</CroEmpty>}
        </>)}
      </CroGate>
    </div></Card>);
}

function OffersTable({ d }) {
    const [pick, setPick] = useState(d.sites[0].site);
    const picked = d.sites.find((s) => s.site === pick) ?? d.sites[0];
    const shown = d.weeks.filter((w) => d.sites.some((s) => s.cells[w])).reverse(); // newest week first
    if (!shown.length)
        return <CroEmpty icon="calendar" title="No weeks read yet">The calendar fills week by week.</CroEmpty>;
    return (<>
      <div className="hide-sm table-wrap"><table className="t compact">
        <thead><tr><th style={{ fontSize: 15 }}>Brand</th>{shown.map((w) => <th key={w} style={{ fontSize: 15 }}>{fmtDay(w)}</th>)}</tr></thead>
        <tbody>{d.sites.map((s) => (<tr key={s.site}>
          <td className="strong" style={{ whiteSpace: 'nowrap', fontSize: 15 }}>{s.site}{s.is_ours ? <> <Tag tone="ok">Ours</Tag></> : null}</td>
          {shown.map((w) => <td key={w} style={{ minWidth: 150, verticalAlign: 'top' }}><OfferCell cell={s.cells[w]}/></td>)}
        </tr>))}</tbody>
      </table></div>
      <div className="only-sm">
        <select className="select" aria-label="Brand for offers" value={picked.site} onChange={(e) => setPick(e.target.value)} style={{ width: '100%', marginBottom: 12 }}>
          {d.sites.map((s) => <option key={s.site} value={s.site}>{s.is_ours ? `${s.site} (ours)` : s.site}</option>)}
        </select>
        <ol style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 8 }}>
          {shown.map((w) => (<li key={w} style={{ border: '1px solid var(--line-2)', borderRadius: 10, padding: '8px 10px' }}>
            <div style={BIG.note}>Week of {fmtDate(w)}</div><OfferCell cell={picked.cells[w]}/>
          </li>))}
        </ol>
      </div>
    </>);
}

function OfferCell({ cell }) {
    if (!cell)
        return <span style={BIG.note}>Not read</span>;
    if (cell.status !== 'read')
        return <span style={BIG.note}>{cell.status === 'refused' ? 'Refused' : 'Could not be read'}</span>;
    if (!cell.offers)
        return <span style={BIG.note}>Offers not read yet</span>;
    const lines = offerLines(cell.offers);
    const tags = offerTags(cell.offers);
    if (!lines.length && !tags.length)
        return <span style={BIG.note}>No offer shown</span>;
    return (<div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      {lines.map((l, i) => <div key={l} style={i ? BIG.note : { fontSize: 15, fontWeight: 650 }}>{l}</div>)}
      {tags.length ? <div className="row" style={{ gap: 4, flexWrap: 'wrap', marginTop: 2 }}>{tags.map((t) => <Tag key={t}>{t}</Tag>)}</div> : null}
    </div>);
}

/** "From the competitor list": the store's direct competitors with a website, to add with one press. */
function Suggestions({ suggest, shown, full, onAdd }) {
    if (suggest.off) return <div style={{ ...BIG.body, marginTop: 16, color: 'var(--ink-2)' }}>{suggest.off}</div>;
    const left = suggest.brands.filter((b) => !shown.includes(b.site));
    const empty = !suggest.brands.length ? 'No direct competitor has a website yet.' : !left.length ? 'All of them are already watched.' : null;
    return (<div className="mt-16">
      <div style={BIG.note}>Direct competitors with a website{suggest.no_website ? `; ${suggest.no_website} still have none (add it in CRO › Competitors, Edit list)` : ''}:</div>
      <div className="row" style={{ gap: 8, flexWrap: 'wrap', marginTop: 6 }}>
        {left.map((b) => (<button key={b.site} type="button" className="chip" style={CHIP} disabled={full} title={`Watch ${b.site}`} onClick={() => onAdd(b.site)}>+ {b.name}</button>))}
        {empty ? <span style={BIG.note}>{empty}</span> : null}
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
    return (<Card>
      <h2 style={BIG.h2}>Brands we watch</h2>
      <p style={BIG.lead}>Up to {watch.max} websites, for example brooklinen.com.{canChange ? ' Press one to remove, then Save.' : ''} {who}</p>
      <div className="row" style={{ gap: 8, flexWrap: 'wrap', marginTop: 14 }}>
        {shown.map((s) => (canChange ? <button key={s} type="button" className="chip" style={CHIP} title={`Stop watching ${s}`} onClick={() => setList(shown.filter((x) => x !== s))}>{s} ✕</button>
            : <span key={s} className="chip" style={CHIP}>{s}</span>))}
        {!shown.length ? <span style={{ ...BIG.body, color: 'var(--ink-2)' }}>No brands watched yet{canChange ? ': add their websites below' : ''}.</span> : null}
      </div>
      {canChange ? <div className="row mt-16" style={{ gap: 8, flexWrap: 'wrap' }}>
        <input className="input" style={{ flex: '1 1 200px', fontSize: 15, height: 38 }} placeholder="Add a website" value={typed} aria-label="Add a website"
          onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') add(); }} disabled={shown.length >= watch.max}/>
        <Button icon="plus" onClick={add} disabled={!typed.trim() || shown.length >= watch.max} style={BTN}>Add</Button>
        <Button icon="users" loading={asking} onClick={fromList} style={BTN}>From the competitor list</Button>
        <Button variant="primary" loading={saving} onClick={save} disabled={list === null} style={BTN}>Save</Button>
      </div> : null}
      {suggest ? <Suggestions suggest={suggest} shown={shown} full={full} onAdd={(site) => setList([...shown, site])}/> : null}
    </Card>);
}
