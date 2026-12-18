/**
 * What the address bar holds, so a link someone shares opens the same view and the Back button steps through the
 * pages a person actually saw (owner approved 18 Dec 2026, after the Ads tester review). Plain functions (no React,
 * no browser) so they run under `node --test`; lib/nav.js and lib/app.jsx apply them.
 *
 * - Brand: the address always names the brand chosen in the top bar (`?brand=ridhi`, `?brand=cpc`, `?brand=all`). The
 *   top bar stays the only brand switch: pages never set the brand in the address, the frame keeps it in step.
 *   Opening a link that names a brand the person may see selects that brand, as a click on the top bar would.
 * - Back steps: moving to another tab is a new step; a filter change replaces the current step, so Back does not walk
 *   through every filter click.
 * - Depth: each step remembers how many Flowmerce steps came before it in this browser tab, so the top bar's Back
 *   button goes back only to a Flowmerce page and otherwise to the page's parent.
 *
 * Error strategy: nothing here fails loudly. A link naming a brand the person may not see keeps the current brand
 * (lib/app.jsx logs why); the server checks access on every request anyway.
 */

export const BRAND_PARAM = 'brand';
export const ALL_BRANDS = 'all';
/** The key under which a history step stores its depth (history.state is shared with Next.js, so the name is ours). */
export const DEPTH_KEY = 'fmDepth';

/** The brand a link names, if the person may see it: 'all', a brand id from `brandIds`, or null. */
export function brandFromLink(query, brandIds) {
    const named = new URLSearchParams(query).get(BRAND_PARAM);
    if (named === ALL_BRANDS || brandIds.includes(named))
        return named;
    return null;
}

/** The query string with the brand set to `brand` (a new string; the one passed in is not changed). */
export function withBrand(query, brand) {
    const next = new URLSearchParams(query);
    next.set(BRAND_PARAM, brand);
    return next.toString();
}

/**
 * What the frame does when a link or a click changes the address, given the brand on screen:
 * { adopt: id } when the address names another brand the person may see (a shared link, an alert);
 * { write: query } when the address names no brand, or one they may not see, so it gets the brand on screen; null
 * when the two already agree.
 */
export function brandStep(query, current, brandIds) {
    const named = brandFromLink(query, brandIds);
    if (named === current)
        return null;
    if (named)
        return { adopt: named };
    return keptBrandStep(query, current);
}

/**
 * What the frame does when Back or Forward reaches a step: the brand chosen in the top bar stays, even when that step
 * was viewed on another brand (owner, 18 Dec 2026), so { write: query } puts the brand on screen into its address;
 * null when it already shows it.
 */
export function keptBrandStep(query, current) {
    const write = withBrand(query, current);
    // Already written (a brand on screen the person may no longer see): writing again would never settle.
    return write === new URLSearchParams(query).toString() ? null : { write };
}

/** The brand to start with: the link's, else the one remembered in this browser if the person may still see it, else
 *  all brands. */
export function startingBrand(query, remembered, brandIds) {
    const named = brandFromLink(query, brandIds);
    if (named)
        return named;
    return remembered === ALL_BRANDS || brandIds.includes(remembered) ? remembered : ALL_BRANDS;
}

/**
 * The query a page asked for, with the brand of the address it replaces: a page never changes the brand, and a page
 * that built its query from an older copy of the address (just after a top-bar click) does not undo that click.
 */
export function keepBrand(nextQuery, currentQuery) {
    const brand = new URLSearchParams(currentQuery).get(BRAND_PARAM);
    const next = new URLSearchParams(nextQuery);
    if (brand)
        next.set(BRAND_PARAM, brand);
    else
        next.delete(BRAND_PARAM);
    return next.toString();
}

/** Whether a change of address is a new Back step ('push') or replaces the current one ('replace'). */
export function addressStep(currentQuery, nextQuery, { replace = false } = {}) {
    const tabOf = (q) => new URLSearchParams(q).get('tab') ?? '';
    if (tabOf(currentQuery) !== tabOf(nextQuery))
        return 'push';
    return replace ? 'replace' : 'push';
}

/**
 * The depth of a history step: the one it stored; for a step Next.js made on its own (a sidebar link), one more than
 * the last seen; 0 for the first Flowmerce page in this browser tab, and for a step reached with Back or Forward that
 * stored none (made before 18 Dec 2026): nothing is known about what lies before it, so Back must not leave from it.
 */
export function depthOnArrival(state, lastDepth, { byBack = false } = {}) {
    const stored = state?.[DEPTH_KEY];
    if (Number.isInteger(stored))
        return stored;
    if (byBack || lastDepth === null || lastDepth === undefined)
        return 0;
    return lastDepth + 1;
}

/** A step's address without the brand, so a top-bar click while a panel is open does not make it another step. */
export function stepKey(pathname, query) {
    const q = new URLSearchParams(query);
    q.delete(BRAND_PARAM);
    const rest = q.toString();
    return rest ? `${pathname}?${rest}` : pathname;
}

/**
 * How many steps Back must go to close what is open and land on `target` (both step keys): follows `cameFrom` (each
 * step this page load added, to the step it was added on) from `here`. A creator's round opened from the creator is two
 * steps, so closing the round goes back past both. 0 when `target` is not on that path within `maxSteps` (the depth of
 * the step on screen, so Back never leaves Flowmerce), when the path runs in a circle (a creator opened again from their
 * round), or when the panel came from a shared link: then the address is replaced instead.
 */
export function stepsBackTo(cameFrom, here, target, maxSteps) {
    const seen = new Set();
    let steps = 0;
    let at = here;
    while (at !== target) {
        if (!cameFrom.has(at) || seen.has(at) || steps >= maxSteps)
            return 0;
        seen.add(at);
        at = cameFrom.get(at);
        steps += 1;
    }
    return steps;
}

/** A link to an app page that names the brand on screen, as the address does (sidebar links, so a click on the page
 *  already open is no new step and a link opened in a new browser tab keeps the brand). */
export function linkWithBrand(to, brand) {
    const [path, query = ''] = to.split('?');
    return `${path}?${withBrand(query, brand)}`;
}

/** Whether the top bar's Back button may go back one step: only when an earlier Flowmerce page is there. */
export function backStaysInApp(state) {
    return (state?.[DEPTH_KEY] ?? 0) > 0;
}

/**
 * A choice a page keeps in the address (a filter, a sort, a view), so a shared link opens the same view (owner,
 * 18 Dec 2026): the value the address names when it is one of `allowed` (any non-empty value when `allowed` is null),
 * else `fallback`. A value the page no longer offers falls back quietly.
 */
export function choiceFrom(query, key, { allowed = null, fallback = '' } = {}) {
    const named = new URLSearchParams(query).get(key);
    if (!named)
        return fallback;
    if (allowed && !allowed.includes(named))
        return fallback;
    return named;
}

/** The query with `key` set to `value`; the fallback is left out, so the address stays short for the usual view. */
export function withChoice(query, key, value, fallback = '') {
    const next = new URLSearchParams(query);
    if (value === fallback || value === '' || value === null || value === undefined)
        next.delete(key);
    else
        next.set(key, value);
    return next.toString();
}

/** The choice a link names, if the list on screen offers it (`offered`: its keys); else '' (all). A link may be older
 *  than the list (a check type since renamed) or come from the other brand, and must never show an empty list under
 *  "All". */
export function offeredChoice(offered, chosen) {
    return chosen && offered.includes(chosen) ? chosen : '';
}

/** The SEO pages' date range presets and how many days each covers (lib/app.jsx presetRange). In the address as
 *  `range=28d`; a custom range is `range=custom&from=YYYY-MM-DD&to=YYYY-MM-DD`. */
export const RANGE_DAYS = { '7d': 7, '28d': 28, '3m': 91, '6m': 182, '12m': 365 };
const RANGE_PRESETS = Object.keys(RANGE_DAYS);
const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** The date range a link names: { preset } or { preset: 'custom', from, to }, or null when it names none (or a custom
 *  range with a missing or back-to-front day). */
export function rangeFromLink(query) {
    const q = new URLSearchParams(query);
    const preset = q.get('range');
    if (RANGE_PRESETS.includes(preset))
        return { preset };
    const from = q.get('from');
    const to = q.get('to');
    if (preset === 'custom' && DAY.test(from ?? '') && DAY.test(to ?? '') && from <= to)
        return { preset: 'custom', from, to };
    return null;
}

/** The query naming `range` (a preset, or a custom range with its two days). */
export function withRange(query, range) {
    const next = new URLSearchParams(query);
    next.set('range', range.preset);
    if (range.preset === 'custom') {
        next.set('from', range.from);
        next.set('to', range.to);
    }
    else {
        next.delete('from');
        next.delete('to');
    }
    return next.toString();
}

/** Whether a link's range and the one on screen are the same range (a preset's days move with the calendar, so two
 *  presets match by name). */
export function sameRange(a, b) {
    if (!a || !b || a.preset !== b.preset)
        return false;
    return a.preset !== 'custom' || (a.from === b.from && a.to === b.to);
}

/**
 * What the frame does on an SEO range page when a link or a click changes the address, given the range on screen:
 * { adopt: range } when the address names another range (a shared link); { write: query } when it names none, so it
 * gets the range on screen; null when the two already agree.
 */
export function rangeStep(query, current) {
    const named = rangeFromLink(query);
    if (!named)
        return { write: withRange(query, current) };
    return sameRange(named, current) ? null : { adopt: named };
}

/**
 * What the frame does on an SEO range page when Back or Forward reaches a step: the range chosen on screen stays, even
 * when that step showed another one (owner, 18 Dec 2026), so { write: query } puts it into the step's address; null
 * when it already names it.
 */
export function keptRangeStep(query, current) {
    return sameRange(rangeFromLink(query), current) ? null : { write: withRange(query, current) };
}
