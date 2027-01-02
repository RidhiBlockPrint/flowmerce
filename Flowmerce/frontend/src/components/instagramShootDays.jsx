'use client';
/*
 * Instagram > Shoot days (owner, 22 Dec 2026: "Build phase C"; docs/plans/instagram-content-planner-fixes.md, 3.4), shown
 * while INSTAGRAM_CONTENT_ENGINE is on. The shoot day is the date of a post's Shoot step, so nothing new is kept up to date.
 *
 *   ShootDaysPage   late shoots first, then posts that could be filmed together, then one card a day for four weeks. One
 *                   request on open (GET /api/instagram/shoot-days); the server pages whole days.
 *   DayCard         one list of what to have ready, then the day's posts place by place. A post that cannot be filmed yet
 *                   is grey with the reason. A post without a place gets one here (saved at once on the post).
 *   DayProps        "Props and stock" (owner, 29 Dec 2026), while INSTAGRAM_WORK_PAGE is on: each post's props and products
 *                   with their India stock, read when pressed.
 *   MoveDialog      gives the ticked posts one shoot day; says first which would be late; names every post that stayed.
 *   DayOnPaper      "Print the day": its list and every shot plan, read when the button is pressed.
 * Errors: a failed read shows the shared box; a move, a place or a print that fails is a toast naming it, and the page is
 * read again when somebody else changed the post first. View-only people read and print.
 */
import { useEffect, useRef, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDay } from '../lib/format';
import { labelOf, personName } from '../lib/instagram';
import { BRAND_NAME } from '../lib/instagramCreators';
import { dayTitle, lateOn, placeName, postsOf, postsText, readyLines, shotsText, ticksWith, toMove } from '../lib/instagramShootDays';
import { useSearchParams } from '../lib/nav';
import { useWorkPage } from './instagramCardActions';
import { WORDS } from './instagramPost';
import { FramesOnPaper, OnPaper } from './instagramPaper';
import { PlanOnPaper } from './instagramScript';
import { IgError, PropsList, pageFoot, useReloadAfterPost } from './instagramWork';
import { Dialog, useToast } from './overlays';
import { BrandTag, Button, Card, Empty, Field, LoadingBlock, Paged } from './ui';

export function ShootDaysPage({ brand }) {
    const [page, setPage] = useState(0);
    const [moving, setMoving] = useState(null);   // { shoots, day, ticked }
    const canChange = useChangeable('instagram');
    const q = useApi(`/instagram/shoot-days${qs({ brand, page: page || undefined })}`);
    useReloadAfterPost(q);
    if (q.error) return <IgError error={q.error} onRetry={q.reload} file="instagram_month_plan.sql"/>;
    if (!q.data) return <LoadingBlock rows={8}/>;
    const d = q.data;
    const part = { d, brand, canChange, move: setMoving, reload: q.reload };
    return (<div className="ig-days">
      {d.late.length ? <LateCard {...part}/> : null}
      {d.offers.length ? <Together {...part}/> : null}
      {d.days.map((card) => <DayCard key={card.day} card={card} {...part}/>)}
      {d.total || d.late.length ? null : <Card><Empty icon="video" title="No shoots planned">No post is waiting to be filmed up to {fmtDay(d.until)}. A post stands here on the day its Shoot step is due.</Empty></Card>}
      {pageFoot({ page: d.page, total: d.pages, size: 1, onPage: setPage })}
      {moving ? <MoveDialog {...moving} today={d.today} onClose={() => setMoving(null)} onMoved={q.reload}/> : null}
    </div>);
}

function LateCard({ d, canChange, move, ...part }) {
    const more = d.late_total > d.late.length ? ` The newest ${d.late.length} are listed.` : '';
    return (<Card title="Late shoots" sub={`${postsText(d.late_total)} should have been filmed before today.${more}`}
      actions={canChange ? <Button size="sm" icon="calendar" onClick={() => move({ shoots: d.late, day: d.today, ticked: [] })}>Give them a new day</Button> : null}>
      <Paged rows={d.late}>{(rows) => <ShootList shoots={rows} d={d} canChange={canChange} withDay {...part}/>}</Paged>
    </Card>);
}

function Together({ d, brand, canChange, move }) {
    return (<Card title="Could be filmed together" sub="Same place, within a week of each other. The day offered is the earliest they have now, so no shoot moves later.">
      <ul className="ig-day-offers">{d.offers.map((o) => (<li key={`${o.place}:${o.day}`}>
        <div><b>{placeName(d.lists, o.place)} on {fmtDay(o.day)}: {postsText(o.shoots.length)}</b>
          <ul>{o.shoots.map((s) => <li key={s.post_id}>{s.title} <span className="muted">{brand ? '' : `${BRAND_NAME[s.brand]}, `}now {fmtDay(s.due_on)}</span></li>)}</ul></div>
        {canChange ? <Button size="sm" variant="primary" onClick={() => move({ shoots: o.shoots, day: o.day, ticked: o.shoots.map((s) => s.post_id) })}>Film together</Button> : null}
      </li>))}</ul>
    </Card>);
}

function DayCard({ card, d, brand, canChange, move, reload }) {
    const shoots = postsOf(card);
    const all = shoots.map((s) => s.post_id);
    return (<Card title={dayTitle(card.day, d.today)} sub={postsText(shoots.length)} actions={(<>
        <PrintDay day={card.day} brand={brand} d={d}/>
        {canChange ? <Button size="sm" icon="calendar" onClick={() => move({ shoots, day: card.day, ticked: all })}>Move</Button> : null}
      </>)}>
      <div className="ig-day">
        <section className="ig-day-ready" aria-label="Have ready"><h3>Have ready</h3><Ready ready={card.ready}/><DayProps card={card} brand={brand}/></section>
        <div className="ig-day-places">{card.places.map((p) => (<section key={p.place} aria-label={placeName(d.lists, p.place)}>
          <h3>{placeName(d.lists, p.place)}</h3>
          <ShootList shoots={p.shoots} d={d} brand={brand} canChange={canChange} reload={reload}/>
        </section>))}</div>
      </div>
    </Card>);
}

function Ready({ ready }) {
    const lines = readyLines(ready, BRAND_NAME);
    if (!lines.length) return <p className="muted">Nothing is written down yet. Products, props and people come from each post and its shot plan.</p>;
    return (<dl>{lines.map(([label, things]) => (<div key={label}><dt>{label}</dt>{things.map((t) => <dd key={t}>{t}</dd>)}</div>))}</dl>);
}

/** `card` is new each time the page is read again (a post moved or saved): an open list is then read again too. */
function DayProps({ card, brand }) {
    const on = useWorkPage();
    const [asked, setAsked] = useState(false);
    const q = useApi(asked ? `/instagram/props${qs({ day: card.day, brand })}` : null);
    const readAgain = useRef(q.reload);
    readAgain.current = q.reload;
    const drawn = useRef(card);
    useEffect(() => { if (drawn.current !== card) { drawn.current = card; if (asked) readAgain.current(); } }, [card, asked]);
    if (!on) return null;
    if (!asked) return <Button size="sm" variant="ghost" onClick={() => setAsked(true)}>Props and stock</Button>;
    if (q.error) return <IgError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={2}/>;
    return q.data.posts.map((p) => (<div key={p.post_id}><b>{p.title}</b><PropsList props={p.props} open/></div>));
}

/** Posts to film; `withDay` says when each was due (the late ones, which stand under no day). */
function ShootList({ shoots, d, brand, canChange, reload, withDay = false }) {
    const [, setSp] = useSearchParams();
    const open = (id) => { const next = new URLSearchParams(window.location.search); next.set('post', id); setSp(next); };
    return (<ul className="ig-day-posts">{shoots.map((s) => (<li key={s.post_id} className={s.not_ready ? 'is-waiting' : undefined}>
      <button type="button" className="ig-row-title" onClick={() => open(s.post_id)} title="Open the post and its shot plan">{s.title}</button>
      <span className="ig-row-sub">{brand ? null : <BrandTag id={s.brand}/>}
        <span>{[labelOf(d.lists, 'format', s.format), shotsText(s.shots), withDay ? `due ${fmtDay(s.due_on)}` : '', withDay && s.place ? placeName(d.lists, s.place) : '', `posts ${fmtDay(s.publish_day)}`, personName(d.people, s.owner_id)].filter(Boolean).join(' · ')}</span></span>
      {s.not_ready ? <span className="ig-day-why">{s.not_ready}</span> : null}
      {canChange && !s.place ? <PlaceChooser shoot={s} places={d.lists.place} onSaved={reload}/> : null}
    </li>))}</ul>);
}

function PlaceChooser({ shoot, places, onSaved }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const save = async (place) => {
        setBusy(true);
        try {
            await api.patch(`/instagram/posts/${shoot.post_id}`, { place, version: shoot.version });
            onSaved();
        } catch (e) {
            toast.error(new Error(`${shoot.title.slice(0, 60)}: ${e.message}`));
            if (e.status === 409) onSaved();
        } finally { setBusy(false); }
    };
    return (<select className="input sm" aria-label={`Filming place of ${shoot.title}`} value="" disabled={busy} onChange={(e) => save(e.target.value)}>
      <option value="">Choose a place…</option>
      {places.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
    </select>);
}

function MoveDialog({ shoots, day: offered, ticked: atFirst, today, onClose, onMoved }) {
    const toast = useToast();
    const [day, setDay] = useState(offered);
    const [ticked, setTicked] = useState(atFirst);
    const [busy, setBusy] = useState(false);
    const [stayed, setStayed] = useState([]);
    const finish = () => { onClose(); onMoved(); };
    const save = async () => {
        setBusy(true);
        try {
            const out = await api.post('/instagram/shoot-days/move', { day, posts: toMove(shoots, ticked) });
            if (out.moved) toast.ok(`${postsText(out.moved)} to film on ${fmtDay(out.day)}.`);
            // The page is read again only when this closes: a failed read would take the names of those that stayed away.
            if (out.not_moved.length) setStayed(out.not_moved);
            else finish();
        } catch (e) { toast.error(new Error(`Shoot day: ${e.message}`)); }
        finally { setBusy(false); }
    };
    if (stayed.length) {
        return (<Dialog title="These posts were not moved" onClose={finish} footer={<Button variant="primary" onClick={finish}>Close</Button>}>
          <ul className="ig-day-stayed">{stayed.map((s) => <li key={s.post_id}><b>{s.title}</b> {s.why}</li>)}</ul>
        </Dialog>);
    }
    return (<Dialog title="Choose the shoot day" sub="Only the date of the Shoot step changes. Post dates stay." onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" loading={busy} disabled={busy || !ticked.length || !day || day < today} onClick={save}>{ticked.length ? `Move ${postsText(ticked.length)}` : 'Tick a post'}</Button></>}>
      <Field label="Film on" hint={day && day < today ? 'That day is past: choose today or later.' : undefined}>
        <input className="input" type="date" data-autofocus aria-label="Film on" min={today} value={day} onChange={(e) => setDay(e.target.value)}/>
      </Field>
      <ul className="ig-day-ticks">{shoots.map((s) => (<li key={s.post_id}><label>
        <input type="checkbox" checked={ticked.includes(s.post_id)} onChange={() => setTicked((t) => ticksWith(t, s.post_id))}/>
        <span><b>{s.title}</b> <span className="muted">{BRAND_NAME[s.brand]}, now {fmtDay(s.due_on)}</span>
          {lateOn(day, s) ? <span className="ig-day-late">{lateOn(day, s)}</span> : null}</span>
      </label></li>))}</ul>
    </Dialog>);
}

function PrintDay({ day, brand, d }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const [paper, setPaper] = useState(null);
    const read = async () => {
        setBusy(true);
        try { setPaper(await api.get(`/instagram/shoot-days/${day}/print${qs({ brand })}`)); }
        catch (e) { toast.error(new Error(`Print ${fmtDay(day)}: ${e.message}`)); }
        finally { setBusy(false); }
    };
    return (<><Button size="sm" icon="sheet" loading={busy} disabled={busy} onClick={read}>Print the day</Button>
      {paper ? <OnPaper onDone={() => setPaper(null)}><DayOnPaper paper={paper} d={d}/></OnPaper> : null}</>);
}

function DayOnPaper({ paper, d }) {
    return (<>
      <h1>{dayTitle(paper.day)}: {postsText(paper.posts.length)}</h1>
      {readyLines(paper.ready, BRAND_NAME).map(([label, things]) => (<section key={label}><h2>{label}</h2><ul>{things.map((t) => <li key={t}>{t}</li>)}</ul></section>))}
      <section><h2>Posts</h2><ul>{paper.posts.map((s) => <li key={s.post_id}>{placeName(d.lists, s.place)}: {s.title} ({BRAND_NAME[s.brand]})</li>)}</ul></section>
      {paper.posts.map((s) => (<div key={s.post_id} className="ig-day-post">
        <h1>{s.title}</h1>
        <p>{[BRAND_NAME[s.brand], placeName(d.lists, s.place), labelOf(d.lists, 'format', s.format), shotsText(s.shots), `posts ${fmtDay(s.publish_day)}`, personName(d.people, s.owner_id)].filter(Boolean).join(' · ')}</p>
        {s.not_ready ? <p>{s.not_ready}</p> : null}
        {s.script ? <PlanOnPaper script={s.script}/> : WORDS.filter(([key]) => s.words[key]).map(([key, label]) => <section key={key}><h2>{label}</h2><p>{s.words[key]}</p></section>)}
        {s.words.story_frames ? <FramesOnPaper frames={s.words.story_frames}/> : null}
      </div>))}
    </>);
}
