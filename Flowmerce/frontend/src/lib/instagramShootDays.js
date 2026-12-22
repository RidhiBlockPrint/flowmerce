/**
 * Instagram > Shoot days (owner, 22 Dec 2026; docs/plans/instagram-content-planner-fixes.md, 3.4): the words and small
 * choices of the page, kept out of the JSX so node tests can check them. Which posts stand on which day, what to have
 * ready and what could be filmed together are the server's rules (backend modules/instagram/shoot_days.py).
 */
import { fmtDate, fmtDay } from './format.js';
import { labelOf } from './instagram.js';

export const NO_PLACE = 'Place not set';
export const placeName = (lists, key) => (key ? labelOf(lists, 'place', key) : NO_PLACE);

export const postsText = (n) => (n === 1 ? '1 post' : `${n} posts`);

/** "5 shots, 22 s", "6 slides"; '' for a post without a shot plan. */
export function shotsText(shots) {
    if (!shots) return '';
    const name = shots.name.toLowerCase();
    return `${shots.count} ${name}${shots.count === 1 ? '' : 's'}${shots.seconds ? `, ${shots.seconds} s` : ''}`;
}

/** "Today · Thursday 17 December"; `day` and `today` are YYYY-MM-DD in the team's own time zone. */
export function dayTitle(day, today) {
    const words = fmtDate(day, { weekday: 'long', day: 'numeric', month: 'long' });
    return day === today ? `Today · ${words}` : words;
}

/** The posts of one day card, place by place. */
export const postsOf = (card) => card.places.flatMap((p) => p.shoots);

/** What a day's one list says: [label, lines] a store's products and sizes at a time, then what the stores share. */
export function readyLines(ready, storeNames) {
    const several = ready.stores.length > 1;
    const named = (label, brand) => (several ? `${label}, ${storeNames[brand]}` : label);
    return [
        ...ready.stores.flatMap((s) => [[named('Products', s.brand), s.products], [named('Sizes', s.brand), s.sizes]]),
        ['Props', ready.props], ['Who is needed', ready.people], ['Time of day', ready.times],
    ].filter(([, lines]) => lines.length);
}

/** What goes wrong when this post is filmed on `day`: its script comes later, or its next step is due before. */
export function lateOn(day, shoot) {
    if (!day) return '';
    if (shoot.script_due && shoot.script_due > day) return `Its script is due only on ${fmtDay(shoot.script_due)}.`;
    if (shoot.next_step && shoot.next_step.due_on < day) return `${shoot.next_step.label} is due on ${fmtDay(shoot.next_step.due_on)}, before this day.`;
    return '';
}

/** The ticked posts as the server takes them, each with the version the person saw. */
export const toMove = (shoots, ticked) => shoots.filter((s) => ticked.includes(s.post_id)).map((s) => ({ post_id: s.post_id, version: s.version }));

/** `ids` with this one in, or out when it was in. */
export const ticksWith = (ids, id) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);
