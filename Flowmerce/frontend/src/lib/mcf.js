/* Shipping > Send to Amazon (MCF): words, tones and filters for the page. The server decides every verdict and flag
   (shipping/mcf_send.py); this file only names them and picks the rows a filter shows. */

/** What Amazon's stock can do for an order. */
export const VERDICT = {
    ready: { label: 'Ready for Amazon', tone: 'ok', hint: 'Amazon has stock for every item' },
    part: { label: 'Partly in stock', tone: 'warn', hint: 'Amazon has stock for some items only' },
    no_stock: { label: 'Not in Amazon stock', tone: 'neutral', hint: 'Ship from India, or wait for Amazon stock' },
    no_sku: { label: 'No SKU', tone: 'crit', hint: 'The items have no SKU, so they cannot be matched to Amazon' },
    sent: { label: 'Sent to Amazon', tone: 'info', hint: 'An MCF order is open at Amazon' },
};

/** The order lists' filter chips, in order. */
export const ORDER_FILTERS = [
    { key: 'ready', label: 'Ready' },
    { key: 'part', label: 'Partly in stock' },
    { key: 'sent', label: 'Sent' },
    { key: 'no_stock', label: 'Not in Amazon stock' },
    { key: 'all', label: 'All open orders' },
];

/** The tracking list's filter chips. `needs` covers every flag that needs a person. */
export const TRACK_FILTERS = [
    { key: 'needs', label: 'Needs attention' },
    { key: 'moving', label: 'Waiting or on the way' },
    { key: 'delivered', label: 'Delivered' },
    { key: 'all', label: 'All' },
];

const MOVING = new Set(['waiting', 'on_the_way', 'no_number']);

/** The open orders a chip and a search show. The search matches the order number, city or a SKU. */
export function ordersFor(orders, filter, q = '') {
    const text = q.trim().toLowerCase().replace(/^#/, '');
    return (orders ?? []).filter((o) => (filter === 'all' || !filter || o.verdict === filter || (filter === 'no_stock' && o.verdict === 'no_sku'))
        && (!text || String(o.order ?? '').toLowerCase().replace(/^#/, '').includes(text)
            || String(o.city ?? '').toLowerCase().includes(text)
            || (o.lines ?? []).some((l) => String(l.sku ?? '').toLowerCase().includes(text))));
}

/** The MCF orders a tracking chip shows. */
export function trackedFor(tracked, filter) {
    return (tracked ?? []).filter((m) => filter === 'all' || !filter
        || (filter === 'needs' && m.needsAction)
        || (filter === 'moving' && MOVING.has(m.flag))
        || (filter === 'delivered' && m.flag === 'delivered'));
}

/** How many rows each chip would show. */
export function countsFor(rows, filters, pick) {
    return Object.fromEntries(filters.map((f) => [f.key, pick(rows, f.key).length]));
}

/** Whole cents as money: 1010 USD -> "$10.10". "—" when Amazon gave no price. */
export function fmtCents(cents, currency = 'USD') {
    if (cents === null || cents === undefined)
        return '—';
    try {
        return new Intl.NumberFormat('en-US', { style: 'currency', currency: currency || 'USD' }).format(cents / 100);
    }
    catch {
        return `${(cents / 100).toFixed(2)} ${currency}`;
    }
}

/** Amazon's arrival window in words: "20 Dec", or "18 – 20 Dec". */
export function arrivalText(earliest, latest) {
    const day = (iso) => (iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' }) : '');
    const a = day(earliest);
    const b = day(latest);
    if (!a && !b)
        return 'No date from Amazon';
    if (!a || !b || a === b)
        return `by ${b || a}`;
    return `${a} – ${b}`;
}

/** The cheapest speed Amazon can ship, to pre-select it. */
export function cheapestSpeed(options) {
    const ok = (options ?? []).filter((o) => o.fulfillable && o.feeCents !== null && o.feeCents !== undefined);
    if (!ok.length)
        return '';
    return ok.reduce((a, b) => (b.feeCents < a.feeCents ? b : a)).speed;
}

/** A carrier's tracking page for an Amazon parcel, or null. */
export function trackingLink(carrier, number) {
    const n = String(number ?? '').trim();
    if (!n)
        return null;
    const c = String(carrier ?? '').toUpperCase();
    if (c.includes('USPS'))
        return `https://tools.usps.com/go/TrackConfirmAction?tLabels=${encodeURIComponent(n)}`;
    if (c.includes('UPS'))
        return `https://www.ups.com/track?tracknum=${encodeURIComponent(n)}`;
    if (c.includes('FEDEX'))
        return `https://www.fedex.com/fedextrack/?trknbr=${encodeURIComponent(n)}`;
    if (c.includes('DHL'))
        return `https://www.dhl.com/us-en/home/tracking.html?tracking-id=${encodeURIComponent(n)}`;
    return `https://track.amazon.com/tracking/${encodeURIComponent(n)}`;
}
