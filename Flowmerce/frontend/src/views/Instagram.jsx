'use client';
/* Instagram (owner, 17 Dec 2026; docs/plans/instagram-calendar.md): the post calendar and the work behind each post,
 * Idea → Script → Shoot → Editing → Verification → Post. No tab bar: the sidebar opens Today / Calendar / Ideas /
 * Scripting / Shoot & edit / Verification, and Lists under Advanced (?tab=); the title names the open one. Both brands
 * on All (each post tagged), one brand when the top bar says so. A post opens over any of these pages from the
 * address (?post=<id>), so a step's link lands on its own page with that post open, and Back returns.
 * Part 2 (owner, 17 Dec 2026; docs/plans/instagram-creators.md): Creators and Collaborations, with a creator (?creator=)
 * or a gift round (?collab=) opening over the page the same way; hidden while INSTAGRAM_CREATOR_WORK is off.
 * Part 3 phase A (owner, 18 Dec 2026; docs/plans/instagram-sales-and-creator-finder.md): Sales, and the Tracked links on
 * Lists; hidden while INSTAGRAM_SALES is off.
 * Content (owner, 21 Dec 2026; docs/plans/instagram-content-board.md): with INSTAGRAM_CONTENT_PAGE on, Ideas,
 * Scripting, Shoot & edit and Verification are the columns of one board; their old addresses open it at that column
 * (the address is rewritten in place, so Back is not doubled).
 * Shoot days (owner, 22 Dec 2026; docs/plans/instagram-content-planner-fixes.md, 3.4): hidden while
 * INSTAGRAM_CONTENT_ENGINE is off.
 * Gift orders (owner, 21 Dec 2026; docs/plans/instagram-gift-orders.md), TEST ONLY: hidden while INSTAGRAM_GIFT_ORDERS
 * is off; a round's Send a gift opens it with that round's form (?tab=gifts&gift_round=<id>).
 * Work (owner, 29 Dec 2026; docs/plans/instagram-work-page.md): with INSTAGRAM_WORK_PAGE on, Today is called Work, at the
 * same address.
 * The whole module is hidden while INSTAGRAM_CALENDAR is off; the server answers "switched off" if opened anyway. */
import { useEffect, useRef, useState } from 'react';
import { useApp, useBrandParam } from '../lib/app';
import { closeStep, useSearchParams } from '../lib/nav';
import { pageFor } from '../lib/instagram';
import { tabLabel } from '../lib/routes.mjs';
import { CalendarPage } from '../components/instagramCalendar';
import { CollabDrawer, CollabsPage } from '../components/instagramCollabs';
import { ContentPage } from '../components/instagramContent';
import { CreatorListsCard } from '../components/instagramCreatorLists';
import { CreatorDrawer, CreatorsPage } from '../components/instagramCreators';
import { GiftOrdersPage } from '../components/instagramGifts';
import { IdeasPage } from '../components/instagramIdeas';
import { ListsPage } from '../components/instagramLists';
import { PostDrawer } from '../components/instagramPost';
import { StagePostDrawer } from '../components/instagramPostStage';
import { ShootDaysPage } from '../components/instagramShootDays';
import { SalesPage, TrackedLinksCard } from '../components/instagramSales';
import { TodayPage } from '../components/instagramToday';
import { useWorkPage } from '../components/instagramCardActions';
import { PostRev, WorkPage } from '../components/instagramWork';
import { PageHead } from '../components/ui';

const WORK_SUB = 'What to do today: think, write, collect props, shoot, edit, check and post. Late work first, then today and the next 7 days.';
const SUB = {
    today: 'What is late, due today and due this week. Steps can be skipped: this reminds, it never blocks.',
    calendar: 'Every post on its post date, or every step on the day it is due (All work).',
    content: 'The work from idea to check: ideas, scripts, shoots and edits, and posts to check before they go out.',
    ideas: 'The idea bank: write, edit, archive, and put an idea in the calendar.',
    scripting: 'Scripts to write, soonest first.',
    shoot: 'Shoots and edits to do, soonest first.',
    verification: 'Posts to check before they go out. Send one back to Script or Editing with a note.',
    'shoot-days': 'What to film on each day of the next four weeks, place by place, with one list of what to have ready.',
    creators: 'Creators to gift: the numbers you read on the profile, the four gates, the score and the decision.',
    collabs: 'Barter gift rounds, never paid: reaching out, the gift, the post and what its code sold.',
    gifts: 'Gifts for creators, packed and shipped by Amazon (MCF) from our stock there.',
    sales: 'Orders and net sales Instagram brought, by how the buyer first arrived: our ads or our own posts, bio and stories.',
    lists: 'Purposes, pillars, formats, lead times and days off, for both brands; the creator lists and the tracked links.',
};

export default function Instagram() {
    const [sp, setSp] = useSearchParams();
    const brand = useBrandParam();
    const { me } = useApp();
    const creatorWorkOn = !(me?.pagesOff ?? []).includes('instagramCreatorWork');
    const salesOn = !(me?.pagesOff ?? []).includes('instagramSales');
    // The calmer post panel (owner, 18 Dec 2026; docs/plans/instagram-post-panel.md), while INSTAGRAM_STAGE_PANEL is on.
    const stagePanelOn = !(me?.pagesOff ?? []).includes('instagramStagePanel');
    const contentOn = !(me?.pagesOff ?? []).includes('instagramContent');
    const { tab, column: oldPage } = pageFor(sp.get('tab'), contentOn);
    // An old work page's address (a bookmark, a step link) becomes Content at that column, in place.
    useEffect(() => {
        if (!oldPage) return;
        const next = new URLSearchParams(window.location.search);
        next.set('tab', 'content');
        next.set('column', oldPage);
        setSp(next, { replace: true });
    }, [oldPage, setSp]);
    const isWork = useWorkPage() && tab === 'today';
    const post = sp.get('post');
    const creator = sp.get('creator');
    const collab = sp.get('collab');
    // A change made in the open post, creator or round: the page under it reads its list again once it closes (PostRev).
    const [rev, setRev] = useState(0);
    const changed = useRef(false);
    const onChanged = () => { changed.current = true; };
    // Closing goes Back when the panel was opened here, so a later Back does not land on the same list (18 Dec 2026).
    const close = (key) => () => {
        const next = new URLSearchParams(window.location.search);
        next.delete(key);
        closeStep(next);
        if (changed.current) { changed.current = false; setRev((n) => n + 1); }
    };
    // One panel at a time: a creator's round opens in place of the creator, and Back returns to them.
    const open = (key, id) => {
        const next = new URLSearchParams(window.location.search);
        ['post', 'creator', 'collab'].forEach((k) => next.delete(k));
        next.set(key, id);
        setSp(next);
    };
    // The round a Send a gift button opened the form for leaves the address once the form closes.
    const clearGiftRound = () => {
        if (!new URLSearchParams(window.location.search).has('gift_round')) return;
        const next = new URLSearchParams(window.location.search);
        next.delete('gift_round');
        setSp(next, { replace: true });
    };
    return (<div>
      <PageHead title={isWork ? 'Instagram · Work' : tab === 'today' ? 'Instagram' : `Instagram · ${tabLabel('/instagram', tab)}`} sub={isWork ? WORK_SUB : SUB[tab]}/>
      <PostRev.Provider value={rev}>
        {tab === 'today' ? <TodayPage brand={brand}/> : null}
        {tab === 'calendar' ? <CalendarPage brand={brand}/> : null}
        {tab === 'content' ? <ContentPage key={brand ?? 'all'} brand={brand} column={oldPage || sp.get('column') || ''}/> : null}
        {tab === 'ideas' ? <IdeasPage brand={brand}/> : null}
        {['scripting', 'shoot', 'verification'].includes(tab) ? <WorkPage key={tab} kind={tab} brand={brand}/> : null}
        {tab === 'shoot-days' ? <ShootDaysPage key={brand ?? 'all'} brand={brand}/> : null}
        {tab === 'creators' ? <CreatorsPage brand={brand} open={open}/> : null}
        {tab === 'collabs' ? <CollabsPage brand={brand} open={open}/> : null}
        {tab === 'sales' ? <SalesPage brand={brand}/> : null}
        {tab === 'gifts' ? <GiftOrdersPage brand={brand} startRound={sp.get('gift_round') ?? ''} clearStart={clearGiftRound}/> : null}
        {tab === 'lists' ? <ListsPage brand={brand} more={(page) => (<>
          {creatorWorkOn ? <CreatorListsCard/> : null}
          {salesOn ? <TrackedLinksCard brands={page.brands}/> : null}
        </>)}/> : null}
      </PostRev.Provider>
      {post && stagePanelOn ? <StagePostDrawer key={post} postId={post} brand={brand} onClose={close('post')} onChanged={onChanged}/> : null}
      {post && !stagePanelOn ? <PostDrawer key={post} postId={post} onClose={close('post')} onChanged={onChanged}/> : null}
      {creator ? <CreatorDrawer key={creator} creatorId={creator} onClose={close('creator')} onChanged={onChanged} openCollab={(id) => open('collab', id)}/> : null}
      {collab ? <CollabDrawer key={collab} collabId={collab} onClose={close('collab')} onChanged={onChanged} openCreator={(id) => open('creator', id)}/> : null}
    </div>);
}
