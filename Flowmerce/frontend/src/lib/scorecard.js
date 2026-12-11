/**
 * The article scorecard's words and figures (owner, managers' meeting 10 Dec 2026), shared by the scorecard list
 * (views/Analytics.jsx, "Article scorecard") and the drawer (components/articleScorecard.jsx). The server works the
 * figures out (services/scorecard.py); this file only says them. "—" means no data, never 0.
 */
import { money } from './cro.js';

export const PICTURE_LABEL = {
    ai_banner: 'AI banner',
    ai_lifestyle: 'AI lifestyle',
    catalogue: 'Catalogue photo',
    not_recorded: 'Not recorded',
    none: 'No picture',
};

// How many pictures of a kind the text has, said in a sentence: one and more than one.
const PICTURES_IN_TEXT = {
    ai_banner: ['AI banner', 'AI banners'],
    ai_lifestyle: ['AI lifestyle picture', 'AI lifestyle pictures'],
    catalogue: ['catalogue photo', 'catalogue photos'],
    not_recorded: ['not recorded', 'not recorded'],
};

export const PICTURE_HELP = 'Not recorded: the picture was uploaded in Shopify, so Flowmerce cannot say how it was made.';

/** "AI banner · 4 in text": the featured picture's kind and how many pictures the text has. */
export function pictureSummary(madeOf) {
    const inText = Object.values(madeOf.inline ?? {}).reduce((sum, n) => sum + n, 0);
    const featured = PICTURE_LABEL[madeOf.featured] ?? PICTURE_LABEL.none;
    return inText ? `${featured} · ${inText} in text` : featured;
}

/** The kinds of the pictures in the text, largest first, e.g. ["3 AI lifestyle pictures", "1 catalogue photo"]. */
export function inlineKinds(inline) {
    return Object.entries(inline ?? {})
        .filter(([, n]) => n > 0)
        .sort((a, b) => b[1] - a[1])
        .map(([kind, n]) => `${n} ${PICTURES_IN_TEXT[kind][n === 1 ? 0 : 1]}`);
}

/** Sales for one article: "—" while blog sales are switched off or not read yet, otherwise money and orders. */
export function salesText(row, salesOn) {
    if (!salesOn || row.revenueCents === null || row.revenueCents === undefined)
        return '—';
    const orders = `${row.orders} order${row.orders === 1 ? '' : 's'}`;
    return `${money(row.revenueCents / 100, 'USD', 0)} · ${orders}`;
}

/** Why the Sales column shows "—" for every article, or null when sales are measured. */
export function salesNote(salesOn, measured) {
    if (!salesOn)
        return 'Sales show once reading blog orders is switched on.';
    return measured ? null : 'Sales show after blog orders are first read from Shopify.';
}
