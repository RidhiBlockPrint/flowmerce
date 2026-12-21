/*
 * The Flowmerce look for Instagram (owner, 21 Dec 2026; docs/plans/instagram-look.md), phase A: the plain rules behind
 * Today's plan card. Everything is counted from the Today answer the page already has (no new request), so the figures
 * follow the "Whose work" choice the server already applied.
 */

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
