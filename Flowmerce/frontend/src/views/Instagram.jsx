'use client';
/* Instagram (owner, 17 Dec 2026; docs/plans/instagram-calendar.md): the post calendar and the work behind each post,
 * Idea → Script → Shoot → Editing → Verification → Post. No tab bar: the sidebar opens Today / Calendar / Ideas /
 * Scripting / Shoot & edit / Verification, and Lists under Advanced (?tab=); the title names the open one. Both brands
 * on All (each post tagged), one brand when the top bar says so. A post opens over any of these pages from the
 * address (?post=<id>), so a step's link lands on its own page with that post open, and Back returns.
 * The whole module is hidden while INSTAGRAM_CALENDAR is off; the server answers "switched off" if opened anyway. */
import { useRef, useState } from 'react';
import { useBrandParam } from '../lib/app';
import { useSearchParams } from '../lib/nav';
import { PAGE_TABS } from '../lib/instagram';
import { tabLabel } from '../lib/routes.mjs';
import { CalendarPage } from '../components/instagramCalendar';
import { IdeasPage } from '../components/instagramIdeas';
import { ListsPage } from '../components/instagramLists';
import { PostDrawer } from '../components/instagramPost';
import { TodayPage } from '../components/instagramToday';
import { PostRev, WorkPage } from '../components/instagramWork';
import { PageHead } from '../components/ui';

const SUB = {
    today: 'What is late, due today and due this week. Steps can be skipped: this reminds, it never blocks.',
    calendar: 'Every post on its post date, or every step on the day it is due (All work).',
    ideas: 'The idea bank: write, edit, archive, and put an idea in the calendar.',
    scripting: 'Scripts to write, soonest first.',
    shoot: 'Shoots and edits to do, soonest first.',
    verification: 'Posts to check before they go out. Send one back to Script or Editing with a note.',
    lists: 'Purposes, pillars, formats, lead times and days off, for both brands.',
};

export default function Instagram() {
    const [sp, setSp] = useSearchParams();
    const brand = useBrandParam();
    const tab = PAGE_TABS.includes(sp.get('tab')) ? sp.get('tab') : 'today';
    const post = sp.get('post');
    // A change made in the open post: the page under it reads its list again once the post closes (PostRev).
    const [rev, setRev] = useState(0);
    const changed = useRef(false);
    const close = () => {
        const next = new URLSearchParams(window.location.search);
        next.delete('post');
        setSp(next, { replace: true });
        if (changed.current) { changed.current = false; setRev((n) => n + 1); }
    };
    return (<div>
      <PageHead title={tab === 'today' ? 'Instagram' : `Instagram · ${tabLabel('/instagram', tab)}`} sub={SUB[tab]}/>
      <PostRev.Provider value={rev}>
        {tab === 'today' ? <TodayPage brand={brand}/> : null}
        {tab === 'calendar' ? <CalendarPage brand={brand}/> : null}
        {tab === 'ideas' ? <IdeasPage brand={brand}/> : null}
        {['scripting', 'shoot', 'verification'].includes(tab) ? <WorkPage key={tab} kind={tab} brand={brand}/> : null}
        {tab === 'lists' ? <ListsPage/> : null}
      </PostRev.Provider>
      {post ? <PostDrawer key={post} postId={post} onClose={close} onChanged={() => { changed.current = true; }}/> : null}
    </div>);
}
