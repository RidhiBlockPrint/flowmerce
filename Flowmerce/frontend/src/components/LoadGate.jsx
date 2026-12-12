'use client';
/* Every page appears all at once (owner request, 2026-11-21). The shell wraps each page in a LoadGate: the page is
 * rendered straight away so its requests start, but kept hidden behind one placeholder until everything it asked for
 * on opening has answered (bookkeeping in lib/loadGate.js, fed by useApi). Then the whole page shows together and its
 * entrance animations, paused while hidden, play.
 *
 * Opening another page or another tab (?tab=) starts a new wait without remounting anything, so a page keeps its
 * state (an article being edited keeps its unsaved text). Only requests with nothing to show count: answers
 * remembered in this tab show at once, a filter change on an open page never brings the placeholder back, and a page
 * or tab that needs no new data shows without the placeholder ever being painted. After 10 seconds a page shows
 * whatever is still loading.
 *
 * The placeholder has the shape of the page that is coming (owner approved 8 Dec 2026): Home's tiles, an overview's
 * cards or a list's rows (lib/placeholders.js says which page gets which). When the data arrives the placeholder fades
 * out over the page as it fades in, instead of being swapped for it; a placeholder that was never on screen does not
 * fade. Error strategy: purely visual; if the fade's end is never reported, the faded placeholder stays invisible and
 * lets every click through, so the page still works. */
import { useLayoutEffect, useRef, useState } from 'react';
import { usePathname, useSearchParams } from 'next/navigation';
import { LoadGateContext } from '../lib/api';
import { createLoadTracker } from '../lib/loadGate';
import { outlineFor } from '../lib/placeholders';
import { Skeleton } from './ui';

function newGate(key, setGate, starting) {
    const tracker = createLoadTracker({
        // Revealed while still starting = before the placeholder was ever drawn: nothing to fade.
        onReveal: () => {
            const fading = !starting.current;
            setGate((g) => (g.tracker === tracker ? { ...g, shown: true, fading } : g));
        },
    });
    return { key, tracker, shown: false, fading: false };
}

export function LoadGate({ children }) {
    const pathname = usePathname() ?? '/';
    const tab = useSearchParams()?.get('tab') ?? '';
    const key = `${pathname}|${tab}`;
    const starting = useRef(false);
    const [gate, setGate] = useState(() => newGate(key, (u) => setGate(u), starting));
    if (gate.key !== key) setGate(newGate(key, setGate, starting));     // a new page or tab: wait again (no remount)
    // Runs after the page's own layout effects, so its first requests are already counted.
    useLayoutEffect(() => {
        starting.current = true;
        gate.tracker.start();
        starting.current = false;
        return () => gate.tracker.stop();
    }, [gate.tracker]);
    const faded = () => setGate((g) => (g.tracker === gate.tracker ? { ...g, fading: false } : g));
    const outline = outlineFor(pathname, tab);
    return (<LoadGateContext.Provider value={gate.tracker}>
      <div className={`load-gate${gate.shown ? ' shown' : ''}`}>
        {gate.shown ? null : <PagePlaceholder outline={outline}/>}
        {gate.shown && gate.fading ? <PagePlaceholder outline={outline} leaving onGone={faded}/> : null}
        <div className="load-gate-page" aria-hidden={gate.shown ? undefined : true}>{children}</div>
      </div>
    </LoadGateContext.Provider>);
}

/** A loading outline in the shape of the page (`outline` from lib/placeholders.js). Also the Suspense fallback in the shell. */
export function PagePlaceholder({ outline = 'general', leaving = false, onGone }) {
    const Shape = OUTLINE_SHAPES[outline] ?? GeneralOutline;
    return (<div className={`load-gate-placeholder${leaving ? ' leaving' : ''}`} data-outline={outline} aria-busy={leaving ? undefined : 'true'}
      aria-hidden={leaving ? true : undefined} aria-label={leaving ? undefined : 'Loading this page'} onAnimationEnd={leaving ? (e) => { if (e.target === e.currentTarget) onGone(); } : undefined}>
      <Skeleton h={30} w="36%" r={8}/>
      <Skeleton h={14} w="52%"/>
      <Shape/>
    </div>);
}

/** Home: one large figure tile beside the smaller ones, then two blocks. */
function HomeOutline() {
    return (<>
      <div className="ph-bento"><Skeleton h={232} r={16}/>{[0, 1, 2, 3].map((i) => <Skeleton key={i} h={108} r={14}/>)}</div>
      <Skeleton h={220} r={16}/>
    </>);
}

/** An overview: the date controls, three cards, a wide chart and two half cards. */
function OverviewOutline() {
    return (<>
      <div className="ph-controls"><Skeleton h={34} w={150} r={10}/><Skeleton h={34} w={190} r={10}/></div>
      <div className="ph-three"><Skeleton h={150} r={14}/><Skeleton h={150} r={14}/><Skeleton h={150} r={14}/></div>
      <Skeleton h={240} r={16}/>
      <div className="ph-two"><Skeleton h={190} r={16}/><Skeleton h={190} r={16}/></div>
    </>);
}

/** A list: the filter chips, then a table's heading and rows. */
function ListOutline() {
    return (<>
      <div className="ph-controls">{[90, 110, 80, 120, 96].map((w, i) => <Skeleton key={i} h={30} w={w} r={15}/>)}</div>
      <div className="ph-table">
        <Skeleton h={14} w="70%"/>
        {[92, 84, 88, 78, 90, 82, 86, 80].map((w, i) => <Skeleton key={i} h={18} w={`${w}%`}/>)}
      </div>
    </>);
}

/** Any other page: a row of figures and two blocks. */
function GeneralOutline() {
    return (<>
      <div className="load-gate-row"><Skeleton h={96} r={14}/><Skeleton h={96} r={14}/><Skeleton h={96} r={14}/><Skeleton h={96} r={14}/></div>
      <Skeleton h={260} r={16}/>
      <Skeleton h={180} r={16}/>
    </>);
}

const OUTLINE_SHAPES = { home: HomeOutline, overview: OverviewOutline, list: ListOutline, general: GeneralOutline };
