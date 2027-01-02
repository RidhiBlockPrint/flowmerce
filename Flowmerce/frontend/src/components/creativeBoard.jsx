'use client';
/* Creative Strategist > To make (redesign step 3, part B, owner 22 Dec 2026; CREATIVE_TO_MAKE): work from idea to live ad,
 * one stage at a time. One request when the page opens (/creative/board); the suggested versions are read only while
 * Idea is open; a card's brief (creativeBrief.jsx) is its own request. NO MONEY: editors and designers open this page.
 * Errors: a board that cannot be read says so with Retry; suggestions that cannot be read say so under the other ideas;
 * a start that is refused shows the server's reason. Nothing is ever changed in Meta. */
import { useState } from 'react';
import Link from 'next/link';
import { api, qs, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { fmtInt } from '../lib/format';
import { boardChangeable, dueNote, needsLine, openStage, PAGE, STAGE_HELP, STAGES, testNote } from '../lib/creativeBoard';
import { lessonLine, verdictWords } from '../lib/creativeFix';
import { AdPicture } from './creativeWinners';
import { CardBrief } from './creativeBrief';
import { tagsChanged } from './creativeTags';
import { Notice } from './notices';
import { Button, Empty, ErrorState, LoadingBlock, Paged, Pill } from './ui';
import { useToast } from './overlays';

/** `card`, `stage` and `owner` are kept in the address, so Back returns to the same place. */
export function BoardTab({ brand, today, card, stage, owner, setFilter, openCard, closeCard, notes }) {
    if (card) return <CardBrief key={card} brand={brand} id={card} today={today} notes={notes} onClose={closeCard}/>;
    return <Board brand={brand} today={today} stage={stage} owner={owner} setFilter={setFilter} openCard={openCard}/>;
}

function Board({ brand, today, stage, owner, setFilter, openCard }) {
    const { me } = useApp();
    const q = useApi(`/creative/board${qs({ brand })}`);
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    if (d.demo) return <Empty icon="workspace" title="No board in the demo">The board needs a connected ad account.</Empty>;
    const cards = d.cards.filter((c) => !owner || c.owner === owner);
    // Ideas carry no number: most of them are read only once Idea is open.
    const countOf = (k) => cards.filter((c) => c.stage === k).length;
    const shownStages = STAGES.filter(([k]) => k !== 'dropped' || countOf('dropped'));
    const open = shownStages.some(([k]) => k === stage) ? stage : openStage(cards);
    const owners = [...new Set(d.cards.map((c) => c.owner).filter(Boolean))].sort();
    const mayStart = d.ready && boardChangeable(me.access?.levels);
    return (<>
      {d.note ? <Notice tone="warn" title="To make: nothing can be started yet">{d.note}</Notice> : null}
      <nav className="cb-stages" aria-label="Stages">
        {shownStages.map(([k, label]) => (<button key={k} type="button" aria-pressed={k === open} onClick={() => setFilter({ stage: k })}>
            <span>{label}</span>{k === 'idea' ? null : <b>{fmtInt(countOf(k))}</b>}</button>))}
      </nav>
      <div className="row-wrap mb-12" style={{ gap: 12, justifyContent: 'space-between' }}>
        <p className="small muted" style={{ margin: 0 }}>{d.ready ? STAGE_HELP[open] : 'Nothing can be started yet: see Updates.'}</p>
        {owners.length && open !== 'idea' ? (<select className="select sm" style={{ width: 'auto' }} aria-label="Whose work" value={owner} onChange={(e) => setFilter({ owner: e.target.value })}>
            <option value="">Everyone&rsquo;s work</option>{owners.map((n) => <option key={n} value={n}>{n}</option>)}</select>) : null}
      </div>
      {open === 'idea' ? <Ideas brand={brand} d={d} mayStart={mayStart} openCard={openCard} seesWeek={!me.access?.sections || me.access.sections.includes('creative')}/>
          : <Cards cards={cards.filter((c) => c.stage === open)} stage={open} today={today} openCard={openCard}/>}
    </>);
}

const withPicture = (x) => x.source === 'version' || Boolean(x.picture);
/** Cards with a picture and cards without one in rows of their own, so none stands half empty beside a taller one. */
function CardRows({ items, card }) {
    const rows = [items.filter((x) => !withPicture(x)), items.filter(withPicture)].filter((r) => r.length);
    return <div className="cb-rows">{rows.map((r) => <div key={String(withPicture(r[0]))} className="cw-grid">{r.map(card)}</div>)}</div>;
}

function Cards({ cards, stage, today, openCard }) {
    if (!cards.length) return <div className="card"><Empty icon="workspace" title="Nothing here">{stage === 'brief' ? 'Start an idea and its brief shows here.' : 'Work moves here from the stage before.'}</Empty></div>;
    return (<Paged rows={cards} size={PAGE} resetKey={stage}>
      {(page) => <CardRows items={page} card={(c) => <WorkCard key={c.id} c={c} today={today} onOpen={() => openCard(c.id)}/>}/>}
    </Paged>);
}

function WorkCard({ c, today, onOpen }) {
    const due = dueNote(c.due, c.stage, today);
    const test = testNote(c.test, today);
    const waiting = c.stage === 'brief' || c.stage === 'making' ? needsLine(c.missing) : '';
    return (<article className="card cw-card" aria-label={c.title}>
      {withPicture(c) ? <AdPicture src={c.picture} name={c.title} video={c.kind === 'video'}/> : null}
      <div className="cw-body">
        <h3 className="cw-name" title={c.title}>{c.title}</h3>
        {c.adName ? <p className="small muted cb-from" title={c.adName}>From {c.adName}</p> : null}
        <div className="row-wrap cw-pills"><Pill tone={c.owner ? 'info' : 'neutral'}>{c.owner ?? 'No owner'}</Pill>{due ? <Pill tone={due[1]}>{due[0]}</Pill> : null}{test ? <Pill tone={test[1]}>{test[0]}</Pill> : null}</div>
        {waiting ? <p className="small">{waiting}</p> : null}
        <div className="cw-actions"><Button size="sm" variant="primary" onClick={onOpen}>Open brief</Button></div>
      </div>
    </article>);
}

/* ------------------------------------------------------------------ Idea */
function Ideas({ brand, d, mayStart, openCard, seesWeek }) {
    const more = useApi(`/creative/board/suggestions${qs({ brand })}`);
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    // This week's plan and the saved ideas first, then the ads worth fixing and the next version of each winner.
    const ideas = [...d.ideas, ...(more.data?.ideas ?? [])];
    const start = async (idea) => {
        setBusy(idea.id);
        try {
            const card = await api.post(`/creative/board${qs({ brand })}`, { source: idea.source, id: idea.id, adId: idea.adId, ...(idea.fix ? { fix: {} } : {}) });
            if (idea.source === 'plan') tagsChanged();   // the Tasks list counts the weekly plan
            openCard(card.id);
        }
        catch (e) {
            toast.error(e);
            setBusy(null);
        }
    };
    return (<>
      {d.otherWork ? <p className="small mb-12">{d.otherWork === 1 ? '1 more job' : `${fmtInt(d.otherWork)} more jobs`} of the weekly plan {d.otherWork === 1 ? 'is' : 'are'} not a new ad{seesWeek ? <>: decide on <Link href="/creative?tab=week">This week</Link>.</> : '.'}</p> : null}
      {more.data?.moreFixes ? <p className="small mb-12">{more.data.moreFixes === 1 ? '1 more ad is' : `${fmtInt(more.data.moreFixes)} more ads are`} worth fixing{seesWeek ? <>: see <Link href="/creative?tab=winners&result=fix">Winners, To fix</Link>.</> : '. They show here as the first ones are started.'}</p> : null}
      {more.error ? <div className="mb-12"><ErrorState error={more.error} onRetry={more.reload}/></div> : null}
      {ideas.length ? (<Paged rows={ideas} size={PAGE}>
          {(page) => <CardRows items={page} card={(i) => <IdeaCard key={`${i.source}-${i.id}`} i={i} busy={busy} mayStart={mayStart} onStart={() => start(i)}/>}/>}
        </Paged>) : more.data ? <div className="card"><Empty icon="workspace" title="No ideas waiting">Save an idea from the AI pack, or make a new version on Winners.</Empty></div> : null}
      {!more.data && !more.error ? <p className="small muted mt-12" role="status">Looking for the next version of each winner&hellip;</p> : null}
    </>);
}

const IDEA_KIND = { plan: ['This week\u2019s plan', 'info'], version: ['Next version of a winner', 'ok'], concept: ['Saved idea', 'neutral'] };

function IdeaCard({ i, busy, mayStart, onStart }) {
    const [label, tone] = i.fix ? ['Fix this ad', 'warn'] : IDEA_KIND[i.source];
    const problems = i.problems ?? [];
    return (<article className="card cw-card" aria-label={i.title}>
      {withPicture(i) ? <AdPicture src={i.picture} name={i.adName} video={i.id.startsWith('video:')}/> : null}
      <div className="cw-body">
        <div className="row-wrap cw-pills"><Pill tone={tone}>{label}</Pill></div>
        <h3 className="cw-name" title={i.title}>{i.title}</h3>
        {i.adName ? <p className="small muted cb-from" title={i.adName}>From {i.adName}</p> : null}
        {i.hook ? <p className="cw-hook">&ldquo;{i.hook}&rdquo;</p> : null}
        {i.why ? <p className="small">{i.why}</p> : null}
        {i.fix ? <FixLines fix={i.fix}/> : null}
        {problems.length ? <p className="small cb-problem"><b>Cannot start:</b> {problems.join(' ')}</p> : null}
        <div className="cw-actions"><Button size="sm" variant="primary" loading={busy === i.id} disabled={!mayStart || Boolean(busy) || problems.length > 0} onClick={onStart}>Start</Button></div>
      </div>
    </article>);
}

/** What the ad is lacking and the winner to learn from; no figure of money. */
function FixLines({ fix }) {
    const [title, text] = verdictWords(fix);
    return (<><p className="small"><b>{title}.</b> {text}</p>
      <p className="small"><b>Learn from:</b> {fix.learnFrom ? `${fix.learnFrom.name}. ` : ''}{lessonLine(fix)}</p></>);
}

/* ------------------------------------------------------------------ the AI pack's button */
/** Puts one idea of the AI pack on the board, with its shot and production notes. */
export function AddToBoard({ brand, concept, openCard }) {
    const { me } = useApp();
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    if ((me.pagesOff ?? []).includes('creativeToMake')) return null;
    const add = async () => {
        setBusy(true);
        try {
            openCard((await api.post(`/creative/board${qs({ brand })}`, { source: 'pack', concept })).id);
        }
        catch (e) {
            toast.error(e);
            setBusy(false);
        }
    };
    return <Button size="sm" variant="primary" icon="plus" loading={busy} disabled={!boardChangeable(me.access?.levels)} onClick={add}>Add to board</Button>;
}
