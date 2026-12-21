/*
 * The Flowmerce look for Instagram (owner, 21 Dec 2026; docs/plans/instagram-look.md): the plain rules behind it.
 *   Phase A, Today's plan card: counted from the Today answer the page already has (no new request), so the figures
 *   follow the "Whose work" choice the server already applied.
 *   Phase B, the Calendar: which past weeks fold into one line, the Feed preview's tiles, the chosen filters as chips.
 *   All from the month answer the calendar already has.
 *   Phase C, the post preview: where a caption is cut for "… more", the frame's shape, the story page shown.
 *   Phase D, Creators and Collaborations: engagement colour, followers bar, initials, the results' rates.
 */

import { STORY_FORMAT } from './instagram.js';

/** How many late steps Today shows before "Show all late", so today's work stays on the first screen. */
export const LATE_FOLDED = 5;

/**
 * Today's three figures from the Today answer:
 *   late          every late step (the server counts them all, even past the ones it sends);
 *   dueToday      the steps due today;
 *   postsThisWeek the posts whose Post step is due today or in the next 7 days, each post once.
 */
export function todayFigures(page) {
    const groups = page?.groups ?? {};
    const coming = [...(groups.today ?? []), ...(groups.week ?? [])];
    const posts = new Set(coming.filter((it) => it.step === 'post').map((it) => it.post_id));
    return {
        late: page?.late_total ?? (groups.late ?? []).length,
        dueToday: (groups.today ?? []).length,
        postsThisWeek: posts.size,
    };
}

/**
 * The late steps Late shows: most recent due day first (yesterday's late Script before last month's), the first
 * LATE_FOLDED of them unless `all`. The server sorts each group soonest first, so the order is turned here. Steps due
 * the same day keep the server's order.
 */
export function lateShown(late, all) {
    const recentFirst = [...(late ?? [])].sort((a, b) => (a.due_on < b.due_on) - (a.due_on > b.due_on));
    return all ? recentFirst : recentFirst.slice(0, LATE_FOLDED);
}

/** The plan card's stripe, as on Ads: red while anything is late, amber while something is due today, else green. */
export function planState(figures) {
    if (figures.late > 0) return 'red';
    if (figures.dueToday > 0) return 'amber';
    return 'green';
}

/** The plan card's one line, in plain words. */
export function planLine(figures) {
    if (figures.late > 0) return `${countText(figures.late, 'step')} late: start with the most recent.`;
    if (figures.dueToday > 0) return `Nothing late. ${countText(figures.dueToday, 'step')} due today.`;
    return 'All clear: nothing late and nothing due today.';
}

function countText(n, word) {
    return `${n} ${word}${n === 1 ? '' : 's'}`;
}
/* ---------------------------------------------------------------- phase B: the Calendar */
const DAYS_A_WEEK = 7;
/** The filters that show as chips once chosen ("Late only" is a chip of its own). */
export const FILTER_KINDS = [['purpose', 'Purpose'], ['format', 'Format'], ['pillar', 'Pillar'], ['step', 'Step'], ['person', 'Person']];

/**
 * The month grid as rows: each week of `days` (Mon-Sun) is { days }, except that in the current month (`today` falls in
 * `month`), a run of weeks wholly before today that show nothing still open folds into one { fold: true, days, from,
 * to, posts } line, so a past week is never a row of blank or finished days (owner's no-empty-space rule). What a week
 * shows is `byDay` (dayEntries for the grid's mode): in Posts its posts, open while any step is still to do; in All
 * work its steps, which are all still to do. `posts` (the grid's posts, after filters) give the line's post count.
 */
export function monthRows(days, { month, today, posts, byDay }) {
    const weeks = [];
    for (let i = 0; i < days.length; i += DAYS_A_WEEK) weeks.push(days.slice(i, i + DAYS_A_WEEK));
    const current = today.slice(0, 7) === month;
    const rows = [];
    for (const week of weeks) {
        if (!(current && foldable(week, today, byDay))) { rows.push({ days: week }); continue; }
        const last = rows[rows.length - 1];
        if (last?.fold) last.days.push(...week);
        else rows.push({ fold: true, days: [...week] });
    }
    return rows.map((row) => (row.fold ? { ...row, ...foldFacts(row.days, month, posts) } : row));
}

function foldable(week, today, byDay) {
    if (week[week.length - 1] >= today) return false;
    // An All work entry is a step still to do, so its post is open too: one rule serves both modes.
    const open = ({ post }) => (post.steps ?? []).some((s) => s.state === 'todo');
    return !week.some((day) => (byDay[day] ?? []).some(open));
}

function foldFacts(days, month, posts) {
    const inMonth = days.filter((day) => day.startsWith(month));
    const out = (posts ?? []).filter((p) => !p.archived && inMonth.includes(p.publish_day));
    const allDone = out.every((p) => !(p.steps ?? []).some((s) => s.state === 'todo'));
    return { from: inMonth[0] ?? days[0], to: inMonth[inMonth.length - 1] ?? days[days.length - 1], posts: out.length, allDone };
}

/**
 * The folded line's words, e.g. "1-13 Dec: 4 posts, all done" (`dayMonth` formats one day, e.g. "13 Dec"). "All done"
 * only when every post going out those days has nothing left to do; in All work a week can fold while one of its posts
 * still has a step due elsewhere (another week, or another person's under a filter), and then the line says only that
 * nothing is due on those days.
 */
export function foldLine(row, dayMonth) {
    const range = row.from === row.to ? dayMonth(row.to) : `${Number(row.from.slice(8))}–${dayMonth(row.to)}`;
    if (!row.posts) return `${range}: no posts`;
    return `${range}: ${row.posts} post${row.posts === 1 ? '' : 's'}, ${row.allDone ? 'all done' : 'nothing due these days'}`;
}

/** The Feed preview: the month's feed posts (no Stories, none archived), newest first, as a profile shows them. */
export function feedTiles(posts, month) {
    return (posts ?? [])
        .filter((p) => !p.archived && p.format !== STORY_FORMAT && p.publish_day?.startsWith(month))
        .sort((a, b) => String(b.publish_day + (b.publish_at ?? '')).localeCompare(String(a.publish_day + (a.publish_at ?? ''))));
}

/** How often two feed posts in a row (newest first) share a format: "two Reels in a row" counts once. */
export function backToBack(tiles) {
    return tiles.filter((t, i) => i > 0 && t.format === tiles[i - 1].format).length;
}

/** The colour the team set for a pillar in Lists; '' (neutral) for no pillar or one without a colour. */
export function pillarColour(lists, key) {
    return (key && (lists?.pillar ?? []).find((p) => p.key === key)?.colour) || '';
}

/**
 * How many of the month's feed tiles each pillar has, in the team's list order, so a missing pillar shows as 0; then
 * "No pillar" and "Other pillars" (archived or no longer on Lists) when they have any, so the counts add up to the tiles.
 */
export function pillarCounts(tiles, lists) {
    const live = (lists?.pillar ?? []).filter((p) => !p.archived);
    const rows = live.map((p) => ({ key: p.key, label: p.label, colour: p.colour || '', count: tiles.filter((t) => t.pillar === p.key).length }));
    const none = tiles.filter((t) => !t.pillar).length;
    const other = tiles.filter((t) => t.pillar && !live.some((p) => p.key === t.pillar)).length;
    return [...rows, ...(none ? [{ key: NO_PILLAR, label: 'No pillar', colour: '', count: none }] : []),
        ...(other ? [{ key: OTHER_PILLARS, label: 'Other pillars', colour: '', count: other }] : [])];
}
const NO_PILLAR = ':none';
const OTHER_PILLARS = ':other';

/** The chosen filters as chips: [{ kind, label }], e.g. "Pillar: Styling"; `choices` maps a kind to its [{ key, label }]. */
export function filterChips(filters, choices) {
    return FILTER_KINDS.filter(([kind]) => filters[kind]).map(([kind, name]) => ({
        kind, label: `${name}: ${(choices[kind] ?? []).find((c) => c.key === filters[kind])?.label ?? filters[kind]}`,
    }));
}

/*
 * Phase C, the post preview on the full post: how a follower first sees the caption, and the frame's shape. Drawn from
 * the words on screen, typed or saved.
 */

/** How many characters of a caption a follower sees under a feed post before "… more". */
export const CAPTION_SHOWN = 125;

/**
 * The caption as a follower first sees it, { text, cut }: whole when it fits in CAPTION_SHOWN characters, otherwise
 * cut at the last whole word inside them. A first word longer than that is cut where it reaches the limit.
 */
export function captionShown(caption) {
    const whole = (caption ?? '').trim();
    if (whole.length <= CAPTION_SHOWN) return { text: whole, cut: false };
    // One character more than shown: a space right after the 125th means the 125 already end on a whole word.
    const head = whole.slice(0, CAPTION_SHOWN + 1);
    const lastSpace = head.search(/\s\S*$/);
    const end = lastSpace > 0 ? lastSpace : CAPTION_SHOWN;
    return { text: whole.slice(0, end).trimEnd(), cut: true };
}

/** Stories and Reels fill a phone screen (9:16); feed pictures, carousels and any other format are 4:5. */
const TALL_FORMATS = [STORY_FORMAT, 'reel'];
export function frameShape(format) {
    return TALL_FORMATS.includes(format) ? 'tall' : 'feed';
}

/** The story page to show: the one asked for, or the last one when frames were removed while it was open. */
export function storyPageAt(asked, count) {
    return Math.max(0, Math.min(asked, count - 1));
}

/*
 * Phase D, Creators and Collaborations: the engagement colour, the followers bar, a creator's initials and the
 * Collaborations rates. From the list and results answers those pages already have.
 */

/**
 * Engagement cut-offs (owner's decision D6, 21 Dec 2026), from our own past collaborators in the 18 Dec sheets: their
 * top quarter starts at 2.49%, their median is 1.23%. Good from ENGAGEMENT_GOOD, usual from ENGAGEMENT_USUAL, low under.
 */
export const ENGAGEMENT_GOOD = 0.025;
export const ENGAGEMENT_USUAL = 0.012;

/** 'good', 'usual' or 'low' for an engagement rate (a share: 0.025 is 2.5%); '' (no colour) when there is none. */
export function engagementTone(rate) {
    if (typeof rate !== 'number' || !Number.isFinite(rate)) return '';
    if (rate >= ENGAGEMENT_GOOD) return 'good';
    return rate >= ENGAGEMENT_USUAL ? 'usual' : 'low';
}

/** The followers bar runs on a log scale from BAR_FROM followers (a sliver) to BAR_TO (full), so 5,000 and 50,000 differ. */
const BAR_FROM = 1000;
const BAR_TO = 1000000;
const BAR_LEAST = 0.04;

/** The bar's length, 0 to 1: 0 for no followers, at least BAR_LEAST for any, 1 from BAR_TO up. */
export function followersBar(followers) {
    if (typeof followers !== 'number' || followers <= 0) return 0;
    const share = Math.log10(followers / BAR_FROM) / Math.log10(BAR_TO / BAR_FROM);
    return Math.min(1, Math.max(BAR_LEAST, share));
}

/** Two letters for a creator's ring: the first two words of the name, else of the handle (linen.home → LH). */
export function creatorInitials(creator) {
    // Letters and numbers only, so an emoji in a name ("Anna 🌸Lee") never gives half a character.
    const words = (s) => String(s ?? '').split(/[\s._-]+/).map((w) => w.match(/[\p{L}\p{N}]/gu) ?? []).filter((w) => w.length);
    const named = words(creator?.display_name);
    const from = named.length ? named : words(creator?.handle);
    const letters = from.length > 1 ? from[0][0] + from[1][0] : (from[0] ?? []).slice(0, 2).join('');
    return letters.toUpperCase() || '?';
}

/** One count per another, one decimal, rounded once ("0.4", "2"); "—" when there is nothing to divide by. */
export function perText(count, per) {
    if (!per || typeof count !== 'number' || !Number.isFinite(count)) return '—';
    return String(Math.round((count / per) * 10) / 10);
}

/** Collaborations' two rates for a brand's results: posts per gift, and code orders per post ("—" without sales). */
export function collabRates(figures, salesAvailable) {
    return {
        postsPerGift: perText(figures?.posts, figures?.gifts),
        ordersPerPost: salesAvailable ? perText(figures?.code_orders, figures?.posts) : '—',
    };
}
