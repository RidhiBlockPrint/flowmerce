'use client';
/*
 * Instagram > Calendar (owner, 17 Dec 2026; docs/plans/instagram-calendar.md): one month at a time
 * (GET /api/instagram/calendar?month=YYYY-MM, one request; the month is in the address so Back returns to it).
 *
 *   Posts     each post on its post date (the store's own day), coloured by purpose, a red edge when a step is late.
 *   All work  each open step on the day it is due, so the scripting day of a post going out later shows where it
 *             falls. A chip opens the post; from its step list each step links to the page where that work is done.
 *   Month / List   the grid, or the same posts as a list (easier on a phone).
 * Filters: purpose, format, pillar, step, person, late only. In All work, step, person and late pick steps; in Posts,
 * step keeps the posts whose step is still to do. A post moves by changing its date in the post (no dragging, by plan).
 * Under the grid: the month's purpose mix and, per brand, the share of posts with AI-made media (organic first).
 * Full access adds "New post" and a "+" on each day; View only sees the same calendar without them. For one brand with
 * a weekly series, Full access also has "Fill month" (instagramWeekSeries.jsx; owner, 18 Dec 2026).
 * Calmer cards (owner, 18 Dec 2026; docs/plans/instagram-post-panel.md, phase B), while INSTAGRAM_STAGE_PANEL is on:
 * each card shows the format, a short title, the stage (word and colour) and the initials of who has it, a red mark
 * only when late, the brand dot on All; colour means the stage, purpose and pillar stay filters. A day shows three
 * cards, then "+N more", which opens that day in place. On a phone the calendar opens as the list. Off: as before.
 * The Flowmerce look (owner, 21 Dec 2026; docs/plans/instagram-look.md, phase B), while INSTAGRAM_NEW_LOOK is on too:
 * cards also show the post's six step dots; the five filters sit behind one "Filters" button and show as chips once
 * chosen (one click clears one); "Late only" is a chip; in this month, past weeks with nothing open fold into one line;
 * a third view, Feed (instagramFeed.jsx), shows the month's feed as a profile grid; "This month" counts formats as
 * small figures. Still one request: everything comes from the month answer.
 * Edit and Remove (owner, 29 Dec 2026; docs/plans/instagram-work-page.md), while INSTAGRAM_WORK_PAGE is on: on each of the
 * calmer cards (when the pointer or the keyboard is on it) and on each row of the list; "Removed" lists the posts taken out.
 */
import { useEffect, useState } from 'react';
import { qs, useApi } from '../lib/api';
import { useApp, useChangeable } from '../lib/app';
import { useQueryChoice, useSearchParams } from '../lib/nav';
import { fmtDay } from '../lib/format';
import { FLAG_LABEL, FLAG_TONE, FORMAT_ICON, STAGE_LABEL, STAGE_ORDER, STAGE_SHORT, STEP_LABEL, IG_ROWS, aiLine, cardFacts, dayCards, dayEntries, filterPosts, labelOf, monthCountsLine, monthFormats, personName, purposeMix } from '../lib/instagram';
import { filterChips, foldLine, monthRows } from '../lib/instagramLook';
import { CardActions, RemovedPosts, useWorkPage } from './instagramCardActions';
import { MonthNav, WEEKDAYS, monthDays } from './calendar';
import { FeedView } from './instagramFeed';
import { FormatIcon, StepDots, useNewLook } from './instagramLook';
import { NewPostDialog } from './instagramPost';
import { NoPeopleNote } from './instagramPeople';
import { FillMonthButton } from './instagramWeekSeries';
import { IgError, useReloadAfterPost } from './instagramWork';
import { Icon } from './Icon';
import { BrandTag, Button, Card, Empty, LoadingBlock, Paged, Pill } from './ui';

const SHOWN_PER_DAY = 4;
const byPostTime = (a, b) => String(a.publish_at).localeCompare(String(b.publish_at));
// The width where globals.css shrinks the month grid (.lanecal, 760px): narrower, the calendar opens as the list.
const PHONE_QUERY = '(max-width: 760px)';
// Every stage a calendar card can show (archived posts are not on the calendar).
const CALENDAR_STAGES = [...STAGE_ORDER, 'posted', 'finished'];
const indiaMonth = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }).slice(0, 7);

export function CalendarPage({ brand }) {
    const [sp, setSp] = useSearchParams();
    const month = /^\d{4}-\d{2}$/.test(sp.get('month') ?? '') ? sp.get('month') : indiaMonth();
    // In the address, so a shared link opens the same calendar view (owner, 18 Dec 2026).
    const { me } = useApp();
    const stageCards = !(me?.pagesOff ?? []).includes('instagramStagePanel');
    // The new look redraws only the calmer calendar (plan 2.3); with the old chips it stays as it was.
    const look = useNewLook() && stageCards;
    const phone = usePhone();
    const [mode, setMode] = useQueryChoice('show', { allowed: ['posts', 'work'], fallback: 'posts' });
    const [view, setView] = useQueryChoice('view', { allowed: look ? ['month', 'list', 'feed'] : ['month', 'list'], fallback: stageCards && phone ? 'list' : 'month' });
    const [filters, setFilters] = useState({ purpose: '', format: '', pillar: '', step: '', person: '', late: false });
    const [adding, setAdding] = useState(null);
    const canChange = useChangeable('instagram');
    const workPage = useWorkPage();
    const [removedOpen, setRemovedOpen] = useState(false);
    const q = useApi(`/instagram/calendar${qs({ month, brand })}`);
    useReloadAfterPost(q);
    const go = (params) => { const next = new URLSearchParams(window.location.search); Object.entries(params).forEach(([k, v]) => next.set(k, v)); setSp(next); };
    if (q.error) return <IgError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={8}/>;
    const d = q.data;
    const posts = filterPosts(d.posts, filters);
    const set = (k, v) => setFilters((f) => ({ ...f, [k]: v }));
    const choices = { purpose: d.lists.purpose, format: d.lists.format, pillar: d.lists.pillar,
        step: d.steps.map((s) => ({ key: s.key, label: s.label })), person: d.people.map((p) => ({ key: p.id, label: p.name })) };
    const cards = stageCards ? { people: d.people, brandDot: !brand, look, today: d.today, tools: workPage && canChange, onSaved: q.reload } : null;
    const open = (id) => go({ post: id });
    return (<div className="layout-grid">
      <NoPeopleNote page={d}/>
      <Card className="span-12" title={<MonthNav month={month} today={d.today} onChange={(m) => go({ month: m })}/>}
        actions={canChange ? (<div className="row" style={{ gap: 8 }}>
          {d.week_series?.[brand]?.length ? <FillMonthButton brand={brand} month={month} onFilled={q.reload}/> : null}
          {workPage ? <Button variant="ghost" icon="folder" onClick={() => setRemovedOpen(true)}>Removed</Button> : null}
          <Button variant="primary" icon="plus" onClick={() => setAdding({ day: '' })}>New post</Button>
        </div>) : null}>
        {look ? <LookFilters mode={mode} setMode={setMode} view={view} setView={setView} filters={filters} set={set} choices={choices}/>
          : <div className="row-wrap" style={{ gap: 8, marginBottom: 12 }}>
          <Seg label="Show" value={mode} onChange={setMode} options={[['posts', 'Posts'], ['work', 'All work']]}/>
          <Seg label="View" value={view} onChange={setView} options={[['month', 'Month'], ['list', 'List']]}/>
          <Pick label="Purpose" value={filters.purpose} items={d.lists.purpose} onChange={(v) => set('purpose', v)}/>
          <Pick label="Format" value={filters.format} items={d.lists.format} onChange={(v) => set('format', v)}/>
          <Pick label="Pillar" value={filters.pillar} items={d.lists.pillar} onChange={(v) => set('pillar', v)}/>
          <Pick label="Step" value={filters.step} items={d.steps.map((s) => ({ key: s.key, label: s.label }))} onChange={(v) => set('step', v)}/>
          <Pick label="Person" value={filters.person} items={d.people.map((p) => ({ key: p.id, label: p.name }))} onChange={(v) => set('person', v)}/>
          <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={filters.late} onChange={(e) => set('late', e.target.checked)}/>Late only</label>
        </div>}
        {view === 'feed' ? <FeedView posts={posts} month={month} lists={d.lists} onOpen={open}/>
          : view === 'month' ? <MonthGrid month={month} today={d.today} posts={posts} mode={mode} filters={filters} lists={d.lists} canChange={canChange}
            cards={cards} onOpen={open} onAdd={(day) => setAdding({ day })}/>
          : <PostList posts={posts.filter((p) => p.publish_day.startsWith(month)).sort(byPostTime)} lists={d.lists}
              cards={cards} onOpen={open}/>}
      </Card>
      <Card className="span-12" title="This month">
        <div className="row-wrap" style={{ gap: 16 }}>
          <span className="small"><b>Purposes:</b> {purposeMix(d.mix, d.lists).map((p) => `${p.label} ${p.count}`).join(' · ') || 'no posts yet'}</span>
          {look ? <FormatFigures counts={d.counts} lists={d.lists}/> : <span className="small"><b>Formats:</b> {monthCountsLine(d.counts, d.lists)}</span>}
          {Object.entries(d.ai).map(([b, ai]) => (<span key={b} className="small"><b>{b === 'cpc' ? 'CPC' : 'Ridhi'}:</b> {aiLine(ai)}
            {ai.level ? <> <Pill tone={ai.level === 'red' ? 'crit' : 'warn'}>{ai.level === 'red' ? 'Above 10%' : 'Above 5%'}</Pill></> : null}</span>))}
        </div>
      </Card>
      {removedOpen ? <RemovedPosts brand={brand} onClose={() => setRemovedOpen(false)} onSaved={q.reload}/> : null}
      {adding ? <NewPostDialog brand={brand ?? 'all'} day={adding.day} lists={d.lists} onClose={() => setAdding(null)}
        onSaved={(p) => { setAdding(null); q.reload(); go({ month: p.publish_day.slice(0, 7), post: p.id }); }}/> : null}
    </div>);
}

/** True on a phone-width screen (read once the page is in the browser). */
function usePhone() {
    const [phone, setPhone] = useState(false);
    useEffect(() => { setPhone(typeof matchMedia === 'function' && matchMedia(PHONE_QUERY).matches); }, []);
    return phone;
}

/** The new look's toolbar: Show and View, one "Filters" button that opens the five choices, "Late only" as a chip,
 * and each chosen filter as a chip that clears it. */
function LookFilters({ mode, setMode, view, setView, filters, set, choices }) {
    const [opened, setOpened] = useState(false);
    const chips = filterChips(filters, choices);
    return (<div className="col" style={{ gap: 8, marginBottom: 12 }}>
      <div className="row-wrap" style={{ gap: 8 }}>
        {view === 'feed' ? null : <Seg label="Show" value={mode} onChange={setMode} options={[['posts', 'Posts'], ['work', 'All work']]}/>}
        <Seg label="View" value={view} onChange={setView} options={[['month', 'Month'], ['list', 'List'], ['feed', 'Feed']]}/>
        <button type="button" className="chip" aria-expanded={opened} onClick={() => setOpened(!opened)}><Icon name="filter" size="sm"/>Filters{chips.length ? ` · ${chips.length}` : ''}</button>
        <button type="button" className="chip" aria-pressed={filters.late} onClick={() => set('late', !filters.late)}>Late only</button>
        {chips.map((c) => <button key={c.kind} type="button" className="chip" aria-label={`Clear ${c.label}`} onClick={() => set(c.kind, '')}>{c.label}<Icon name="x" size="sm"/></button>)}
      </div>
      {opened ? (<div className="row-wrap ig-filter-box" style={{ gap: 8 }}>
        <Pick label="Purpose" value={filters.purpose} items={choices.purpose} onChange={(v) => set('purpose', v)}/>
        <Pick label="Format" value={filters.format} items={choices.format} onChange={(v) => set('format', v)}/>
        <Pick label="Pillar" value={filters.pillar} items={choices.pillar} onChange={(v) => set('pillar', v)}/>
        <Pick label="Step" value={filters.step} items={choices.step} onChange={(v) => set('step', v)}/>
        <Pick label="Person" value={filters.person} items={choices.person} onChange={(v) => set('person', v)}/>
      </div>) : null}
    </div>);
}

/** The month's counts as small figures (monthFormats, as the Formats line): feed posts, an icon and a count per feed
 * format (one no longer on Lists too), then the days with a Story. */
function FormatFigures({ counts, lists }) {
    const m = monthFormats(counts, lists);
    return (<span className="ig-format-figs small"><b>Feed posts {m.feed}:</b>
      {m.formats.map((f) => (<span key={f.key} className="ig-format-fig" title={`${f.label} ${f.count}`}><FormatIcon format={f.key} lists={lists}/>{f.count}</span>))}
      <span className="ig-format-fig"><FormatIcon format="story" lists={lists}/>{m.storyDays} Story day{m.storyDays === 1 ? '' : 's'}</span>
    </span>);
}

/** `cards` (while INSTAGRAM_STAGE_PANEL is on): { people, brandDot, look, today } for the stage cards; null keeps the
 * old chips. With the new look (`cards.look`), past weeks with nothing open fold into one line until clicked. */
function MonthGrid({ month, today, posts, mode, filters, lists, canChange, cards, onOpen, onAdd }) {
    const byDay = dayEntries(posts, mode, filters);
    const [openDay, setOpenDay] = useState('');
    const [unfolded, setUnfolded] = useState(false);
    const rows = cards?.look && !unfolded ? monthRows(monthDays(month), { month, today, posts, byDay }) : [{ days: monthDays(month) }];
    return (<><div className="lanecal has-head" role="grid" aria-label={`Instagram ${mode === 'work' ? 'work' : 'posts'} by day`}>
      {WEEKDAYS.map((w) => <div key={w} className="lanecal-head" role="columnheader">{w}</div>)}
      {rows.flatMap((row) => (row.fold ? [<button key={`fold-${row.from}`} type="button" className="ig-fold" onClick={() => setUnfolded(true)}>
          <span>{foldLine(row, fmtDay)}</span><span className="muted">Show these weeks</span></button>] : row.days.map((day) => {
          const items = byDay[day] ?? [];
          return (<div key={day} role="gridcell" aria-label={`${fmtDay(day)}: ${items.length || 'nothing'}`}
            className={`lanecal-day${day === today ? ' today' : ''}${day < today ? ' past' : ''}${day.slice(0, 7) !== month ? ' other' : ''}`} style={{ cursor: 'default' }}>
            <span className="lanecal-num">{Number(day.slice(8))}
              {canChange && day >= today ? <button type="button" className="btn ghost xs" aria-label={`New post on ${fmtDay(day)}`} onClick={() => onAdd(day)}>+</button> : null}</span>
            {cards ? <DayCards day={day} items={items} open={openDay === day} onToggle={() => setOpenDay(openDay === day ? '' : day)} lists={lists} cards={cards} onOpen={onOpen}/> : <>
              {items.slice(0, SHOWN_PER_DAY).map(({ post, step }) => <Chip key={`${post.id}:${step?.step ?? ''}`} post={post} step={step} lists={lists} onOpen={onOpen}/>)}
              {items.length > SHOWN_PER_DAY ? <span className="lanecal-more">+{items.length - SHOWN_PER_DAY} more</span> : null}
            </>}
          </div>);
      })))}
    </div>{cards ? <StageKey/> : null}</>);
}

/** The stage codes the narrow grid uses (globals.css shows this key only there). */
function StageKey() {
    return (<p className="ig-stage-key small muted">{CALENDAR_STAGES.map((stage) => `${STAGE_SHORT[stage]} ${STAGE_LABEL[stage]}`).join(' · ')}</p>);
}

/** A day's stage cards: three, then "+N more", which shows the rest in place ("Show less" folds them again). */
function DayCards({ day, items, open, onToggle, lists, cards, onOpen }) {
    const { shown, more } = dayCards(items, open);
    return (<>
      {shown.map(({ post, step }) => <StageCard key={`${post.id}:${step?.step ?? ''}`} post={post} step={step} lists={lists} cards={cards} onOpen={onOpen}/>)}
      {more ? <button type="button" className="lanecal-more ig-more" aria-label={`${more} more on ${fmtDay(day)}`} onClick={onToggle}>+{more} more</button> : null}
      {open && items.length > dayCards(items).shown.length ? <button type="button" className="lanecal-more ig-more" onClick={onToggle}>Show less</button> : null}
    </>);
}

/** A post, or in "All work" one of its steps: format, short title, stage word in the stage colour, initials, late. */
function StageCard({ post, step, lists, cards, onOpen }) {
    const f = cardFacts(post, step, cards.people);
    const format = labelOf(lists, 'format', post.format);
    const says = `${post.title} · ${format} · ${f.word}${f.owner ? ` · ${f.owner}` : ''}${f.late ? ' · late' : ''}`;
    // The label carries everything, since the narrow grid hides the title and the stage word.
    const card = (<button type="button" className={`ig-card stage-${f.stage}${f.late ? ' late' : ''}`} onClick={() => onOpen(post.id)} title={says} aria-label={says}>
      <span className="ig-card-top">
        {cards.brandDot ? <span className={`brand-dot ${post.brand}`}/> : null}
        <Icon name={FORMAT_ICON[post.format] ?? 'image'} size={cards.look ? undefined : 'sm'} title={format}/>
        <span className="lane-text">{post.title}</span>
      </span>
      <span className="ig-card-foot"><span className="ig-stage-word"><span className="ig-word-long">{f.word}</span><span className="ig-word-short" aria-hidden="true">{f.short}</span></span>{f.owner ? <span>{f.owner}</span> : null}{f.late ? <b className="ig-late">Late</b> : null}
        {cards.look ? <StepDots post={post} today={cards.today}/> : null}</span>
    </button>);
    // Beside the card, not in it: a button cannot hold buttons.
    return cards.tools ? <div className="ig-card-box">{card}<CardActions post={post} onSaved={cards.onSaved} small/></div> : card;
}

/** A post (or one of its steps) on a day: purpose colour, brand dot, step name in "All work", red when late. */
function Chip({ post, step, lists, onOpen }) {
    const colour = lists.purpose.find((p) => p.key === post.purpose)?.colour ?? '#6b6b6b';
    const late = step ? step.flag === 'late' : post.at_risk;
    const what = step ? `${STEP_LABEL[step.step]}: ${post.title}` : post.title;
    return (<button type="button" className={`lane-chip${late ? ' lane-due' : ''}`} onClick={() => onOpen(post.id)}
      title={`${what} · ${labelOf(lists, 'purpose', post.purpose)}${late ? ' · late' : ''}`}
      style={late ? { border: 0, cursor: 'pointer' } : { '--lane-bg': `${colour}22`, '--lane-ink': colour, border: 0, cursor: 'pointer' }}>
      <span className={`brand-dot ${post.brand}`}/><span className="lane-text">{what}</span>
    </button>);
}

/** `cards` (while INSTAGRAM_STAGE_PANEL is on): each row says what a card says (StageRow); null keeps today's rows. */
function PostList({ posts, lists, cards, onOpen }) {
    if (!posts.length) return <Empty icon="calendar" title="No posts this month">Use New post, or put an idea in the calendar from Ideas.</Empty>;
    // 15 posts a page (owner, 21 Dec 2026); a new month or filter starts again at page 1.
    return <Paged rows={posts} size={IG_ROWS} resetKey={posts.map((p) => p.id).join()}>{(rows) => <PostRows posts={rows} lists={lists} cards={cards} onOpen={onOpen}/>}</Paged>;
}

function PostRows({ posts, lists, cards, onOpen }) {
    if (cards) return (<ul className="col" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 0 }}>
      {posts.map((p) => <StageRow key={p.id} post={p} lists={lists} cards={cards} onOpen={onOpen}/>)}</ul>);
    return (<ul className="col" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 0 }}>{posts.map((p) => (
      <li key={p.id} className="row-wrap" style={{ gap: 8, padding: '10px 0', borderTop: '1px solid var(--line-2)' }}>
        <span className="small" style={{ width: 70 }}>{fmtDay(p.publish_day)}</span>
        <BrandTag id={p.brand}/>
        <button type="button" className="btn ghost sm" style={{ flex: '1 1 200px', justifyContent: 'flex-start', minWidth: 0 }} onClick={() => onOpen(p.id)}><span className="lane-text">{p.title}</span></button>
        <Pill>{labelOf(lists, 'format', p.format)}</Pill>
        <Pill tone="info">{labelOf(lists, 'purpose', p.purpose)}</Pill>
        <span className="muted small">{p.steps.filter((s) => s.state !== 'todo').length} of 6 steps done or skipped</span>
        {p.steps.filter((s) => s.flag).slice(0, 2).map((s) => <Pill key={s.step} tone={FLAG_TONE[s.flag]}>{STEP_LABEL[s.step]}: {FLAG_LABEL[s.flag]}</Pill>)}
      </li>))}</ul>);
}

/** A list row with a card's facts: date, brand (on All), title, format, stage and who has it, late. */
function StageRow({ post: p, lists, cards, onOpen }) {
    const f = cardFacts(p, null, cards.people);
    return (<li className="row-wrap" style={{ gap: 8, padding: '10px 0', borderTop: '1px solid var(--line-2)' }}>
      <span className="small" style={{ width: 52 }}>{fmtDay(p.publish_day)}</span>
      {cards.brandDot ? <BrandTag id={p.brand}/> : null}
      <button type="button" className="btn ghost sm" style={{ flex: '1 1 200px', justifyContent: 'flex-start', minWidth: 0 }} onClick={() => onOpen(p.id)}>
        <Icon name={FORMAT_ICON[p.format] ?? 'image'} size="sm" title={labelOf(lists, 'format', p.format)}/><span className="lane-text">{p.title}</span></button>
      <span className={`ig-stage-tag small stage-${f.stage}`}>{f.word}</span>
      {f.ownerId ? <span className="muted small">{personName(cards.people, f.ownerId)}</span> : null}
      {f.late ? <b className="ig-late small">Late</b> : null}
      <CardActions post={p} onSaved={cards.onSaved}/>
    </li>);
}

function Seg({ label, value, onChange, options }) {
    return (<span className="seg sm" role="group" aria-label={label}>
      {options.map(([k, l]) => <button key={k} type="button" aria-pressed={value === k} onClick={() => onChange(k)}>{l}</button>)}
    </span>);
}

function Pick({ label, value, items, onChange }) {
    return (<select className="input sm" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} style={{ width: 'auto' }}>
      <option value="">Any {label.toLowerCase()}</option>
      {items.map((i) => <option key={i.key} value={i.key}>{i.label}</option>)}
    </select>);
}
