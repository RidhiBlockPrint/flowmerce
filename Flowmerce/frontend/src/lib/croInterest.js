/* CRO > Customer interest (owner, 14 Dec 2026; docs/plans/cro-customer-interest.md): the words the page uses, from the
 * /api/cro/interest answer (modules/cro/interest.py). Pure functions only, so tests can check them without a browser.
 * The page compares shares (a group's part of all views, and of all pieces sold), so every line says the share now
 * and before, and the group's sales per 1,000 views against the whole store's. */
import { fmtDate, fmtInt } from './format.js';
import { money, shareText } from './cro.js';

/** The four lists, in the page's order: the tab, what the list means (`lead`, behind the info mark) and what to do. */
export const INTEREST_CARDS = [
    { key: 'push', tab: 'Push these', title: 'Push these', lead: 'Wanted more than before, and they sell well.',
        todo: 'Give them more ads, homepage space, emails and stock.' },
    { key: 'easy', tab: 'Send more visitors', title: 'Few see them, but they sell', lead: 'More sold per view than the whole store.',
        todo: 'Give them more ads and links, or offer them with a tablecloth.' },
    { key: 'fix', tab: 'Fix the page', title: 'Looked at, not bought', lead: 'Many views, few sales.',
        todo: 'Check price, photos, sizes and delivery time.' },
    { key: 'gaps', tab: 'We don’t sell', title: 'Searched for, we don’t sell', lead: 'None of our product names have these words.',
        todo: 'Add a product, or use these words in a name.' },
];

/** The page's tabs: the four lists with how many lines each has, then the figures. Only the figures while the lists wait for weeks. */
export function interestTabs(d) {
    const figures = { key: 'figures', label: 'All figures' };
    return d.complete ? [...INTEREST_CARDS.map((c) => ({ key: c.key, label: `${c.tab} (${cardItems(d.cards, c.key).length})` })), figures] : [figures];
}

/** What the bars of a list show: for Push these, the share of pieces sold now against before; for the other two, pieces sold per
 * 1,000 views against the whole store. */
export const barWords = (key) => (key === 'push' ? { now: 'Share of pieces sold now', mark: '4 weeks before' } : { now: 'Sold per 1,000 views', mark: 'Whole store' });

/** One bar per line of a list: its figure as text, and the bar and the mark as parts (0-100) of the longest in the list.
 * `mark` is null when there is nothing to compare with. */
export function bars(key, rows, storeRate) {
    const now = (r) => (key === 'push' ? r.unit_share : r.per_1000) ?? 0;
    const mark = (r) => (key === 'push' ? r.unit_share_before : storeRate) ?? null;
    const top = Math.max(...rows.flatMap((r) => [now(r), mark(r) ?? 0]), 0) || 1;
    const part = (v) => Math.round((v / top) * 1000) / 10;
    const text = key === 'push' ? partText : per1000Text;
    return rows.map((r) => ({ text: text(now(r)), width: part(now(r)), mark: mark(r) === null ? null : part(mark(r)), markText: mark(r) === null ? '' : text(mark(r)) }));
}

/** Beside a name under Push these: its bar shows pieces sold, so a group that is there only because more people look at it says so. */
export const pushNote = (r) => (r.unit_share_before !== null && r.unit_share_before !== undefined && (r.unit_share ?? 0) <= r.unit_share_before ? ' · more views' : '');

/** The store's figure for the weeks before. While weeks are missing the two sides cover different numbers of weeks, so there is no
 *  change then and the line says how many weeks it has. */
export function beforeOf(d, now, before) {
    return { change: d.complete ? changeOf(now, before) : null, text: `Before${d.complete ? '' : ` (${d.before?.weeks ?? 0} of 4 weeks)`}: ${fmtInt(before)}` };
}

/** A change as an arrow and whole percent: { text: '↑ 38%', up: true }. Null without a figure before. */
export function changeOf(now, before) {
    if (!before || now === null || now === undefined) return null;
    const n = Math.round((now / before - 1) * 100);
    return { text: n === 0 ? 'Same as before' : `${n > 0 ? '↑' : '↓'} ${Math.abs(n)}%`, up: n === 0 ? null : n > 0 };
}

/** The tag beside a row of the table. */
export const INTEREST_TAGS = {
    push: { tone: 'ok', label: 'Push this' },
    easy: { tone: 'accent', label: 'Send more visitors' },
    fix: { tone: 'warn', label: 'Fix the page' },
    fading: { tone: 'neutral', label: 'Fading' },
};

/** The four weeks shown: "9 Nov – 6 Dec". */
export function periodsText(recent) {
    const day = (iso) => fmtDate(iso, { day: 'numeric', month: 'short' });
    return recent ? `${day(recent.from)} – ${day(recent.to)}` : '';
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

/** The proof under a card's line: views share, pieces-sold share and sales per 1,000 views (the store's own is a tile on top). */
export function evidence(row) {
    return [
        `Views ${shareWas(row.share, row.share_before)}`,
        `Sold ${shareWas(row.unit_share, row.unit_share_before)}`,
        `${per1000Text(row.per_1000)} per 1,000 views`,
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
