'use client';
/*
 * Instagram > Content (owner, 21 Dec 2026: "all the pipeline of the content making ... in one tab named Content";
 * docs/plans/instagram-content-board.md), shown while INSTAGRAM_CONTENT_PAGE is on.
 *
 *   ContentPage   one board, four columns in the order the work goes: Ideas · Script · Shoot & edit · Verification.
 *                 Opening it is one request (GET /api/instagram/content): the first page of every column, each part
 *                 filed under its own address, so a column's Previous / Next asks only for that column.
 *                 `column` (from an old page's address) brings that column into view.
 *   WeekIdeas     above the board while INSTAGRAM_CONTENT_ENGINE is on (owner, 22 Dec 2026): the ideas Flowmerce wrote
 *                 this week, waiting for a decision; they come with the same request.
 *   MonthFocus    above those ideas, what each store has coming in the month (owner, 22 Dec 2026).
 *   Each column is the same card as its old page (IdeaBank, WorkList), with the same buttons, 15 rows a page.
 * A save in any column reloads the whole board, since a step marked Done moves to the next column.
 * Errors as on those pages: a failed read shows the shared error box with Retry, the tables missing go to Updates;
 * Done / Skip and the idea saves fail loudly with the post's or idea's title.
 */
import { useEffect, useRef, useState } from 'react';
import { partOf, qs, useApi } from '../lib/api';
import { CONTENT_COLUMNS } from '../lib/instagram';
import { WeekIdeas } from './instagramEngine';
import { MonthFocus } from './instagramFocus';
import { IdeaBank, ideasPath } from './instagramIdeas';
import { NoPeopleNote } from './instagramPeople';
import { IgError, WorkList, useReloadAfterPost, workPath } from './instagramWork';
import { Notice } from './notices';
import { LoadingBlock } from './ui';

const WORK_COLUMNS = CONTENT_COLUMNS.filter((c) => c !== 'ideas');

export function ContentPage({ brand, column }) {
    const parts = Object.fromEntries(CONTENT_COLUMNS.map((c) => [c, c === 'ideas' ? ideasPath(brand) : workPath(c, brand)]));
    const board = useApi(`/instagram/content${qs({ brand })}`, { parts });
    useReloadAfterPost(board);
    const focused = useRef(null);
    const ready = !!board.data;
    useEffect(() => { if (ready) focused.current?.scrollIntoView({ block: 'start', behavior: 'smooth' }); }, [ready]);
    // While this week's ideas are shown the board refreshes itself, so one lost refresh keeps what is on screen: the
    // columns get the last good read without its error (a column's own error still shows in that column).
    const lastRead = { ...board, error: null };
    const ideas = partOf(lastRead, 'ideas');
    if (board.error && !ideas.data?.engine) return <IgError error={board.error} onRetry={board.reload}/>;
    if (!ready) return <LoadingBlock rows={8}/>;
    const place = (c) => ({ className: `ig-board-col${c === column ? ' is-focus' : ''}`, ref: c === column ? focused : null });
    return (<div className="ig-board-frame">
      {board.error ? <Notice tone="warn" title="Content could not be refreshed.">{board.error.message} It shows what was read before.</Notice> : null}
      {ideas.data ? <NoPeopleNote page={ideas.data}/> : null}
      {ideas.data?.engine?.available ? <MonthFocus engine={ideas.data.engine} reload={board.reload}/> : null}
      {ideas.data?.engine ? <WeekIdeas page={ideas.data} reload={board.reload}/> : null}
      <div className="ig-board">
      <section {...place('ideas')}><IdeasColumn brand={brand} first={ideas} reloadBoard={board.reload}/></section>
      {WORK_COLUMNS.map((kind) => (<section key={kind} {...place(kind)}>
        <WorkColumn kind={kind} brand={brand} first={partOf(lastRead, kind)} reloadBoard={board.reload}/>
      </section>))}
    </div></div>);
}

/** The idea bank's column: its first Open page comes with the board; Archived and later pages are its own reads. */
function IdeasColumn({ brand, first, reloadBoard }) {
    const [archived, setArchived] = useState(false);
    const [page, setPage] = useState(0);
    const ownPage = archived || page;
    const own = useApi(ownPage ? ideasPath(brand, archived, page) : null);
    useReloadAfterPost(own);
    const choose = (a) => { setArchived(a); setPage(0); };
    const saved = () => { if (ownPage) own.reload(); reloadBoard(); };
    return <IdeaBank brand={brand} q={ownPage ? own : first} archived={archived} setArchived={choose} page={page} setPage={setPage} onSaved={saved}/>;
}

/** A work list's column: its first page comes with the board; later pages are its own reads. */
function WorkColumn({ kind, brand, first, reloadBoard }) {
    const [page, setPage] = useState(0);
    const own = useApi(page ? workPath(kind, brand, page) : null);
    useReloadAfterPost(own);
    const saved = () => { if (page) own.reload(); reloadBoard(); };
    return <WorkList kind={kind} q={page ? own : first} page={page} setPage={setPage} onSaved={saved}/>;
}
