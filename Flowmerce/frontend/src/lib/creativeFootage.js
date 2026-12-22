/* Creative > To make: words and small rules of a brief's footage and product box (step 4, part B, owner 22 Dec 2026;
 * docs/plans/creative-material.md). No packages, so the tests run it as it is. */

/** Whole cents as a price: 12900, 'USD' -> $129; 4950 -> $49.50. */
export function price(cents, currency) {
    if (cents == null) return '';
    return new Intl.NumberFormat('en-US', { style: 'currency', currency: currency || 'USD', minimumFractionDigits: cents % 100 ? 2 : 0 }).format(cents / 100);
}

/** One price, or the lowest to the highest. */
export function priceRange(p) {
    if (p.priceFrom == null) return null;
    return p.priceFrom === p.priceTo ? price(p.priceFrom, p.currency) : `${price(p.priceFrom, p.currency)} to ${price(p.priceTo, p.currency)}`;
}

export const soldLine = (p) => (p.sold == null ? null : `${p.sold.toLocaleString('en-US')} in the last ${p.soldDays} days`);

/** The brief's own photos that still say something: both prints of a print swap, or the product while none is shown. */
export const ideaPhotos = (photos, product) => (product && photos.length < 2 ? [] : photos);

/** The folder of a file in Dropbox on the web, with the file open. It opens for people who have that folder. */
export function dropboxLink(path) {
    const parts = path.split('/');
    const name = parts.pop();
    return `https://www.dropbox.com/home${parts.map(encodeURIComponent).join('/')}?preview=${encodeURIComponent(name)}`;
}

/** Words worth searching for: the original ad's code and the product's name, so nobody starts from nothing. */
export function searchIdeas(brief, product) {
    const code = brief.ad ? /^[A-Za-z]+[\s-]*\d+/.exec(brief.ad.name)?.[0] : null;
    const title = (product?.title ?? brief.product ?? '').split(/[|,–-]/)[0].trim();
    return [...new Set([code, title].filter((x) => x && x.length > 1))];
}
