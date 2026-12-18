/* Page speed in plain words (CRO Site health, owner 10 Dec 2026): the one place for what every speed measurement is
 * called, what its figure says and what it means for shoppers. Google's limits and the good / needs work / poor
 * ratings come from the server (modules/cro/site_health.py LIMITS, speed_tests.py LAB_SCORE), never from here. */

/** A figure rounded UP to two decimals. Every Google limit is a whole hundredth and a figure equal to a limit counts
 * as the better side, so rounding up keeps the shown figure on the same side as its rating: 2501 ms is rated "needs
 * work" and shows 2.51 s, never 2.50 s. The tiny allowance stops 1.1 * 100 = 110.00000000000001 rounding up to 111 (1,100 ms read as 1.11 s). */
const upToHundredth = (x) => (Math.ceil(x * 100 - 1e-9) / 100).toFixed(2);

/** Seconds with two decimals, rounded up (see upToHundredth). */
export function fmtSeconds(ms) {
    if (ms === null || ms === undefined || ms === '' || Number.isNaN(Number(ms))) return '—';
    return `${upToHundredth(Number(ms) / 1000)} s`;
}

/**
 * Every measurement: `label` is the plain words the figure follows ("Main content shows in" 1.44 s), `name` Google's
 * full name, `shoppers` one line on what it means for a shopper. `lab` marks the lab-only ones.
 */
export const MEASURES = {
    lcp: {
        label: 'Main content shows in',
        name: 'Largest Contentful Paint (LCP)',
        shoppers: 'When the main photo or headline is on screen. The longer it takes, the more shoppers leave before they see the product.',
    },
    inp: {
        label: 'Page reacts to a tap in',
        name: 'Interaction to Next Paint (INP)',
        shoppers: 'How quickly a tap on a button, size or photo shows a response. A slow answer feels broken, so shoppers tap again or give up.',
    },
    cls: {
        label: 'Page jumps while loading',
        name: 'Cumulative Layout Shift (CLS)',
        shoppers: 'How much the page moves while it loads (0 = not at all). Jumps make shoppers lose their place or tap the wrong thing.',
    },
    fcp: {
        label: 'First text or picture shows in',
        name: 'First Contentful Paint (FCP)',
        shoppers: 'Until then the shopper looks at a blank screen and may think the link is broken.',
    },
    ttfb: {
        label: 'Store starts answering in',
        name: 'Time to First Byte (TTFB)',
        shoppers: "How long Shopify's server takes to start sending the page. Every other step waits for it.",
    },
    tbt: {
        label: 'Page is too busy to react for',
        name: 'Total Blocking Time (TBT)',
        shoppers: 'Time the page cannot answer a tap while it loads, mostly from apps and scripts. Lab tests use it in place of INP.',
        lab: true,
    },
    si: {
        label: 'Page looks complete in',
        name: 'Speed Index',
        shoppers: 'How quickly the visible part of the page fills in.',
        lab: true,
    },
};
/** The measurements of real visits (Shopify and Google's visitor report), in the order shown. */
export const FIELD_KEYS = ['lcp', 'inp', 'cls', 'fcp', 'ttfb'];
/** The lab test's timings, in the order shown. */
export const LAB_KEYS = ['lcp', 'tbt', 'cls', 'fcp', 'si'];

/** One figure in its own unit: seconds, or the layout shift as Google writes it. */
export function fmtMeasure(key, v) {
    return key === 'cls' ? fmtShift(v) : fmtSeconds(v);
}

/** The plain sentence for one figure: "Main content shows in 1.44 s", "Page jumps while loading: 0.16". */
export function sayMeasure(key, v) {
    const m = MEASURES[key];
    if (!m) return '';
    return key === 'cls' ? `${m.label}: ${fmtShift(v)}` : `${m.label} ${fmtSeconds(v)}`;
}

/** The change against the comparison days in words ("0.12 s slower than before"); null without a comparison. */
export function changeText(key, change) {
    if (change === null || change === undefined || Number.isNaN(Number(change))) return null;
    const c = Number(change);
    if (c === 0) return 'no change vs before';
    // A change is rounded to the nearest hundredth: it has no limit to stay on the right side of. A change too small
    // for that is said in milliseconds (times) or as "under 0.01" (jumping), never as 0.00.
    const near = (x) => (Math.round(Math.abs(x) * 100) / 100).toFixed(2);
    if (key === 'cls') return `${near(c) === '0.00' ? 'under 0.01' : near(c)} ${c > 0 ? 'more' : 'less'} jumping than before`;
    const amount = Math.abs(c) < 5 ? `${Math.round(Math.abs(c) * 10) / 10} ms` : `${near(c / 1000)} s`;
    return `${amount} ${c > 0 ? 'slower' : 'faster'} than before`;
}

/** A layout shift as Google writes it, rounded up (0.101 -> 0.11, rated "needs work"), and "none" for 0. */
export function fmtShift(v) {
    if (v === null || v === undefined || v === '' || Number.isNaN(Number(v))) return '—';
    return Number(v) === 0 ? 'none' : upToHundredth(Number(v));
}

/** Google's limits as one line ("Good: 2.50 s or less · poor above 4.00 s"), from the server's `limits`. */
export function limitText(key, limits) {
    const l = limits?.[key];
    if (!l) return '';
    const f = key === 'cls' ? (x) => Number(x).toFixed(2) : fmtSeconds;
    return `Good: ${f(l.good)} or less · poor above ${f(l.poor)}`;
}

/** Google's good limit alone ("2.50 s or less"), from the server's `limits`; '' without one. */
export function goodIs(key, limits) {
    const l = limits?.[key];
    return l ? `${benchFigure(key, l.good)} or less` : '';
}

/** Google's rating as a mark: colour plus a word, so it is never told by colour alone. */
export const RATING = {
    good: { label: 'Good', lane: 'lane-live' },
    needs_improvement: { label: 'Needs work', lane: 'lane-event' },
    poor: { label: 'Poor', lane: 'lane-due' },
};

/** Google's lab score (0-100) in words, by the server's rating of it. */
export const SCORE_WORDS = {
    good: 'Fast',
    needs_improvement: 'Could be faster',
    poor: 'Slow',
};

/** The Core Web Vitals of the Overview's speed tile and the busiest-pages tables. `short` is what the screen shows
 * (owner, 11 Dec 2026: no LCP / INP / CLS on screen); Google's name is only in `help`, the hover text. */
export const VITALS = [
    { key: 'lcp', short: 'Page shows', label: 'Main content shows', help: 'How long until the main photo or headline is on screen. Good: 2.5 s or less. (Google: Largest Contentful Paint, LCP.)' },
    { key: 'inp', short: 'Reacts to a tap', label: 'Reacts to a tap', help: 'How long the page takes to answer a tap or click. Good: 0.2 s or less. (Google: Interaction to Next Paint, INP.)' },
    { key: 'cls', short: 'Page jumps', label: 'Page jumps while loading', help: 'How much the page moves while it loads. Good: 0.1 or less. (Google: Cumulative Layout Shift, CLS.)' },
];

/** How much a page jumps, in words, by Google's rating of it (CLS has no unit a shopper knows). */
export const JUMP_WORDS = { good: 'Hardly', needs_improvement: 'A bit', poor: 'A lot' };

/** A vital in plain words for the Overview tile: times in seconds ("1.48 s", a tap's 152 ms as "0.16 s"), a page's
 * jumps as a word from its rating ("Hardly"); a figure without a rating keeps its number. */
export function plainVital(key, v, rating) {
    if (v === null || v === undefined || Number.isNaN(v)) return '—';
    if (key === 'cls') return JUMP_WORDS[rating] ?? fmtShift(v);
    return fmtSeconds(v);
}

/** A vital's p75 for the compact tables: LCP in seconds and CLS as a plain number, both rounded up like every figure
 * here, INP in whole milliseconds (the server already gives whole ms, rounded half up). */
export function fmtVital(metric, v) {
    if (v === null || v === undefined || Number.isNaN(v)) return '—';
    if (metric === 'cls') return upToHundredth(Number(v));
    if (metric === 'lcp') return `${upToHundredth(v / 1000)} s`;
    return `${Math.round(v)} ms`;
}

/**
 * Google's lab fixes in plain words, by Lighthouse audit id (Lighthouse 13, checked 10 Dec 2026). A fix not listed
 * keeps Google's own title, so a new one still shows.
 */
const FIX_WORDS = {
    'mainthread-work-breakdown': 'The page does too much work before it can react (apps and scripts)',
    'bootup-time': 'Scripts take too long to run (often apps and tracking tags)',
    'image-delivery-insight': 'Photos are bigger than they need to be',
    'render-blocking-insight': 'Files hold up the first picture; load them later',
    'lcp-discovery-insight': 'The main photo is found late; load it first',
    'lcp-breakdown-insight': 'The main photo takes long to arrive',
    'document-latency-insight': 'The page itself is slow to arrive',
    'third-parties-insight': 'Outside services (apps, chat, tracking) slow the page',
    'unused-javascript': 'Scripts are loaded that the page does not use',
    'unused-css-rules': 'Style files are loaded that the page does not use',
    'legacy-javascript-insight': 'Old-style scripts are bigger than needed',
    'cls-culprits-insight': 'Things move while the page loads (photos or banners without a set size)',
    'font-display-insight': 'Text waits for its font to load',
    'network-dependency-tree-insight': 'Files wait for one another before they load',
    'cache-insight': 'Files are not kept by the browser for the next visit',
    'dom-size-insight': 'The page is built from too many parts',
    'long-tasks': 'Long pieces of work block taps',
    'duplicated-javascript-insight': 'The same script is loaded twice',
    'forced-reflow-insight': 'Scripts make the browser redo the layout',
    'viewport-insight': 'The page is not set up for phone screens',
};

const SAVING_WORDS = {
    LCP: (t) => `main content could show about ${t} sooner`,
    FCP: (t) => `first text could show about ${t} sooner`,
    TBT: (t) => `page could be busy about ${t} less`,
};

/** A lab fix as one line: plain words and Google's own estimate of its biggest time saving, when it gives one. The
 * savings are not added up: Google's estimates for different measures overlap. */
export function fixText(fix) {
    const words = FIX_WORDS[fix?.id] ?? fix?.title ?? 'A fix Google suggests';
    const [key, ms] = Object.keys(SAVING_WORDS).map((k) => [k, fix?.savings?.[k] ?? 0]).sort((a, b) => b[1] - a[1])[0];
    return ms > 0 ? `${words} · Google's estimate: ${SAVING_WORDS[key](fmtSeconds(ms))}` : words;
}

/** The device names the tab uses, mobile first. */
export const DEVICES = [
    { key: 'mobile', label: 'Phones', shopify: 'Mobile' },
    { key: 'desktop', label: 'Computers', shopify: 'Desktop' },
];

/* ------------------------------------------------------------------ "Us against the benchmark"
 * Owner, 18 Dec 2026 (docs/plans/cro-speed-benchmark.md). The best competitor, our place and what to fix first are
 * worked out on the server (modules/cro/speed_benchmark.py); here they only get their words. */
const ON_DEVICE = { mobile: 'on phones', desktop: 'on computers' };

/** A figure on the benchmark card: a tap in whole milliseconds, as the tap section below says it ("228 ms"); no jumping
 * as "0.00", because "none" beside a competitor's name reads as "no competitor"; the others as everywhere on Site health. */
export function benchFigure(key, v) {
    if (key === 'cls' && v === 0) return '0.00';
    if (key !== 'inp' || v === null || v === undefined) return fmtMeasure(key, v);
    return `${Math.ceil(Number(v))} ms`;
}

/** The card's answer in one line: how many main figures are good, and the one to fix first with its limit. */
export function benchAnswer(b, limits) {
    if (!b.of) return 'Google has too few Chrome page loads to judge the store yet.';
    if (!b.fix) return b.of === 1 ? 'The one main figure Google has is good.' : `All ${b.of} main figures are good.`;
    const { device, key } = b.fix;
    const us = b.rows.find((r) => r.device === device && r.key === key)?.us;
    const said = { lcp: 'the main content shows in', inp: 'the page reacts to a tap in', cls: 'the page jumps while loading by' }[key];
    return `${b.good} of ${b.of} main figures ${b.good === 1 ? 'is' : 'are'} good. Fix first: ${ON_DEVICE[device]}, ${said} ${benchFigure(key, us)}; good is ${goodIs(key, limits)}.`;
}

/** 1 -> "1st", 2 -> "2nd", 11 -> "11th", 22 -> "22nd". */
export function ordinal(n) {
    const teen = n % 100 >= 11 && n % 100 <= 13;
    return `${n}${teen ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] ?? 'th'}`;
}

/** Our place among the compared competitors ("5th of 6"); '' when there is none to give. */
export function placeText(row) {
    return row.place ? `${ordinal(row.place)} of ${row.place_of}` : '';
}

/** Whose the best competitor figure is: "Pomegranate", or "John Robshaw and 2 more" when several share it. */
export function bestNames(names) {
    if (!names?.length) return '';
    return names.length === 1 ? names[0] : `${names[0]} and ${names.length - 1} more`;
}

/** Where the competitors' figures come from, for the info mark; '' when none is compared. */
export function rivalsText(b, day) {
    if (!b.competitors) return '';
    const who = b.competitors === 1 ? 'the 1 brand' : `the ${b.competitors} brands`;
    return ` Competitors: the same record${b.competitors_to ? `, 28 days to ${day(b.competitors_to)}` : ''}, for ${who} ticked "compare speed" on Competitors. Our place counts only those with a figure.`;
}

/** What to do about a figure that is not good, in one line; null for a good or missing one. `onPage` says which
 * sections it can point to: `tap` ("Why taps are slow on phones") and `lab` (the lab test's fixes). */
export function benchAdvice(row, onPage = {}) {
    if (!row.rating || row.rating === 'good') return null;
    if (row.key === 'inp' && row.device === 'mobile' && onPage.tap) return 'See "Why taps are slow on phones" below for what to fix.';
    return {
        lcp: `Make the top photo smaller and let it load first.${onPage.lab ? ' The lab test below lists the biggest fix for each page.' : ''}`,
        inp: 'Apps and tracking scripts keep the page busy. Remove the ones we do not need and load the rest later.',
        cls: 'Give photos, banners and app blocks a fixed space, so nothing moves while they load.',
        fcp: 'Fewer apps and scripts should load before the page shows.',
        ttfb: 'Ask the developer which apps and theme code slow down every page.',
    }[row.key];
}

/* ------------------------------------------------------------------ "Why taps are slow on phones"
 * CRO tap checks (owner, 16 Dec 2026; docs/plans/cro-tap-checks.md). The checks, fixes, places and people come from
 * the server (modules/cro/tap_checks.py); these are only the words around them. */

/** A checklist item's state as a word on its colour, so it is never told by colour alone. */
export const TAP_STATE = {
    red: { label: 'Fix', lane: 'lane-due' },
    amber: { label: 'Look at', lane: 'lane-event' },
};

/** Google's tap figure covers 28 days, so a fix is judged about this many days after it was marked Done. */
export const TAP_JUDGE_DAYS = 28;

/** The day to judge a fix marked Done on `day` (YYYY-MM-DD), as YYYY-MM-DD. */
export function judgeFrom(day) {
    const d = new Date(`${day}T00:00:00Z`);
    d.setUTCDate(d.getUTCDate() + TAP_JUDGE_DAYS);
    return d.toISOString().slice(0, 10);
}

/** The section's answer line: our phone tap response against Google's limit and the competitors with a figure. */
export function tapAnswer(tap) {
    if (tap.inp === null || tap.inp === undefined) return 'Google has no phone tap figure for the store yet.';
    const verdict = tap.inp <= tap.goal ? 'that is good' : `good is ${tap.goal} ms or less`;
    const c = tap.competitors ?? {};
    const rivals = !c.with_figure ? ''
        : c.faster === c.with_figure ? ` All ${c.with_figure} competitors we track with a figure are faster.`
        : ` ${c.faster} of the ${c.with_figure} competitors we track with a figure ${c.faster === 1 ? 'is' : 'are'} faster.`;
    return `On phones, our pages react to a tap in ${tap.inp} ms; ${verdict}.${rivals} (Google's figure for real Chrome visits over 28 days.)`;
}

