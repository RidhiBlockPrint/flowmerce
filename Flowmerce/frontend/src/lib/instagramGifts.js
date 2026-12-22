/*
 * Instagram > Gift orders (owner, 21 and 22 Dec 2026; docs/plans/instagram-gift-orders.md, instagram-gift-go-live.md):
 * the pure parts of the screen. The delivery address and the packing-slip note live only in the open form: they go to
 * the server when speeds are compared or the gift is sent and nowhere else (never the address bar, the browser's
 * storage or a log). The server drops a test's; a real gift's it holds encrypted until Amazon has the order.
 */
import { money } from './cro.js';
import { fmtDateTime, fmtDay } from './format.js';

export const GIFT_SQL = 'instagram_gift_orders.sql';
// What the State column says, and its colour: the stored state moved on by Amazon's own figures (gifts.shown_state).
export const STATES = {
    test: ['Test, not sent', 'info'], checking: ['Checking with Amazon', 'warn'], not_sent: ['Not sent', 'crit'],
    with_amazon: ['With Amazon', 'info'], shipped: ['Shipped', 'info'], delivered: ['Delivered', 'ok'],
    problem: ['Problem', 'crit'], cancelling: ['Cancelling', 'warn'], cancelled: ['Cancelled', 'neutral'],
};
export const stateOf = (order) => order.shown_state ?? order.state;
// The address lines in order, as the server names them in its messages. The boxes ask the browser not to keep what
// is typed (autocomplete off), so a creator's address is not offered again on the team's computers.
export const ADDRESS_FIELDS = [
    ['name', 'Name'], ['line1', 'Address line 1'], ['line2', 'Address line 2 (optional)'], ['city', 'City'],
    ['state', 'State (2 letters)'], ['zip', 'ZIP code'], ['phone', 'Phone (optional)'],
];
// The handle search waits for typing to stop, then asks once.
export const SEARCH_WAIT_MS = 350;

// A round that has ended gets no gift (the server says the same and has the last word).
const ENDED_STAGES = ['declined', 'no_reply', 'closed'];

/** Whether a round can get a gift: an open round whose creator is neither forgotten nor marked Do not work with. */
export function giftable(round) {
    return !!round.creator_id && !round.creator?.do_not_work && !round.archived && !ENDED_STAGES.includes(round.stage);
}

/** The address that opens Gift orders, with the form for this round when one is given; the round's own panel closed. */
export function giftParams(search, roundId) {
    const next = new URLSearchParams(search);
    ['post', 'creator', 'collab', 'column'].forEach((k) => next.delete(k));
    next.set('tab', 'gifts');
    if (roundId) next.set('gift_round', roundId);
    return next;
}

export const emptyAddress = () => Object.fromEntries(ADDRESS_FIELDS.map(([k]) => [k, '']));

/** The form's address when it opens: what the creator sent through their private link, else empty boxes. */
export const startAddress = (link) => Object.fromEntries(ADDRESS_FIELDS.map(([k]) => [k, link?.address?.[k] ?? '']));

/** What the form says about the creator's private link, or '' when there is nothing to say. */
export function linkText(link) {
    if (link?.state === 'received') return `Filled in with the address the creator sent on ${fmtDay(link.at)}. Check it before you send.`;
    if (link?.state === 'waiting') return 'The creator has a private address link and has not sent their address yet.';
    if (link?.state === 'expired') return 'The creator\u2019s address link ran out before an address came. Make a new one on the round, or type the address.';
    if (link?.state === 'unreadable') return 'The creator sent an address, but it can no longer be read. Make a new link on the round, or type the address.';
    return '';
}

/** The search text as the server takes it, or '' while it is too short to ask (at least 2 letters of a handle). */
export function handleSearch(typed) {
    const h = String(typed ?? '').trim().replace(/^@/, '').toLowerCase();
    return /^[a-z0-9._]{2,30}$/.test(h) ? h : '';
}

/** A size's key in the form: one size can sit at Amazon under two seller SKUs, and each is its own choice. A print no
 *  longer in the store has no size, so its handle is its key. */
export const choiceKey = (c) => (c.gone ? `gone|${c.handle}` : `${c.variant_id}|${c.seller_sku ?? ''}`);

/** The most of a size that can be picked: none when Amazon does not hold it, else up to the per-size cap. */
export function mostOf(choice, maxEach) {
    if (!choice.at_amazon) return 0;
    return Math.max(0, Math.min(maxEach, choice.fulfillable ?? 0));
}

/** Amazon's stock in words, with the time Flowmerce last read it (not Amazon's own report time). */
export function stockText(choice) {
    if (choice.gone) return 'No longer in the store';
    if (!choice.at_amazon) return 'Not at Amazon';
    const when = choice.as_of ? ` · as of ${fmtDateTime(choice.as_of)}` : '';
    return `${choice.fulfillable ?? 0} at Amazon${when}`;
}

/** The order lines from the quantities picked ({key: n}), as the server takes them. */
export function pickedLines(choices, picked) {
    return choices.filter((c) => !c.gone && (picked[choiceKey(c)] ?? 0) > 0)
        .map((c) => ({ variant_id: c.variant_id, seller_sku: c.seller_sku, quantity: picked[choiceKey(c)] }));
}

/** What the form sends to make a test order: its id is made once per open form, so a double click saves once. */
export function giftBody({ id, roundId, lines, speed, note, address }) {
    return { id, collab_id: roundId, items: lines, speed, note, address: { ...address, country: 'US' } };
}

/** The order's items in one line: "Indigo Quilt Queen × 2, Runner × 1". */
export function itemsText(items) {
    return (items ?? []).map((x) => `${x.product} ${x.size} × ${x.quantity}`).join(', ') || '—';
}

/** Cents as money: "$129.99"; '—' when it is not known or hidden from this person. */
export function moneyText(cents, currency) {
    if (cents === null || cents === undefined) return '—';
    return money(cents / 100, currency || 'USD');
}

/** The sizes with Amazon's stock now ({seller SKU: units}) instead of the stored figure; unchanged when it was not read. */
export function withStockNow(choices, stock) {
    if (!stock) return choices;
    return choices.map((c) => (c.at_amazon && c.seller_sku in stock ? { ...c, fulfillable: stock[c.seller_sku], as_of: null, now: true } : c));
}

/** What a comparison of speeds was made for: another size, quantity or address needs a new one. */
export const quoteKey = (lines, address) => JSON.stringify([lines, address]);

/** "21 Dec to 23 Dec", one day when both are the same, '—' when Amazon gives none. */
export function arrivalText({ arrive_from: from, arrive_by: by }) {
    if (!from && !by) return '—';
    return !from || !by || from === by ? fmtDay(by ?? from) : `${fmtDay(from)} to ${fmtDay(by)}`;
}

/** The chosen seller SKUs Amazon gave no price for: their price is typed. */
export const unpriced = (lines, prices) => [...new Set(lines.map((x) => x.seller_sku))].filter((sku) => !prices?.[sku]);

/** A typed amount in cents, or null when it is not an amount above 0. */
export function typedCents(text) {
    const m = /^\$?(\d{1,6})(?:\.(\d{1,2}))?$/.exec(String(text ?? '').trim());
    const cents = m ? Number(m[1]) * 100 + Number((m[2] ?? '').padEnd(2, '0')) : 0;
    return cents > 0 ? cents : null;
}

/** What the gift's products are worth at Amazon's price (typed where Amazon gives none); null while one is missing. */
export function valueCents(lines, prices, typed) {
    let sum = 0;
    for (const x of lines) {
        const cents = prices?.[x.seller_sku]?.price_cents ?? typedCents(typed?.[x.seller_sku]);
        if (!cents) return null;
        sum += cents * x.quantity;
    }
    return sum;
}

/** Whether the server's answer leaves the form open: not sent, and it may be corrected and sent again. */
export const canCorrect = (order) => order.state === 'not_sent' && !order.locked;

/** Whether Cancel is offered: the server and Amazon have the last word on a gift already with Amazon. */
export const canCancel = (order) => ['test', 'not_sent', 'with_amazon'].includes(stateOf(order));
