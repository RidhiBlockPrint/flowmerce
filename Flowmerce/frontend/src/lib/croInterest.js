/* CRO > Customer interest (owner, 14 Dec 2026; docs/plans/cro-customer-interest.md): the words the page uses, from the
 * /api/cro/interest answer (modules/cro/interest.py). Pure functions only, so tests can check them without a browser.
 * The page compares shares (a group's part of all views, and of all pieces sold), so every line says the share now
 * and before, and the group's sales per 1,000 views against the whole store's. */
import { fmtDate, fmtInt } from './format.js';
import { money, shareText } from './cro.js';

/** The four cards, in the page's order: what each one means and what to do about it. */
export const INTEREST_CARDS = [
    { key: 'push', title: 'Push these', lead: 'More shoppers want them than before, and they sell at least as well as the store.',
        todo: 'Give them more room: ads, the homepage, emails and stock.' },
    { key: 'easy', title: 'Few see them, but they sell', lead: 'They sell much better than the store, yet get fewer views than most.',
        todo: 'Send more visitors: ads, links from popular pages, or offer them with a tablecloth.' },
    { key: 'fix', title: 'Looked at, not bought', lead: 'Plenty of shoppers look, but few buy.',
        todo: 'Check the price, the photos, the sizes and the delivery time on these product pages.' },
    { key: 'gaps', title: 'Searched for, we don’t sell', lead: 'Shoppers search for these, but none of our product names have these words.',
        todo: 'An idea for a new product, or a product name that uses the shoppers’ own words.' },
];

/** The tag beside a row of the table. */
export const INTEREST_TAGS = {
    push: { tone: 'ok', label: 'Push this' },
    easy: { tone: 'accent', label: 'Send more visitors' },
    fix: { tone: 'warn', label: 'Fix the page' },
    fading: { tone: 'neutral', label: 'Fading' },
};

/** The two four-week periods compared: "9 Nov – 6 Dec, against 12 Oct – 8 Nov". */
export function periodsText(recent, before) {
    if (!recent) return '';
    const span = (p) => `${fmtDate(p.from, { day: 'numeric', month: 'short' })} – ${fmtDate(p.to, { day: 'numeric', month: 'short' })}`;
    return before ? `${span(recent)}, against ${span(before)}` : span(recent);
}

/** A part of all: one decimal under 10% so small groups do not all read "0%" (0.4%), whole above (15%). */
export function partText(x) {
    if (x === null || x === undefined) return '—';
    return shareText(x, x > 0 && x < 0.1 ? 1 : 0);
}

/** "15% (was 6.9%)", or "5.0% (new)" when it had none before and has some now; "—" without a figure. */
export function shareWas(now, before) {
    if (now === null || now === undefined) return '—';
    if (before === null || before === undefined) return partText(now);
    if (before === 0) return now > 0 ? `${partText(now)} (new)` : partText(now);
    return `${partText(now)} (was ${partText(before)})`;
}

/** Sales per 1,000 views as a whole number when 10 or more, else with one decimal. */
export function per1000Text(v) {
    if (v === null || v === undefined) return '—';
    return v >= 10 ? fmtInt(Math.round(v)) : String(Math.round(v * 10) / 10);
}

/** The proof under a card's line: views share, pieces-sold share and sales per 1,000 views against the store. */
export function evidence(row, totals) {
    return [
        `Views: ${shareWas(row.share, row.share_before)} of all`,
        `Pieces sold: ${shareWas(row.unit_share, row.unit_share_before)} of all`,
        `${per1000Text(row.per_1000)} sold per 1,000 views (whole store: ${per1000Text(totals?.per_1000)})`,
    ].join(' · ');
}

/** A search we have no product for: "Searched 33 times on our site · shown 87 times on Google". */
export function gapEvidence(g) {
    const parts = [];
    if (g.site) parts.push(`Searched ${fmtInt(g.site)} time${g.site === 1 ? '' : 's'} on our site`);
    if (g.google) parts.push(`shown ${fmtInt(g.google)} time${g.google === 1 ? '' : 's'} on Google`);
    const text = parts.join(' · ');
    return text ? text[0].toUpperCase() + text.slice(1) : '';
}

/** Sales (the lines' prices before discounts and refunds) in cents as money without cents ("$12,345"). */
export function salesText(cents, currency = 'USD') {
    return cents === null || cents === undefined ? '—' : money(cents / 100, currency, 0);
}

/** How far the print column can be trusted: product names say the print for only part of the views. */
export function printNote(known) {
    if (known === null || known === undefined) return '';
    return `Only ${shareText(known)} of the views are of products whose name says the print, so this view leaves the rest out. Shopify tags for the print would fill it in.`;
}

/** Why the cards are not shown yet, or null when they are. */
export function waitingText(d) {
    if (!d || d.complete) return null;
    if (!d.weeks_stored) return 'No week has been read yet. Customer interest is read once a week, on Thursdays.';
    if (d.weeks_stored < d.weeks_needed) return `${d.weeks_stored} of ${d.weeks_needed} weeks are read. The cards need the last four whole weeks and the four before them, all read from GA4.`;
    return `GA4 has product views for ${d.weeks_usable ?? 0} of the ${d.weeks_needed} weeks. The cards show once all eight have them; the figures below are from those ${d.weeks_usable ?? 0} weeks.`;
}

/** A card's items: the group rows for the first three cards, the searches for the last. */
export function cardItems(cards, key) {
    return (cards && cards[key]) || [];
}
