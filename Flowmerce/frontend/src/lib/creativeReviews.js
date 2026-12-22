/* Creative > Customer words: its words and small rules (step 4, part C, owner 22 Dec 2026;
 * docs/plans/creative-material.md). No packages, so the tests run it as it is. */

const reviews = (n) => `${n.toLocaleString('en-US')} ${n === 1 ? 'review' : 'reviews'}`;

/** Under a product type's name: how many reviews, how many of them imported, and the stars. */
export function countLine(t) {
    return `${reviews(t.reviews)}${t.imported ? `, ${t.imported.toLocaleString('en-US')} imported` : ''}, ${t.stars} stars on average`;
}

/** What the last sorting used, and whether newer reviews wait. */
export function sortedLine(t, when) {
    if (!t.themes) return null;
    return `Sorted from ${reviews(t.used)}, ${when}.${t.fresh ? ` ${t.fresh.toLocaleString('en-US')} newer since.` : ''}`;
}

/** Sorting costs money, so the button says the most it can cost. */
export const sortLabel = (t, mostUsd) => `${t.themes ? 'Sort again' : 'Sort with Claude'} (up to $${mostUsd})`;

export const canSort = (t, fewest) => t.reviews >= fewest;

/** Only people with full access to Creative read reviews or pay for a sorting. */
export const reviewsChangeable = (levels) => !levels || levels.creative === 'full';

/** Reads page after page until the server says there is no next one; `told` hears the total so far. */
export async function readAll(readFrom, told) {
    let next = 1;
    let kept = 0;
    while (next) {
        const r = await readFrom(next);
        kept += r.kept;
        told(kept);
        next = r.next;
    }
    return kept;
}
