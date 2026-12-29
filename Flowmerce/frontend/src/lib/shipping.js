/* Shipping page helpers: category names and tones, filter chips, and plain-words text for the data source. */
import { fmtDate } from './format.js';
import { handleText } from './instagramCreators.js';
import { STATES as GIFT_STATES } from './instagramGifts.js';

/** Category -> label and pill tone. The server computes the category; the browser only displays it. */
export const CAT = {
    red: { label: 'Critical 9+ days', tone: 'crit' },
    orange: { label: 'Orange 6-8 days', tone: 'warn' },
    yellow: { label: 'Yellow 4-5 days', tone: 'warn' },
    on_track: { label: 'On track 0-3 days', tone: 'ok' },
    tracking_missing: { label: 'Tracking missing', tone: 'crit' },
    invalid: { label: 'Invalid tracking', tone: 'info' },
    checks: { label: 'Needs checks', tone: 'warn' },
    delivered: { label: 'Delivered', tone: 'ok' },
    reshipped: { label: 'Reshipped (old parcel)', tone: 'info' },
    resolved: { label: 'Resolved', tone: 'neutral' },
};

/* The active sections; a parcel listed with the rest of its order may itself be in a calmer one. */
const SECTIONS = ['tracking_missing', 'invalid', 'red', 'orange', 'yellow', 'checks', 'on_track'];
const LATE = ['red', 'orange', 'yellow'];
const HAND_CHECKS = ['tracking_missing', 'invalid', 'checks'];

/**
 * What one row of the Shipments list says about its own parcel. An order is listed in its worst parcel's section,
 * with every parcel, so a parcel that is moving fine shows its own state and why it is listed; in an order of several
 * parcels, the one that needs a hand check says so (owner, 11 Dec 2026: "Invalid tracking" showed numbers that scan).
 */
export function parcelStatus({ cat, ownCat, packages }) {
    if (ownCat && ownCat !== cat && SECTIONS.includes(cat))
        return { cat: ownCat, note: `Listed with its order: another parcel is in ${CAT[cat]?.label ?? cat}` };
    if (packages > 1 && HAND_CHECKS.includes(cat))
        return { cat, note: 'This parcel needs the check' };
    return { cat, note: '' };
}

/** The known problems of a parcel that is late, or listed with a late one ("Waiting for customer pickup"), shown on its
 *  row: from day 4 an order is listed by its age, not in Needs checks (owner, 28-29 Dec 2026), so the row must say what
 *  is wrong. None in the other sections. */
export function lateReasons({ cat, ownCat, issues }) {
    return SECTIONS.includes(cat) && (LATE.includes(cat) || LATE.includes(ownCat)) ? issues ?? [] : [];
}

/** The Overview's hand-check counts, in orders. `sections` are the server's three hand-check sections, `rows` the Hand
 *  checks list (one per order). The last three are listed orders that sit in another section: late ones, and customs or
 *  carrier holds, the only problems that stay in On track. Together they add up to the list (28 Dec 2026: the card said
 *  49, the list 51). */
export function handCheckCounts(sections, rows) {
    const listedIn = (...cats) => (rows ?? []).filter((r) => cats.includes(r.section)).length;
    return [
        { key: 'tracking_missing', tone: 'crit', label: 'tracking missing', orders: sections?.tracking_missing ?? 0 },
        { key: 'invalid', tone: 'info', label: 'invalid tracking', orders: sections?.invalid ?? 0 },
        { key: 'checks', tone: 'warn', label: 'needs checks', orders: sections?.checks ?? 0 },
        { key: 'red', tone: 'crit', label: 'critical with a known problem', orders: listedIn('red') },
        { key: 'late', tone: 'warn', label: 'orange or yellow with a known problem', orders: listedIn('orange', 'yellow') },
        { key: 'held', tone: 'warn', label: 'customs or carrier hold, 0-3 days', orders: listedIn('on_track') },
    ];
}

/** Outcomes the team can record for an order Shopify does not know about. */
export const OUTCOMES = [['delivered', 'Delivered'], ['lost', 'Lost'], ['returned', 'Returned'], ['refunded', 'Refunded'],
    ['reshipped', 'Reshipped'], ['claim_filed', 'Claim filed']];
/** Outcomes that carry a reference number: what the box asks for. */
export const OUTCOME_REF = { reshipped: 'New tracking number', claim_filed: 'Claim number' };

/** Quick filters above the shipment list. Keys are the `cat` values the API understands. Every active order is in
 *  exactly one of the sections (Critical ... Needs checks), so no order is listed under two of them. */
export const CHIPS = [
    { key: '', label: 'All active' },
    { key: 'red', label: 'Critical' },
    { key: 'orange', label: 'Orange' },
    { key: 'yellow', label: 'Yellow' },
    { key: 'on_track', label: 'On track' },
    { key: 'tracking_missing', label: 'Tracking missing' },
    { key: 'invalid', label: 'Invalid tracking' },
    { key: 'checks', label: 'Needs checks' },
    { key: 'reshipped', label: 'Reshipped' },
    { key: 'resolved', label: 'Resolved' },
    { key: 'lost', label: 'Lost' },
    { key: 'flagged', label: 'Flagged by team' },
    { key: 'delivered', label: 'Delivered', journey: true },   // owner, 12 Dec 2026: only here and in the search; the window comes from the server
    { key: 'gifts', label: 'Gift items', gifts: true },   // owner, 22 Dec 2026: gifts to creators, a list of their own (components/shippingGifts.jsx)
];

export const SORTS = [
    { key: 'priority', label: 'Most urgent first' },
    { key: 'oldest', label: 'Longest without an update' },
    { key: 'order', label: 'Order number' },
];

/**
 * How many of the Shipments drop-down filters are set (carrier, sales channel, tracking status, order date). On a phone
 * these fold behind one Filters button (owner, 8 Dec 2026), so the button shows this count: a filtered list never looks
 * like the full one. The sort folds there too but is not counted, because it never hides an order. The status chips
 * and the search box stay in view and are not counted.
 */
export function activeFilterCount({ carrier, channel, status, days }) {
    return [carrier, channel, status, days].filter(Boolean).length;
}

export const AGE_FILTERS = [
    { key: '', label: 'Any order date' },
    { key: '7', label: 'Ordered in the last 7 days' },
    { key: '14', label: 'Last 14 days' },
    { key: '30', label: 'Last 30 days' },
    { key: '60', label: 'Last 60 days' },
];

export const TEAM_LABEL = { delivered: 'Marked delivered', lost: 'Marked lost', failed: "Marked couldn't deliver", in_transit: 'Marked in transit', checked: 'Checked – number is correct' };

export const PART_LABEL = {
    shipments: 'Shipments',
    order_value: 'Order values',
    order_checks: 'Order checks',
    order_notes: 'Order notes check',
    manual_status: 'Team marks',
    sync_runs: 'Sync history',
};

export const OUTCOME = {
    will_update: { label: 'Would update', tone: 'ok' },
    skip_has_tracking: { label: 'Already has tracking', tone: 'neutral' },
    ambiguous: { label: 'Choose a package', tone: 'warn' },
    error: { label: 'Error', tone: 'crit' },
};

/** Which parts of a partial source are missing, as readable names. */
export function missingParts(source) {
    return Object.entries(source?.parts ?? {}).filter(([, v]) => v.state !== 'ok').map(([k, v]) => ({ key: k, label: PART_LABEL[k] ?? k, reason: v.reason }));
}

export function fmtMoney(value, currency) {
    if (value === null || value === undefined)
        return '—';
    try {
        return new Intl.NumberFormat('en-US', { style: 'currency', currency: currency || 'USD', maximumFractionDigits: 0 }).format(value);
    }
    catch {
        return String(Math.round(value));
    }
}

/** "1 day" / "5 days" for a number of complete days; '—' when unknown. */
export const dayText = (n) => (n === null || n === undefined ? '—' : `${n} day${n === 1 ? '' : 's'}`);

/** Plain words for the result of Settings > Integrations > Shipping > Test connection. */
export function testText(result, error) {
    if (!result)
        return error ?? 'The test did not run.';
    if (result.state === 'connected') {
        const readable = Object.entries(result.tables ?? {}).filter(([, v]) => v.readable).map(([k]) => k.replace(/_/g, ' '));
        return `Connected. ${result.rows ?? 0} shipments readable (order values ${result.orderValues ? 'available' : 'not available'}). Tables read: ${readable.join(', ')}.${result.warning ? ` ${result.warning}` : ''} Nothing was changed.`;
    }
    return `${result.label ?? 'Not connected'}: ${result.error ?? error ?? 'see the Shipping page for details.'}`;
}

/** Title for each reason the Shipping data can not be shown. */
export const SOURCE_TITLE = {
    not_configured: 'Supabase not configured',
    connection_failed: 'Connection failed',
    permission_denied: 'Permission denied',
    schema_mismatch: 'Schema mismatch',
};

/* Age bands (days since the last carrier update), fresh to oldest, then the hand-check sections. Every active order is
   in exactly one, so together they add up to the active total. The server's label holds the name and the day range. */
const BANDS = ['on_track', 'yellow', 'orange', 'red', 'tracking_missing', 'invalid', 'checks'];
/* The dashboard theme (2026-11-27): the age bands run green, amber, peach, salmon like every other dashboard's good to
 * bad scale; the two tracking-number problems are the theme's blues; hand checks its warm grey. */
const BAND_COLOUR = { on_track: 'var(--theme-good)', yellow: 'var(--theme-usual)', orange: 'var(--theme-peach)', red: 'var(--theme-low-strong)',
    tracking_missing: 'var(--theme-primary)', invalid: 'var(--theme-primary-soft)', checks: 'var(--theme-neutral)' };
const BAND_NAME = { tracking_missing: ['Tracking missing', 'no number'], invalid: ['Invalid tracking', 'no carrier word'],
    checks: ['Needs checks', 'a person must check'] };
function splitLabel(label) {
    const m = /^(.*?)\s*\(?(\d+\s*[–-]\s*\d+\s*days|\d+\+\s*days)\)?$/.exec(label ?? '');
    return m ? [m[1], m[2]] : [label, ''];
}

/** From the summary's `kpis`: the active total, the on-track share (%) and one ring segment per age band.
 *  `go(cat)` opens that band's shipments. */
export function ageSegments(kpis, go) {
    const by = Object.fromEntries((kpis ?? []).map((k) => [k.key, k]));
    const total = by['']?.value ?? 0;
    const onTrack = total ? Math.round(((by.on_track?.value ?? 0) / total) * 100) : 0;
    const segments = BANDS.filter((k) => by[k] && (k in BAND_NAME ? by[k].value : true)).map((k) => {
        const [name, range] = BAND_NAME[k] ?? splitLabel(by[k].label);
        return { key: k, name, range, value: by[k].value, color: BAND_COLOUR[k], onClick: go ? () => go(k) : undefined };
    });
    return { total, onTrack, segments };
}

/* ------------------------------------------------------------------ In production (owner, 7 Dec 2026) */
/** Colour of each "days waiting" group: the server decides the group, the browser only colours it. */
export const PRODUCTION_GROUP_TONE = { '0_4': 'ok', '5_8': 'warn', '9_12': 'warn', '13_plus': 'crit' };
/** Colour of each stage label. */
export const PRODUCTION_STAGE_TONE = { not_sent: 'neutral', with_amazon: 'info' };
/** Colour of each ERP production step (phase 2): made and handed to the shop is good news, the rest is in progress. */
export const PRODUCTION_STEP_TONE = { no_step: 'neutral', planned: 'neutral', fabric_ready: 'info', cutting: 'info',
    stitching: 'info', qc: 'info', press: 'info', ready: 'ok' };

/** The orders of one group ('' = every order waiting). */
export const ordersInGroup = (orders, group) => (group ? orders.filter((o) => o.group === group) : orders);

/** The orders of one group and one stage filter (owner, 12 Dec 2026); '' = no filter. The server decides each order's filters. */
export const ordersShown = (orders, group, filter) =>
    ordersInGroup(orders, group).filter((o) => !filter || (o.filters ?? []).includes(filter));

/* What the team records on an order not dispatched yet (owner, 12 Dec 2026), in Flowmerce only. Moved and On hold
 * must say where or why; the server refuses them without it. */
export const PRODUCTION_OUTCOMES = [['cancelled', 'Cancelled'], ['refunded', 'Refunded'], ['moved', 'Moved to another process'], ['on_hold', 'On hold']];
export const PRODUCTION_ASK = { moved: 'Where did it go? For example: sent from stock, merged into #1234', on_hold: 'Why is it on hold?' };

/** Whether the order desk (unsent orders' panel, Delivered, order search) is on: SHIPPING_ORDER_JOURNEY on the server. */
export const journeyOn = (me) => !(me?.pagesOff ?? []).includes('shippingJourney');
/** Whether Gift items is on: INSTAGRAM_GIFT_AMAZON on the server. */
export const giftItemsOn = (me) => !(me?.pagesOff ?? []).includes('shippingGifts');
/** The quick filters this server offers. */
export const chipsShown = (me) => CHIPS.filter((c) => (!c.journey || journeyOn(me)) && (!c.gifts || giftItemsOn(me)));

/** What the order search says about a gift: "Gift to @linen.home: Shipped · USPS". */
export function giftWhere(gift) {
    const carriers = [...new Set((gift.parcels ?? []).map((p) => p.carrier).filter(Boolean))].join(', ');
    return `Gift to ${gift.handle ? handleText(gift.handle) : 'a removed creator'}: ${GIFT_STATES[gift.state]?.[0] ?? gift.state}${carriers ? ` · ${carriers}` : ''}`;
}

/** An order item's stock in India, in plain words with the date of the copy (owner, 12 Dec 2026: the India list is
 *  not live, so every figure says how old it is). "Not in the India stock list" is not the same as none in stock. */
export function indiaStockText(india) {
    if (!india)
        return 'Not in the India stock list';
    const sets = india.pack > 1 ? ` (sets of ${india.pack}, ${india.pieces} pieces)` : '';
    const listing = india.status ? ` · listing: ${india.status}` : '';   // the listing state, not a stock state
    return `${india.qty} in stock${sets}${listing}${rowsText(india.rows)}${asOfText(india.asOf)}`;
}

/** An order item's Amazon (FBA) stock in the order's own store, with Amazon's own date. */
export function amazonStockText(amazon) {
    if (!amazon)
        return 'Not found in Amazon stock';   // no row matched: not the same as none at Amazon
    return `${amazon.fulfillable} ready to send · ${amazon.inbound} on the way · ${amazon.reserved} reserved${rowsText(amazon.rows)}${asOfText(amazon.asOf)}`;
}

const rowsText = (rows) => (rows > 1 ? ` · added up from ${rows} stock rows` : '');

const asOfText = (iso) => (iso ? ` · as of ${fmtDate(iso)}` : ' · date unknown');

// A parcel's tracking history in the order panel shows its newest scans only (owner, 12 Dec 2026: some parcels have
// dozens); "Show all" opens the rest.
export const SCANS_SHOWN = 5;

/** A parcel's scans newest first (`events` come oldest first); the panel shows the first SCANS_SHOWN until opened. */
export function newestFirst(events) {
    return [...(events ?? [])].reverse();
}

/** The Journey card's line for a dispatched order (owner, 12 Dec 2026: followed by its carrier, not production):
 *  each parcel's carrier and its word, e.g. "FedEx: in transit · USPS: delivered". '' with no parcel. */
export function carrierWord(packages) {
    return (packages ?? [])
        .map((p) => `${p.carrier || 'Unknown carrier'}: ${(p.status || '').replace(/_/g, ' ') || 'no scan yet'}`)
        .join(' · ');
}
