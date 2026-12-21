/**
 * Instagram > Sales and the tracked links (owner, 18 Dec 2026; docs/plans/instagram-sales-and-creator-finder.md, phase
 * A): the plain helpers behind the page, kept out of the JSX so node tests can check them. Which orders count as
 * Instagram is the server's rule (backend modules/instagram/sales.py); these only shape what it sends for the screen.
 * Money comes as whole cents in the shop's currency, or null when the person may not see money or when two
 * currencies cannot be added: null always shows as "—", never as 0.
 */
import { money } from './cro.js';

export const LINE_LABEL = { ads: 'Instagram ads', own: 'Our own Instagram', shop: 'Facebook & Instagram shop' };
export const BRAND_SHORT = { ridhi: 'Ridhi', cpc: 'CPC' };
// Not the brand colours: on this chart a colour means a line, and Ridhi's red would read as Ridhi.
export const LINE_COLOR = { ads: 'var(--accent)', own: 'var(--info)' };

/** Cents in the shop's currency as money ("$1,234.50"); without a known currency the plain amount ("1,234.50"), never a
 * guessed currency; "—" for none or hidden. */
export function centsText(cents, currency) {
    if (cents === null || cents === undefined) return '—';
    return money(cents / 100, currency || '');
}

/** A share in whole percent, "27%"; "—" when there were no orders at all. */
export function shareText(share) {
    return share === null || share === undefined ? '—' : `${share}%`;
}

/** Each brand's own figure under the added one on All, "Ridhi 12 · CPC 4"; nothing when one brand is shown. */
export function brandSplit(brands, pick) {
    const entries = Object.entries(brands ?? {});
    if (entries.length < 2) return '';
    return entries.map(([b, f]) => `${BRAND_SHORT[b] ?? b} ${pick(f)}`).join(' · ');
}

/** The 13 weeks as the line chart's two series, x = each week's first day. */
export function weekSeries(weeks) {
    return ['ads', 'own'].map((line) => ({
        key: line,
        label: LINE_LABEL[line],
        color: LINE_COLOR[line],
        points: (weeks ?? []).map((w) => ({ x: w.start, y: w[line] })),
    }));
}

/** A post's short name for a link: small letters, words joined by "-", at most 40 characters ("Spring quilt Reel!" →
 * "spring-quilt-reel"). */
export function shortName(text) {
    return String(text ?? '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40).replace(/-+$/, '');
}

/**
 * A link to our shop tagged as our own Instagram: https://<shop>/<page>?utm_source=instagram&utm_medium=social&
 * utm_campaign=<campaign>[&utm_content=<content>]. `page` may be a path ("/products/quilt") or a full address on the
 * same shop; anything else, or an empty page, links to the home page. The page's own tracking values are replaced.
 */
export function trackedLink(shop, { campaign, content = '', page = '' }) {
    if (!shop || !shortName(campaign)) return '';
    const url = new URL(`https://${shop}/`);
    const given = String(page ?? '').trim();
    if (given) {
        try {
            const p = new URL(given, url);
            if (sameShop(p.host, url.host)) { url.pathname = p.pathname; p.searchParams.forEach((v, k) => { if (!k.startsWith('utm_')) url.searchParams.set(k, v); }); }
        } catch { /* not an address: the home page */ }
    }
    url.searchParams.set('utm_source', 'instagram');
    url.searchParams.set('utm_medium', 'social');
    url.searchParams.set('utm_campaign', shortName(campaign));
    if (shortName(content)) url.searchParams.set('utm_content', shortName(content));
    return url.toString();
}

/** The shop with or without "www." (Shopify sends www. to the bare address). */
const sameShop = (host, shop) => host.replace(/^www\./, '') === shop.replace(/^www\./, '');

/*
 * Sales from our own links (owner, 21 Dec 2026; docs/plans/instagram-look.md, phase D): names for the tags the server
 * sends, already cleaned to small letters, digits and dashes (backend sales_links.tag).
 */
export const LINK_NAME = { bio: 'Bio link', story: 'Story link' };
export const NO_FORMAT_NAME = 'Bio, Story and own-word links';

/** A post format tag as words ("reel" → "Reel", "static-post" → "Static post"); the links without a post format get
 * NO_FORMAT_NAME. */
export function formatName(tag) {
    const words = String(tag ?? '').replace(/-/g, ' ').trim();
    return words ? words[0].toUpperCase() + words.slice(1) : NO_FORMAT_NAME;
}

/** A link's campaign tag as the team knows it: "Bio link", "Story link", else the post's short name or the own word. */
export function linkName(campaign) {
    return LINK_NAME[campaign] ?? (campaign || 'Untitled link');
}
