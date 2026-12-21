/*
 * Instagram > Gift orders, TEST ONLY (owner, 21 Dec 2026; docs/plans/instagram-gift-orders.md): the pure parts of the
 * screen. The delivery address and the packing-slip note live only in the open form: they go to the server in the save
 * and nowhere else (never the address bar, the browser's storage or a log), and the server checks then drops them.
 */
import { fmtDateTime } from './format.js';

export const GIFT_SQL = 'instagram_gift_orders.sql';
export const STATE_LABEL = { test: 'Test, not sent', cancelled: 'Cancelled' };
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

/** The address that opens Gift orders with the form for this round, the round's own panel closed. */
export function giftParams(search, roundId) {
    const next = new URLSearchParams(search);
    ['post', 'creator', 'collab', 'column'].forEach((k) => next.delete(k));
    next.set('tab', 'gifts');
    next.set('gift_round', roundId);
    return next;
}

export const emptyAddress = () => Object.fromEntries(ADDRESS_FIELDS.map(([k]) => [k, '']));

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
