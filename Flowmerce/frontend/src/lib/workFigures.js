/* The work lists' figures as plain functions (owner, 10 Dec 2026): money as "$ (₹)", the media buyer's hook and hold
 * rate formulas for the tooltips, the address of a row's funnel, and the orders the brief cards can be sorted in.
 * Used by components/workFigures.jsx and the briefs and plan pages; tested in tests/work-figures.test.mjs. */

const INR = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });

/** A dollar figure in rupees at the day's rate ("₹1,05,600"), or null without a figure or a rate: never made up. */
export function rupees(dollars, rate) {
    if (dollars === null || dollars === undefined || !rate) return null;
    return INR.format(dollars * rate);
}

// The formulas, word for word as the page shows them (the media buyer's sheet, owner's choice of 10 Dec 2026).
export const FORMULA = {
    hook: 'Hook rate = people who watched 25% of the video ÷ impressions (the media buyer\'s sheet).',
    hold: 'Hold rate = ThruPlays (watched 15 seconds, or to the end of a shorter video) ÷ impressions (the media buyer\'s sheet). '
        + 'It shows "—" for days before 10 Dec 2026, when Flowmerce did not keep ThruPlays yet.',
    watch: 'Average watch time = seconds watched ÷ plays.',
    hooks: 'Hooks tested = how many different opening lines the ads of this product (or creative) have tried, counting only ads that spent.',
    cost: 'Cost each = spend ÷ the people who reached this step.',
};

/** The address of a work-list row's funnel: one ad set, or a group of ads, over 7 or 30 days. */
export function funnelPath({ brand, days, adSet, ads }) {
    const p = new URLSearchParams({ brand, days: String(days) });
    if (adSet) p.set('ad_set', adSet);
    if (ads?.length) p.set('ads', [...ads].sort().join(','));
    return `/ads/plan/funnel?${p}`;
}

// How the brief cards can be ordered ("click a column to sort" for cards that are not a table).
export const BRIEF_SORTS = [
    { key: 'priority', label: 'Priority (the sheet\'s order)' },
    { key: 'purchases', label: 'Most purchases' },
    { key: 'roas', label: 'Best ROAS, last 30 days' },
    { key: 'hooks', label: 'Fewest hooks tested' },
];
const BRIEF_KEY = {
    priority: (b) => [b.cross ? 1 : 0, b.priority],
    purchases: (b) => [-(b.results.creative?.purchases ?? b.results.lifetime.purchases ?? 0)],
    roas: (b) => [-(b.results.last_30.roas ?? -1)],
    hooks: (b) => [b.hooks_tested ?? 0],
};

/** The brief cards in the chosen order; ties keep the server's order. Returns a new list. */
export function sortBriefs(blocks, by = 'priority') {
    const key = BRIEF_KEY[by] ?? BRIEF_KEY.priority;
    return blocks.map((b, i) => ({ b, k: [...key(b), i] })).sort((x, y) => {
        for (let n = 0; n < x.k.length; n++)
            if (x.k[n] !== y.k[n]) return x.k[n] - y.k[n];
        return 0;
    }).map(({ b }) => b);
}
