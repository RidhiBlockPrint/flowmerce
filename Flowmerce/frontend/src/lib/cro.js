/**
 * CRO page helpers: tabs, choices, labels and number formatting shared by views/Cro.jsx and components/cro.jsx.
 * The figures themselves come from the Python API (/api/cro/...); nothing is calculated here except display.
 *
 * Units from the API: conversion and funnel rates are already percentages (2.47 means 2.47%), and every
 * `change_pct` is a percentage too (50.6 means +50.6%).
 */
import { fmtDay, fmtInt } from './format.js';

export const TABS = [
    { key: 'overview', label: 'Overview' },
    // Page speed in plain words, next to the Overview (owner, 10 Dec 2026); it was under Advanced.
    { key: 'site', label: 'Site health' },
    // What to do and whether it worked come right after the Overview (2026-11-30): this is what
    // Shopify's own reports do not give. They were under Advanced from 2026-11-21.
    { key: 'recommendations', label: 'Action plan' },
    // Who does which fix, by when (managers, 10 Dec 2026; docs/plans/cro-team-tasks.md); hidden while CRO_TEAM_TASKS is off.
    { key: 'tasks', label: 'Team tasks' },
    { key: 'experiments', label: 'Experiments' },
    // Where visitors drop between being seen and buying (owner, 7-8 Dec 2026; docs/plans/cro-drop-points.md).
    { key: 'drop-points', label: 'Drop points' },
    // Their own pages (owner, 11 Dec 2026); they were views 7 and 8 of Landing pages. Each reads its stored figures
    // in one request when opened and has its own fixed days, so no date picker.
    { key: 'journey', label: 'Visitor journey' },
    { key: 'attention', label: 'Page attention' },
    // Our homepage against the brands we watch, read once a week (owner, 11 Dec 2026; docs/plans/cro-homepage-ideas.md).
    { key: 'homepage', label: 'Homepage ideas' },
    // What shoppers look at, want, buy and search for, by category, shape, edge, colour and print (owner, 14 Dec 2026;
    // docs/plans/cro-customer-interest.md).
    { key: 'interest', label: 'Customer interest' },
    // Which product pages turn views into add-to-carts and which listing pages lead on to a product (owner, 14 Dec 2026;
    // docs/plans/cro-page-clicks.md).
    { key: 'clicks', label: 'Page clicks' },
    { key: 'conversion', label: 'Conversion' },
    { key: 'landing', label: 'Landing pages' },
    { key: 'checkout', label: 'Cart & checkout' },
    { key: 'products', label: 'Products' },
    { key: 'sales', label: 'Sales' },
    // Our speed beside named competitors' (owner, 10 Dec 2026; docs/plans/competitors.md); hidden while CRO_COMPETITORS is off.
    { key: 'competitors', label: 'Competitors' },
    // Opened now and then: kept in the sidebar's Advanced group.
    { key: 'alarms', label: 'Alarms', advanced: true },
    { key: 'changes', label: 'Change log', advanced: true },
];

/** CRO works on one store at a time: conversion rates of two stores cannot be added together. */
export const STORES = [
    { key: 'ridhi', label: 'Ridhi', tz: 'America/New_York' },
    { key: 'cpc', label: 'CPC', tz: 'America/Phoenix' },
];

/**
 * The store's timezone before /cro/settings has answered: the one Shopify reports for each store (21 Nov 2026), so a
 * CRO page can work out "yesterday" and start its requests at once instead of waiting about 2 s for settings. When
 * settings answers with a different zone, the page simply asks again for the right days.
 */
export function storeTimezone(brand, reported) {
    return reported || STORES.find((s) => s.key === brand)?.tz || 'UTC';
}

export const AREAS = [
    { key: 'theme', label: 'Theme' },
    { key: 'app', label: 'App' },
    { key: 'price', label: 'Price' },
    { key: 'promo', label: 'Promo' },
    { key: 'ad', label: 'Ad' },
    { key: 'other', label: 'Other' },
];
export const areaLabel = (k) => AREAS.find((a) => a.key === k)?.label ?? k;

export const PERFORMANCE = {
    top: { label: 'Top', tone: 'ok' },
    average: { label: 'Average', tone: 'neutral' },
    low: { label: 'Low', tone: 'warn' },
};

export const PRIORITY_TONE = { High: 'crit', Medium: 'warn', Low: 'neutral' };

/** Claude's action plan (modules/cro/ai_advice.py): how each action's expected impact and effort are shown. */
export const IMPACT_TONE = { High: 'ok', Medium: 'info', Low: 'neutral' };
export const EFFORT_TONE = { Low: 'ok', Medium: 'warn', High: 'crit' };
export const ADVICE_AREA = {
    traffic: 'Traffic', product_page: 'Product page', pricing: 'Pricing', checkout: 'Checkout', merchandising: 'Merchandising',
    retention: 'Repeat customers', trust: 'Trust', operations: 'Operations',
};

export const RULE_KIND = {
    cvr_drop: { label: 'Conversion-rate drop', unit: '%', help: 'Alert when yesterday\'s conversion rate is this many percent below the average of the same weekday over the last 4 weeks. Days with fewer than 30 sessions are not judged.' },
    no_product_orders: { label: 'No orders for a product', unit: 'hours', help: 'Alert when no order with a matching product (title, type or tag) arrives for this many hours.' },
};

/**
 * What the page says when the API answers with an error code (see modules/cro/api.py).
 * Returns { title, text, tone } or null for codes the generic error box explains well enough.
 */
export function explainError(err) {
    switch (err?.code) {
        case 'reports_access_missing':
            return {
                title: 'Shopify analytics is not available for this store',
                text: 'The store\'s Shopify app needs the read_reports permission and Level 2 protected customer data access. '
                    + 'Order figures still work; sessions, conversion rate and the funnel need this.',
                tone: 'warn',
            };
        case 'not_configured':
            return { title: 'CRO is not connected yet', text: 'Supabase or the store\'s Shopify keys are not set up on the server.', tone: 'warn' };
        case 'schema_missing':
            return { title: 'The CRO tables are not reachable', text: err.message, tone: 'crit' };
        case 'query_error':
        case 'shopify_error':
            return { title: 'Shopify analytics could not be read', text: err.message, tone: 'crit' };
        default:
            return null;
    }
}

/* ------------------------------------------------------------------ formatting */
const moneyFmt = new Map();
/** $1,234.56 in the store's currency (USD when unknown). */
export function money(value, currency = 'USD', digits = 2) {
    if (value === null || value === undefined || Number.isNaN(value)) return '—';
    const key = `${currency}|${digits}`;
    if (!moneyFmt.has(key)) {
        try {
            moneyFmt.set(key, new Intl.NumberFormat('en-US', { style: 'currency', currency, minimumFractionDigits: digits, maximumFractionDigits: digits }));
        } catch {
            moneyFmt.set(key, new Intl.NumberFormat('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits }));
        }
    }
    return moneyFmt.get(key).format(value);
}

/** A percentage that is already in percent units: 2.47 -> "2.47%". */
export const pct = (v, digits = 2) => (v === null || v === undefined || Number.isNaN(v) ? '—' : `${Number(v).toFixed(digits)}%`);

/** A signed change in percent units: 50.6 -> "+50.6%". */
export const signedPct = (v, digits = 1) => (v === null || v === undefined || Number.isNaN(v) ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(digits)}%`);

/** A change in percentage points: 0.4 -> "+0.40 pts". */
export const signedPts = (v) => (v === null || v === undefined || Number.isNaN(v) ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(2)} pts`);

/** Chart series for LineChart from rows that carry `date` and a numeric field. */
export const seriesOf = (rows, field, key, label, color, extra = {}) => ({
    key, label, color, ...extra,
    points: (rows || []).map((r) => ({ x: r.date, y: r[field] ?? null })),
});

/* ------------------------------------------------------------------ date ranges
 * The CRO page works on any store-local day range, picked like Shopify's date picker (2026-11-24): Today, Yesterday,
 * Last N days / weeks / months / quarters / years, Period to date, Black Friday Cyber Monday, Quarters or a custom
 * range. A pick that moves with time keeps its key, so "Yesterday" always means yesterday. A range lives in the address
 * (?r=last-7-days, or ?r=custom&from=2026-11-01&to=2026-11-15) with the comparison in ?cmp= (and ?cfrom= for a custom
 * comparison), so a link opens the same view. Older keys (last7, this_month, last_month...) still work. */

/** The comparisons. The picker offers Shopify's five; `hidden` ones are kept only so older links still open. */
export const RANGE_COMPARES = [
    { key: 'previous', label: 'Previous period' },
    { key: 'previous_year', label: 'Previous year' },
    { key: 'previous_year_dow', label: 'Previous year (match day of week)' },
    { key: 'custom', label: 'Custom' },
    { key: 'none', label: 'No comparison' },
    { key: 'last_week', label: 'Same days a week earlier', hidden: true },
    { key: '4week_avg', label: '4-week weekday average', single: true, hidden: true },
];

/** Drop points' own comparison (owner, 25 Dec 2026): "normal", the 28 days before; it stays the first choice there. */
export const NORMAL_COMPARE = { key: 'usual', label: '28 days before (normal)' };

/** The CRO tabs whose figures do not reach today, each with its own dates (owner, 25 Dec 2026: "calender on all four
 * pages"). `r` is the range the tab opens with; `lag` how many days before today its last day is (Shopify and Clarity
 * finish a day when it ends, GA4 a day later); `first` the first day there are any figures; `maxDays` the most days at
 * once (as attention.py and page_clicks.py MAX_DAYS). One day is too little to judge pages by, so Page attention opens
 * with a week and Visitor journey and Page clicks with 28 days. `normal` puts NORMAL_COMPARE first. */
export const CLARITY_FIRST = '2026-12-07';
export const TAB_DATES = {
    'drop-points': { r: 'yesterday', lag: 0, maxDays: 366, normal: true },
    attention: { r: 'last-7-days', lag: 1, maxDays: 31, first: CLARITY_FIRST },
    journey: { r: 'last-28-days', lag: 1, maxDays: 366 },
    clicks: { r: 'last-28-days', lag: 2, maxDays: 92 },
};
const ANY_DATES = { r: 'yesterday', lag: 0, maxDays: 366 };
export const datesOf = (tab) => TAB_DATES[tab] ?? ANY_DATES;

/** The last day a tab's picker offers. */
export const lastDay = (today, dates) => shiftDay(today, -dates.lag);

/** A range key's days on a tab: "Last N days" ends on the tab's last day; other ranges are cut to the days it has.
 * Null when none of them is available there (Today on Page clicks). */
export function tabPreset(key, today, dates) {
    const k = LEGACY[key] ?? key;
    const last = lastDay(today, dates);
    const days = parseLast(k);
    const whole = presetRange(k, dates.lag > 1 && days?.unit === 'days' ? shiftDay(last, 1) : today);
    const from = dates.first && whole.from < dates.first ? dates.first : whole.from;
    const to = whole.to > last ? last : whole.to;
    return from <= to ? { from, to } : null;
}

/** What "Compare to" offers on a tab. */
export const tabCompares = (dates) => (dates.normal
    ? [NORMAL_COMPARE, ...RANGE_COMPARES.filter((c) => !c.hidden && c.key !== 'none')]
    : RANGE_COMPARES.filter((c) => !c.hidden));

/** The range and comparison a tab shows for an address (`get` reads one of its values): { r, from, to, cmp, cfrom }.
 * An address made for another tab (yesterday, a year) falls back to this tab's own first range and comparison. */
export function tabRange(tab, get, today) {
    const dates = datesOf(tab);
    const isDay = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v ?? '');
    const asked = isRangeKey(get('r')) ? get('r') : null;
    const own = asked === 'custom' && isDay(get('from')) && isDay(get('to'));
    const last = lastDay(today, dates);
    let days = own ? { from: get('from'), to: get('to') } : asked && asked !== 'custom' ? tabPreset(asked, today, dates) : null;
    if (own && dates !== ANY_DATES && days.to > last) days = { from: days.from, to: last };
    const fits = days && days.from <= days.to && (dates === ANY_DATES || rangeDays(days.from, days.to) <= dates.maxDays);
    const range = fits ? days : tabPreset(dates.r, today, dates);
    const cfrom = isDay(get('cfrom')) ? get('cfrom') : null;
    const wanted = get('cmp') || (dates.normal ? NORMAL_COMPARE.key : 'previous');
    let cmp = wanted === NORMAL_COMPARE.key ? wanted : effectiveCompare(wanted, range.from, range.to, cfrom);
    if (TAB_DATES[tab] && !tabCompares(dates).some((c) => c.key === cmp)) cmp = tabCompares(dates)[0].key;
    if (!dates.normal && cmp === NORMAL_COMPARE.key) cmp = 'previous';
    if (dates.normal && wanted === 'custom' && cmp !== 'custom') cmp = NORMAL_COMPARE.key;   // its days no longer come before the range
    return { r: fits ? asked : dates.r, ...range, cmp, cfrom };
}

export const TO_DATE = [{ key: 'wtd', label: 'Week to date' }, { key: 'mtd', label: 'Month to date' }, { key: 'qtd', label: 'Quarter to date' },
    { key: 'ytd', label: 'Year to date' }];
const LEGACY = { last7: 'last-7-days', last14: 'last-14-days', last30: 'last-30-days', this_month: 'mtd', last_month: 'last-1-months' };
const pad2 = (n) => String(n).padStart(2, '0');
const ymd = (y, m, d) => new Date(Date.UTC(y, m - 1, d)).toISOString().slice(0, 10);
const weekStart = (iso) => shiftDay(iso, -new Date(`${iso}T00:00:00Z`).getUTCDay());   // weeks start on Sunday, as in Shopify
const monthStart = (iso) => `${iso.slice(0, 7)}-01`;
const quarterStart = (iso) => `${iso.slice(0, 4)}-${pad2(Math.floor((Number(iso.slice(5, 7)) - 1) / 3) * 3 + 1)}-01`;
const yearStart = (iso) => `${iso.slice(0, 4)}-01-01`;
/** The first day of the month `k` months after the month starting on `first`. */
const addMonths = (first, k) => ymd(Number(first.slice(0, 4)), Number(first.slice(5, 7)) + k, 1);

/** Black Friday to Cyber Monday of a year: the day after the fourth Thursday of November, for four days. */
export function bfcm(year) {
    const wd = new Date(Date.UTC(year, 10, 1)).getUTCDay();
    const thanksgiving = 1 + ((4 - wd + 7) % 7) + 21;
    return { from: ymd(year, 11, thanksgiving + 1), to: ymd(year, 11, thanksgiving + 4) };
}
/** Quarter `q` (1-4) of `year`. */
export function quarterRange(year, q) {
    const from = ymd(year, (q - 1) * 3 + 1, 1);
    return { from, to: shiftDay(addMonths(from, 3), -1) };
}
/** "Last n unit" keys: last-7-days, last-1-months... (`-t` = up to and including today, for older links). */
export function parseLast(key) {
    const m = /^last-(\d{1,3})-(days|weeks|months|quarters|years)(-t)?$/.exec(LEGACY[key] ?? key ?? '');
    return m ? { n: Math.max(1, Number(m[1])), unit: m[2], today: !!m[3] } : null;
}

/** Whether a range key is one the picker understands (custom ranges use 'custom'). */
export const isRangeKey = (key) => !!key && (key === 'custom' || key === 'today' || key === 'yesterday' || !!LEGACY[key] || !!parseLast(key)
    || TO_DATE.some((t) => t.key === key) || /^bfcm-\d{4}$/.test(key) || /^q-\d{4}-[1-4]$/.test(key));

/** The label a range key shows on the picker button ("Yesterday", "Last 7 days", "Q3 2026"...). */
export function rangeLabel(key, from, to) {
    if (key === 'today') return 'Today';
    if (key === 'yesterday') return 'Yesterday';
    const last = parseLast(key);
    if (last) {
        const one = last.unit.replace(/s$/, '');
        return (last.n === 1 && last.unit !== 'days' ? `Last ${one}` : `Last ${last.n} ${last.n === 1 ? one : last.unit}`) + (last.today ? ' (incl. today)' : '');
    }
    const td = TO_DATE.find((t) => t.key === (LEGACY[key] ?? key));
    if (td) return td.label;
    if (/^bfcm-\d{4}$/.test(key ?? '')) return `BFCM ${key.slice(5)}`;
    if (/^q-\d{4}-[1-4]$/.test(key ?? '')) return `Q${key.slice(7)} ${key.slice(2, 6)}`;
    return from && to ? fmtSpan(from, to) : 'Pick dates';
}
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** "Nov 1 – 15, 2026", "Oct 28 – Nov 3, 2026" or "Nov 23, 2026". */
export function fmtSpan(from, to) {
    const [fy, fm, fd] = from.split('-').map(Number);
    const [ty, tm, td] = to.split('-').map(Number);
    if (from === to) return `${MONTHS[fm - 1]} ${fd}, ${fy}`;
    if (fy !== ty) return `${MONTHS[fm - 1]} ${fd}, ${fy} – ${MONTHS[tm - 1]} ${td}, ${ty}`;
    return fm === tm ? `${MONTHS[fm - 1]} ${fd} – ${td}, ${fy}` : `${MONTHS[fm - 1]} ${fd} – ${MONTHS[tm - 1]} ${td}, ${fy}`;
}

/** Today's date (YYYY-MM-DD) in the store's timezone. */
export function todayIn(tz) {
    try {
        return new Intl.DateTimeFormat('en-CA', { timeZone: tz || 'UTC', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
    } catch {
        return new Date().toISOString().slice(0, 10);
    }
}

/** Shift a YYYY-MM-DD date by `n` days (calendar arithmetic, no timezone involved). */
export function shiftDay(iso, n) {
    const [y, m, d] = iso.split('-').map(Number);
    const t = new Date(Date.UTC(y, m - 1, d + n));
    return t.toISOString().slice(0, 10);
}

/** { from, to } for a range key, relative to the store's today (Shopify's meanings: "Last 3 months" = the three
 * whole months before this one; "(incl. today)" runs up to today). Unknown keys give yesterday. */
export function presetRange(key, today) {
    const y = shiftDay(today, -1);
    const k = LEGACY[key] ?? key;
    if (k === 'today') return { from: today, to: today };
    if (k === 'wtd') return { from: weekStart(today), to: today };
    if (k === 'mtd') return { from: monthStart(today), to: today };
    if (k === 'qtd') return { from: quarterStart(today), to: today };
    if (k === 'ytd') return { from: yearStart(today), to: today };
    if (/^bfcm-\d{4}$/.test(k ?? '')) {
        const b = bfcm(Number(k.slice(5)));
        return { from: b.from, to: b.to < today ? b.to : today };
    }
    if (/^q-\d{4}-[1-4]$/.test(k ?? '')) {
        const r = quarterRange(Number(k.slice(2, 6)), Number(k.slice(7)));
        return { from: r.from, to: r.to < today ? r.to : today };
    }
    const last = parseLast(k);
    if (last) {
        const { n, unit } = last;
        if (unit === 'days') return last.today ? { from: shiftDay(today, -(n - 1)), to: today } : { from: shiftDay(y, -(n - 1)), to: y };
        const start = { weeks: weekStart, months: monthStart, quarters: quarterStart, years: yearStart }[unit](today);
        const back = (first, steps) => (unit === 'weeks' ? shiftDay(first, -7 * steps)
            : addMonths(first, -steps * ({ months: 1, quarters: 3, years: 12 }[unit])));
        return last.today ? { from: back(start, n - 1), to: today } : { from: back(start, n), to: shiftDay(start, -1) };
    }
    return { from: y, to: y };
}

/* ------------------------------------------------------------------ the Overview's strip by day, week or month
 * The strip at the top of the Overview follows the date picker (owner, 7 Dec 2026): weeks picked (Last N weeks, Week to
 * date, or a week tile) show the last 12 weeks, week on week; months, quarters or a year show the last 12 months, month
 * on month; anything else shows the last 14 days. */

/** 'day', 'week' or 'month' for a range key. `g` (?g=) is the strip's own Day / Week / Month switch, or the unit of the
 * tile a range was picked from: it wins until the date picker is used again. */
export function stripUnit(key, g) {
    if (g === 'day' || g === 'week' || g === 'month') return g;
    const k = LEGACY[key] ?? key;
    if (k === 'custom') return 'day';
    if (k === 'wtd') return 'week';
    if (k === 'mtd' || k === 'qtd' || k === 'ytd' || /^q-\d{4}-[1-4]$/.test(k ?? '')) return 'month';
    const last = parseLast(k);
    if (last?.unit === 'weeks') return 'week';
    return last && last.unit !== 'days' ? 'month' : 'day';
}

/** The first day the strip reads: 14 days; 13 weeks (12 shown, one more so the first has a week before it); 12 months
 * (a 13th would pass the 366-day limit, so the oldest month has no comparison). */
export function stripFrom(unit, today) {
    if (unit === 'week') return shiftDay(weekStart(today), -7 * 12);
    if (unit === 'month') return addMonths(monthStart(today), -11);
    return shiftDay(today, -13);
}

/** Whether a strip answer starting on `answerFrom` is the one `unit` needs. While a switch of the Day / Week / Month
 *  switch loads (a year takes seconds on the real app), the page still holds the answer for the unit before; grouped
 *  under the new unit it showed 2 weeks or 3 months as if that were all (owner, 7 Dec 2026). Not ready: show loading. */
export function stripReady(answerFrom, unit, today) {
    return answerFrom === stripFrom(unit, today);
}

/**
 * Daily rows ({ date, orders, sessions, cvr }) grouped into weeks (Sunday to Saturday, as in Shopify) or months, newest
 * last, each with its orders change against the period before. The current, unfinished period is compared on its
 * complete days (today left out) with the same number of days at the start of the period before, so a half-finished
 * week or day is not set against a whole one. `compared` ({ now, days }) says what was compared for that period.
 * Conversion is the visit-weighted rate of the period's complete days (null without any).
 */
export function groupStrip(days, unit, today, keep = 12, { field = 'orders', sums = [] } = {}) {
    const startOf = unit === 'week' ? weekStart : monthStart;
    const endOf = (first) => (unit === 'week' ? shiftDay(first, 6) : shiftDay(addMonths(first, 1), -1));
    const map = new Map();
    for (const d of days || []) {
        const k = startOf(d.date);
        if (!map.has(k)) map.set(k, []);
        map.get(k).push(d);
    }
    // `field` is the figure compared period on period (orders on CRO, store sales on Ads and Home); `sums` are other
    // figures added up for the tile (Ads: spend). `value` is the period's `field`, `totals` its `sums`.
    const sumOf = (rows, upTo, f = field) => rows.reduce((a, r) => a + (upTo && r.date > upTo ? 0 : Number(r[f]) || 0), 0);
    const sumOrders = (rows, upTo) => sumOf(rows, upTo);
    // A period whose figures start part-way (the store's data begins later) is neither shown nor compared against.
    const list = [...map.keys()].sort().filter((from) => map.get(from).some((r) => r.date === from)).map((from) => {
        const rows = map.get(from);
        const end = endOf(from);
        const withRate = rows.filter((r) => typeof r.cvr === 'number' && r.sessions > 0);
        const sessions = withRate.reduce((a, r) => a + r.sessions, 0);
        return { from, to: end < today ? end : today, partial: end > today, rows, value: sumOf(rows), orders: sumOf(rows, null, 'orders'), sessions,
            totals: Object.fromEntries(sums.map((k) => [k, sumOf(rows, null, k)])),
            cvr: sessions ? withRate.reduce((a, r) => a + r.cvr * r.sessions, 0) / sessions : null };
    });
    list.forEach((p, i) => {
        const before = list[i - 1];
        // Only a whole period before can be compared (the oldest one read may start part-way).
        if (!before || before.from !== (unit === 'week' ? shiftDay(p.from, -7) : addMonths(p.from, -1))) { p.change = null; return; }
        // A period that still has today in it is compared on its complete days only (today is still filling up, so
        // counting it against a whole day of the period before made the change look too low): days 1..n-1 against
        // the same days before. On its first day there is nothing complete yet, so no change is shown.
        const open = p.to >= today;
        const n = open ? rangeDays(p.from, today) - 1 : 0;
        if (open && n < 1) { p.change = null; return; }
        const now = open ? sumOrders(p.rows, shiftDay(today, -1)) : p.value;
        const base = open ? sumOrders(before.rows, shiftDay(before.from, n - 1)) : before.value;
        p.base = base;
        p.compared = open ? { now, days: n } : null;
        p.change = base ? ((now - base) / base) * 100 : null;
    });
    return list.slice(-keep).map(({ rows, ...p }) => p);
}

/** Number of days in an inclusive YYYY-MM-DD range. */
export const rangeDays = (from, to) => Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 864e5) + 1;

/** The comparison actually used: the 4-week weekday average only exists for a single day, and a custom comparison
 * needs a first day before the chosen days. */
export function effectiveCompare(cmp, from, to, cfrom) {
    if (cmp === '4week_avg' && rangeDays(from, to) !== 1) return 'previous';
    if (cmp === 'custom' && !(cfrom && cfrom < from)) return 'previous';
    return RANGE_COMPARES.some((c) => c.key === cmp) ? cmp : 'previous';
}

/** The days a comparison covers, for the picker to show ({ from, to }, or null for none / the 4-week average). */
export function compareRange(cmp, from, to, cfrom) {
    const n = rangeDays(from, to);
    const back = (days) => ({ from: shiftDay(from, -days), to: shiftDay(to, -days) });
    if (cmp === NORMAL_COMPARE.key) return { from: shiftDay(from, -28), to: shiftDay(from, -1) };
    if (cmp === 'previous') return back(n);
    if (cmp === 'last_week') return back(7);
    if (cmp === 'previous_year_dow') return back(364);
    if (cmp === 'previous_year') {
        const [y, m, d] = from.split('-').map(Number);
        const start = m === 2 && d === 29 ? ymd(y - 1, 2, 28) : ymd(y - 1, m, d);
        return { from: start, to: shiftDay(start, n - 1) };
    }
    if (cmp === 'custom' && cfrom) return { from: cfrom, to: shiftDay(cfrom, n - 1) };
    return null;
}

/* ------------------------------------------------------------------ Overview drawing helpers
 * Small calculations for the Overview's charts (components/croOverview.jsx). They only arrange figures the API
 * already sent; they never invent one. */

/**
 * The conversion gauge's scale from the last few weeks of daily rates (percent units). The "usual" band is within
 * 13% of the average either side, so a day is "strong" or "below usual" only when it clearly differs.
 * `beats` counts the days in the history the given value is higher than. Returns null without history.
 */
export function conversionScale(history, value = null) {
    const v = (history || []).filter((x) => typeof x === 'number' && Number.isFinite(x));
    if (!v.length) return null;
    const avg = v.reduce((a, x) => a + x, 0) / v.length;
    const all = value === null || value === undefined ? v : [...v, value];
    const lo = Math.max(0, Math.floor((Math.min(...all) - 0.2) * 5) / 5);
    const hi = Math.ceil((Math.max(...all) + 0.2) * 5) / 5;
    return { lo, hi, avg, low: avg * 0.87, high: avg * 1.13, days: v.length, beats: value === null || value === undefined ? null : v.filter((x) => x < value).length };
}

/** Which band a conversion rate falls in on a scale from conversionScale: 'high', 'mid' or 'low' (null without a rate). */
export const conversionBand = (rate, scale) => (rate === null || rate === undefined || !scale ? null : rate >= scale.high ? 'high' : rate < scale.low ? 'low' : 'mid');

/** CSV text from rows of plain values; the first row is the header. Cells with commas or quotes are quoted. */
export function toCsv(rows) {
    const cell = (x) => {
        const s = x === null || x === undefined ? '' : String(x);
        return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    return rows.map((r) => r.map(cell).join(',')).join('\n');
}

/* ------------------------------------------------------------------ landing pages, site health, payments */
/* Page speed words live in lib/speed.js (one place, owner 10 Dec 2026); kept importable from here. */
export { RATING, VITALS, fmtVital, plainVital } from './speed.js';

/** Shopify's machine labels made readable: 'credit_card' -> 'Credit card', 'shopify_pay' -> 'Shop Pay'. */
const LABELS = { shopify_pay: 'Shop Pay', apple_pay: 'Apple Pay', google_pay: 'Google Pay', paypal: 'PayPal', cardserver_token: 'Saved card', meta_pay: 'Meta Pay' };
export function readable(label) {
    const s = String(label ?? '').trim();
    if (!s) return 'Other';
    if (LABELS[s]) return LABELS[s];
    const t = s.replace(/_/g, ' ');
    return t.charAt(0).toUpperCase() + t.slice(1);
}

/**
 * How a weekday-hour cell compares with the period's average conversion: 0 (well below) to 4 (well above), or null
 * when the cell has too few visits for a rate. Used to shade the heatmap.
 */
export function heatLevel(cvr, avg) {
    if (cvr === null || cvr === undefined || !avg) return null;
    const r = cvr / avg;
    return r < 0.5 ? 0 : r < 0.85 ? 1 : r < 1.15 ? 2 : r < 1.5 ? 3 : 4;
}

/* "Best hours to sell" as a graph (owner, 30 Dec 2026): one bar per hour of the day, all chosen weekdays added up. */
/** Which weekdays (0 = Monday) the graph adds up. */
export const HOUR_DAYS = [
    { key: 'all', label: 'All days', days: [0, 1, 2, 3, 4, 5, 6] },
    { key: 'week', label: 'Mon–Fri', days: [0, 1, 2, 3, 4] },
    { key: 'weekend', label: 'Sat–Sun', days: [5, 6] },
];
const HOUR_MIN_SESSIONS = 20;   // per weekday added up: the server's own limit for one weekday-hour (cro/traffic.py)

/**
 * The 24 hours of `heat` (/cro/buy-heatmap) for some weekdays: { average, hours: [{ hour, sessions, orders, value, band }] }.
 * `value` is the conversion rate, null with too few sessions; when Shopify's hourly visits could not be read
 * (metric "orders") it is the orders placed. `band` against the average: low (under 85%), mid, high (115% or more).
 */
export function hourRows(heat, days) {
    const byOrders = heat.metric === 'orders';
    const hours = Array.from({ length: 24 }, (_, hour) => {
        const cells = heat.cells.filter((c) => c.hour === hour && days.includes(c.weekday));
        const add = (k) => cells.reduce((t, c) => t + (c[k] || 0), 0);
        const sessions = add('sessions'), orders = add('orders');
        return { hour, sessions, orders, value: byOrders ? orders : sessions >= HOUR_MIN_SESSIONS * days.length ? (orders / sessions) * 100 : null };
    });
    const total = (k) => hours.reduce((t, h) => t + h[k], 0);
    const average = byOrders ? total('orders') / 24 : total('sessions') ? (total('orders') / total('sessions')) * 100 : 0;
    const band = (v) => (v === null || !average ? null : v / average < 0.85 ? 'low' : v / average < 1.15 ? 'mid' : 'high');
    return { average, hours: hours.map((h) => ({ ...h, band: band(h.value) })) };
}

/**
 * The best (`want` 1) or worst (-1) time of the day: the hour with the highest or lowest value and the hours beside it
 * in the same band, also across midnight: { from, to, value }, `to` being the hour it ends. An hour that is only about
 * average stands alone. null when no hour has a value, or when all are the same.
 */
export function hourTime(rows, want) {
    const known = rows.filter((h) => h.value !== null);
    if (!known.length || known.every((h) => h.value === known[0].value)) return null;
    const top = known.reduce((a, b) => ((b.value - a.value) * want > 0 || (b.value === a.value && b.sessions > a.sessions) ? b : a));
    const same = (h) => rows[(h + 24) % 24].band === top.band;
    let from = top.hour, n = 1;
    if (top.band === (want > 0 ? 'high' : 'low')) {
        while (n < 24 && same(from - 1)) { from -= 1; n += 1; }
        while (n < 24 && same(from + n)) n += 1;
    }
    const run = Array.from({ length: n }, (_, i) => rows[(from + i + 24) % 24]);
    const add = (k) => run.reduce((t, h) => t + h[k], 0);
    return { from: (from + 24) % 24, to: (from + n + 24) % 24, value: add('sessions') ? (add('orders') / add('sessions')) * 100 : add('orders') / n };
}

/* ------------------------------------------------------------------ drop points */
/** The Drop points steps after Sessions (modules/cro/drop_funnel.py FLOW): each card's name in Meta Ads words (owner,
 *  17 Dec 2026: "easy language, same as Meta ads"), what its rate is a share of (said behind its info mark), and what
 *  one of its visits is called in "348 fewer carts". */
export const DROP_STEPS = {
    viewed_product: { label: 'Product view rate', of: 'Visits that opened a product page', unit: 'product views', did: 'visits opened a product' },
    added_to_cart: { label: 'Add to cart rate', of: 'Product viewers who added to cart', unit: 'carts', did: 'product viewers added to cart' },
    reached_checkout: { label: 'Checkout rate', of: 'Carts that reached checkout', unit: 'checkouts', did: 'carts reached checkout' },
    completed_checkout: { label: 'Purchase rate', of: 'Checkouts that became orders', unit: 'orders', did: 'checkouts became orders' },
};

/** A step in counts anyone can picture: "34 of 79 carts reached checkout". */
export const stepText = (s) => `${fmtInt(s.count)} of ${fmtInt(s.before)} ${DROP_STEPS[s.key].did}`;

/** The answer above the step cards: the biggest drop in one sentence, or that there is none (never "all is well" when
 *  there was nothing to judge, or when fewer showings led to a visit). `funnel` is the store's or the picked page's. */
export function stepsAnswer(funnel) {
    const s = funnel.steps.find((x) => x.key === funnel.worst);
    if (s) return { bad: true, text: `Biggest drop: only ${stepText(s)} (${pct(s.rate, 1)}). Normal is ${pct(s.usual_rate, 1)}.` };
    const seen = seenSources('all').filter((x) => funnel.seen?.[x.key]?.state === 'worse').map((x) => x.label);
    if (seen.length) return { bad: true, text: `Biggest drop: a smaller share of ${seen.join(' and ')} showings led to a visit than normal.` };
    if (funnel.steps.some((x) => ['usual', 'better', 'worse'].includes(x.state))) return { bad: false, text: 'No step is clearly worse than normal.' };
    return { bad: false, text: funnel.steps.every((x) => x.state === 'no_usual') ? DROP_STATE.no_usual.label : DROP_STATE.too_little.label };
}

/** Visits a day against normal, as plain arithmetic (no verdict: a busy or quiet day has many reasons). */
export function visitsText(v) {
    const day = (n) => (n < 10 ? String(Number(n.toFixed(1))) : fmtInt(n));
    if (!v.usual_per_day) return { normal: DROP_STATE.no_usual.label, change: null };
    const change = Math.round(((v.per_day ?? 0) / v.usual_per_day - 1) * 100);
    return { normal: `Normal: ${day(v.usual_per_day)} a day`, change: change === 0 ? 'Same as normal' : `${change < 0 ? '▼' : '▲'} ${fmtInt(Math.abs(change))}% ${change < 0 ? 'fewer' : 'more'} than normal` };
}

/** The Seen card's sources. `searchPages` is the API's search_pages: 'all' once Search Console is stored for every page
 *  (CRO_GSC_PAGE_READ, owner 8 Dec 2026), otherwise 'blogs' (SEO & Blog's figures), and then the label says so. */
export function seenSources(searchPages) {
    return [
        { key: 'search', label: searchPages === 'all' ? 'Google search' : 'Google search, blog pages' },
        { key: 'ads', label: 'Meta ads' },
    ];
}

/** The Seen card's line for each source without figures, saying why instead of "no impressions" (owner, 10 Dec 2026):
 *  not split by device, not read (its reason is in Updates), only blog pages read, nothing stored for these days, or
 *  read with no showings. Meta ads are counted only through ads with a saved link to the store (ads without one are
 *  left out by the Ads module), so their lines say so. `seenRead` is the answer's per-source state; `device` is the
 *  answer's own device; `path` is set when one page is picked. */
export function seenGaps({ seen, seenRead, searchPages, device, path }) {
    // Short, as Meta would say it (owner, 17 Dec 2026); the reasons behind each are in the card's info mark.
    if (device && device !== 'all') return ['Impressions: pick All devices'];
    const blogsOnly = searchPages !== 'all';
    return seenSources(searchPages).filter((s) => !seen?.[s.key]).map((s) => {
        const ads = s.key === 'ads';
        const name = ads ? 'Meta' : 'Google';
        const state = seenRead?.[s.key];
        if (state === 'not_read') return `${name}: not read (see Updates)`;
        if (!ads && blogsOnly && path && !path.startsWith('/blogs/')) return 'Google: blog pages only';
        if (state === 'none_stored' && ads) return 'Meta: no linked ads these days';
        if (state === 'none_stored' && blogsOnly) return 'Google: no blog figures yet';
        if (state === 'none_stored' || !state) return `${name}: no figures yet`;
        return `${name}: 0 impressions${!ads && blogsOnly && !path ? ' on blogs' : ''}${path ? ' to this page' : ''}`;
    });
}

/** What a published industry figure is a share of, per card (modules/cro/industry.py, owner 8 Dec 2026). */
const INDUSTRY_OF = { visits: 'of sessions buy', added_to_cart: 'of sessions add to cart', completed_checkout: 'of checkouts buy' };

/** A card's Industry words for its info mark: "Industry 5.9% of visits add to cart · ours 8.0%". Our own share is left out
 *  where it is the card's big number already (Purchase rate). Null for a card without a published figure. */
export function industryText(card, line) {
    if (!line || !INDUSTRY_OF[card]) return null;
    const ours = card === 'completed_checkout' ? '' : ` · ours ${pct(line.ours, 1)}`;
    return `Industry ${pct(line.industry, 1)} ${INDUSTRY_OF[card]}${ours}`;
}

/** The info mark's words for a card: what it counts, last year's figure (left out when there is none: it starts with
 *  "—") and the published industry median, with the best fifth of stores when given. The home benchmarks are linked
 *  above the cards; Purchase rate's median comes from Littledata's checkout page, so its info mark names that source. */
export function stepInfo(what, lastYear, card, industry) {
    const ind = industryText(card, industry);
    const best = ind && industry.top_fifth ? ` The best fifth of stores: ${pct(industry.top_fifth, 1)}.` : '';
    const ly = lastYear && !lastYear.startsWith('—') ? ` Same days last year: ${lastYear}.` : '';
    const src = ind && /checkout-completion/.test(industry.url ?? '') ? ' Source: Littledata checkout completion benchmark.' : '';
    return `${what}.${ly}${ind ? ` ${ind}.${best}${src}` : ''}`;
}

/** A step's verdict (drop_funnel.verdict) as words and a tint. "Normal" is our average over the 28 days before; the
 *  screen never says "usual" (owner, 25 Dec 2026: "what usuals means"). The server's 'usual' only means the difference is
 *  too small, or from too few visits, to be sure of (52.9% against 67.1% on 34 checkouts), so it reads "No clear change". */
export const DROP_STATE = {
    worse: { label: 'Worse than normal', tint: 'poor' },
    better: { label: 'Better than normal', tint: 'good' },
    usual: { label: 'No clear change', tint: '' },
    too_little: { label: 'Too little data to compare', tint: '' },
    no_usual: { label: 'No normal figures to compare with', tint: '' },
};

/** "▼ Worse than normal: 348 carts lost" / "▲ Better than normal: 15 extra carts", for a step the server judged worse or
 *  better. The count is against the normal rate on these visits, so it is never "more than normal": a quiet day with a
 *  good rate still has fewer carts than a normal day. */
export function lostText(lost, unit) {
    if (lost === null || lost === undefined || lost === 0) return null;
    const n = Math.abs(lost), what = n === 1 ? unit.replace(/s$/, '') : unit;
    return lost > 0 ? `▼ ${DROP_STATE.worse.label}: ${fmtInt(n)} ${what} lost` : `▲ ${DROP_STATE.better.label}: ${fmtInt(n)} extra ${what}`;
}

/** A page's orders against its own normal: "8 fewer", "4 more", "same" or "—" without a figure. */
export function ordersVsUsual(lost) {
    if (lost === null || lost === undefined) return '—';
    if (lost === 0) return 'same';
    return `${Math.abs(lost).toLocaleString('en-US')} ${lost > 0 ? 'fewer' : 'more'}`;
}

/** A page's verdict (modules/cro/drop_points.py page_verdict) as a chip label and tint. */
export const DROP_VERDICT = {
    drop_point: { label: 'Drop point', tint: 'poor' },
    watch: { label: 'Watch', tint: 'warn' },
    disagree: { label: 'Sources disagree', tint: 'plain' },
    no_drop: { label: 'No clear drop', tint: 'good' },
};

/** No drop with no tool able to judge is not "no problem". */
const noData = (why) => Object.values(why.votes).every((v) => v.vote === 'too_little');

/** The page list's words for a page's verdict. */
export const verdictLabel = (why) => (noData(why) ? VOTE_LABEL.too_little : DROP_VERDICT[why.verdict].label);

/** The picked page's verdict in one sentence. */
export function pageAnswer(why) {
    if (noData(why)) return 'Not enough data yet to judge this page.';
    return {
        drop_point: 'This page has a problem: at least 2 tools say it is worse than normal.',
        watch: 'Keep an eye on it: 1 tool says it is worse than normal.',
        disagree: 'Not sure: 1 tool says worse than normal, another says better.',
        no_drop: 'No tool shows a clear drop in buying on this page.',
    }[why.verdict];
}

/** The three witnesses, in the order they vote, the question each one answers, and what one vote is called. */
export const DROP_WITNESSES = { shopify: 'Shopify', ga4: 'GA4', clarity: 'Clarity' };
export const WITNESS_ASKS = { shopify: 'Do visitors buy?', ga4: 'Do they add to cart?', clarity: 'Do they get stuck?' };
export const VOTE_LABEL = { worse: DROP_STATE.worse.label, better: DROP_STATE.better.label, usual: DROP_STATE.usual.label, too_little: 'Not enough data yet' };

/** What each measured share of the page's visits is, in plain words (cro/drop_cards.py witness measures). */
export const MEASURE_LABEL = {
    orders: 'Bought something', carts: 'Added to cart', engaged: 'Stayed and looked around',
    rage_clicks: 'Clicked again and again', dead_clicks: 'Clicked and nothing happened', quick_backs: 'Left and came straight back',
    script_errors: 'Saw a page error',
};

/** Drop points' words when other days than the 28 before were picked under "Compare to" (owner, 25 Dec 2026): those
 *  days are "before", never "normal". `normal` is the answer's own flag; every sentence of the tab goes through here. */
export function comparedWords(text, normal) {
    if (normal || typeof text !== 'string') return text;
    return text.replace('No normal figures', 'No figures').replace('Normal is ', 'Before, it was ').replace(/\bNormal\b/g, 'Before').replace(/\bnormal\b/g, 'before');
}

/** The days of its own a tool needs in the 28 before it may vote (drop_points.py min_history). */
export const MIN_HISTORY_DAYS = 21;

/** Why a tool cannot judge the page yet, or null when it can. */
export function witnessNote(w) {
    if (!w.days) return 'No past figures for this page.';
    const need = w.need ?? MIN_HISTORY_DAYS;
    if (w.days < need) return `Has ${w.days} past day${w.days === 1 ? '' : 's'}; it needs ${need} to judge.`;
    return w.vote === 'too_little' ? `${DROP_STATE.too_little.label}.` : null;
}

/** "About $1,000 at stake": the orders lost times one average order; '—' without a figure, none when sold more than normal. */
export function stakeText(cents) {
    if (cents === null || cents === undefined) return '—';
    return cents === 0 ? 'none' : money(cents / 100, 'USD', 0);
}

/** '14:00' for an hour of the day. */
export const fmtHour = (h) => `${String(h).padStart(2, '0')}:00`;

/** The rows a small chart on Home draws (owner, 7 Dec 2026: the strip's tiles change the charts below). A picked week or
 *  month (period "custom" of two or more days, as cro/company.py chart_start) shows exactly its own days, even when only
 *  one of them is finished yet; a preset, or one picked day, keeps the `latest` rows. */
export function tileDays(rows, h, latest) {
    if (h.period === 'custom' && h.from < h.to) return rows.filter((d) => d.date >= h.from && d.date <= h.to);
    return rows.slice(-latest);
}

/**
 * Where a date picker's panel goes so it stays inside the page area (8 Dec 2026: on tablets it ran under the sidebar
 * strip and past the scrollbar). `panel` is { left, width } as drawn at its button; `area` is { left, right }, the page
 * area between the sidebar and the scrollbar. Returns how far to move it (`shift`, negative = left) and, when the
 * area is narrower than the panel, the width to narrow it to (`maxWidth`, otherwise null).
 */
export function fitInside(panel, area, gap = 16) {
    const room = Math.max(0, area.right - area.left - 2 * gap);
    const width = Math.min(panel.width, room);
    const left = Math.max(area.left + gap, Math.min(panel.left, area.right - gap - width));
    return { shift: left - panel.left, maxWidth: width < panel.width ? width : null };
}

/* ------------------------------------------------------------------ page attention and visitor journey */
/* Owner, 11 Dec 2026 (docs/plans/cro-journey.md): Clarity's behaviour figures per landing page and the visitor journey,
 * in plain words. The figures come from /api/cro/page-attention (cro/attention.py) and /api/cro/journey
 * (cro/journey.py); these are only their words and formats. */

/** Clarity's problems on a page in plain words (owner, 25 Dec 2026: read by someone who knows nothing about them);
 * `help` gives Clarity's own name. Script errors are shown, never a reason to name a page. */
export const ATTENTION_PROBLEMS = [
    { key: 'quick_backs', label: 'Came straight back', help: 'Clarity calls this a quick back: someone opened another page and returned within moments.' },
    { key: 'dead_clicks', label: 'Clicked something that did nothing', help: 'Clarity calls this a dead click: a click on something that is not a link or a button.' },
    { key: 'rage_clicks', label: 'Clicked one spot again and again', help: 'Clarity calls this a rage click: many fast clicks on one spot, because it did not respond.' },
    { key: 'script_errors', label: 'Errors in the page\'s code', help: 'Clarity calls this a script error. It mostly comes from apps and tracking tags, so it never puts a page on the list.' },
];
export const ATTENTION_DEVICES = [{ key: 'all', label: 'All devices' }, { key: 'mobile', label: 'Phones' }, { key: 'desktop', label: 'Computers' }, { key: 'tablet', label: 'Tablets' }];
export const JOURNEY_DEVICE = { mobile: 'Phones', desktop: 'Computers', tablet: 'Tablets' };

/** A share of visits (0-1) as a whole percent; "—" without one. */
export function shareText(rate, digits = 0) {
    return rate === null || rate === undefined || Number.isNaN(rate) ? '—' : pct(rate * 100, digits);
}

/** Seconds as "45 s" or "2 min 5 s"; "—" without a figure. Rounded once, so 59.6 s reads "1 min 0 s", never "60 s". */
export function secondsText(s) {
    if (s === null || s === undefined || Number.isNaN(s)) return '—';
    const whole = Math.round(s);
    return whole < 60 ? `${whole} s` : `${Math.floor(whole / 60)} min ${whole % 60} s`;
}

/** Minutes to one decimal ("2.8 min"); "—" without a figure. */
export function minutesText(m) {
    return m === null || m === undefined || Number.isNaN(m) ? '—' : `${Number(m).toFixed(1)} min`;
}

/** A figure's earlier value under it: "▲ from 3.1%", "▼ from 4.0%", "same" when both read alike, null without both.
 * In grey: a move is not judged here, so it is never red or green. `text` writes the figure. */
export function fromText(now, before, text) {
    if (now === null || now === undefined || before === null || before === undefined) return null;
    return text(now) === text(before) ? 'same' : `${now > before ? '▲' : '▼'} from ${text(before)}`;
}

/** A journey with GA4's product step joined in (cro/journey.py product_step, read apart as GA4 can take half a minute);
 * unchanged when the journey already has it or the step was not read. */
export function withProduct(j, step) {
    if (!j || j.ga4 || step?.state !== 'ok') return j ?? null;
    const none = { people: null, product_rate: null };
    const join = (lines) => (r) => ({ ...r, ...(lines[r.name] ?? none) });
    return { ...j, ga4: true, all: { ...j.all, ...(step.all ?? none) }, devices: j.devices.map(join(step.devices)), landing_pages: j.landing_pages.map(join(step.landing_pages)) };
}

/** The problems a page is judged on (script errors are only shown; as cro/attention.py RANKED_BY). */
const ATTENTION_RANKED = ['rage_clicks', 'dead_clicks', 'quick_backs'];

/**
 * Page attention's rows for one device, busiest first. `look` holds why a page needs a look (attentionLook), empty when it
 * does not; `few` marks a page with fewer than `minVisits` visits on that device, or counted by Clarity for coming back (its shares say little).
 */
export function attentionRows(pages, device, minVisits, filter = 'all') {
    const rows = pages.map((p) => {
        const row = { path: p.path, kind: p.kind, f: p.devices[device], before: p.before?.[device] ?? null, beside: p.beside?.[device] ?? null,
            change: p.change?.[device] ?? null, fewerNow: Boolean(p.fewer_now) };
        return { ...row, few: row.f.visits < minVisits || (row.f.problems.quick_backs?.of ?? 0) < minVisits, moved: moved(row.f, row.before, row.change), look: attentionLook(row) };
    });
    return filter === 'all' ? rows.sort((a, b) => (b.f.visits - a.f.visits) || byPath(a, b)) : attentionMoved(rows, filter);
}

const byPath = (a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0);
/** The rows that got worse (or better), the biggest change first. */
function attentionMoved(rows, verdict) {
    return rows.filter((r) => r.change?.verdict === verdict).sort((a, b) => Math.abs(b.moved) - Math.abs(a.moved) || byPath(a, b));
}

/** Why a page needs a look, the most visits lost first: each problem judged clearly above the pages like it or above the
 * days before, as { k, similar, before, extra }: the rates it is set against (null when not the reason), and how many visits
 * more than that had the problem. */
export function attentionLook({ f, before, beside, change }) {
    return ATTENTION_RANKED.map((k) => {
        const p = f.problems[k];
        const similar = beside?.[k]?.clear ? beside[k].rate : null;
        const was = change?.problems[k] === 'worse' ? before.problems[k].rate : null;
        const over = [similar, was].filter((r) => r !== null).map((r) => p.went - p.of * r);
        return over.length ? { k, similar, before: was, extra: Math.max(...over) } : null;
    }).filter(Boolean).sort((a, b) => b.extra - a.extra);
}

/** The rows that need a look, the most visits lost first. */
export function attentionChecks(rows) {
    return rows.filter((r) => r.look.length).sort((a, b) => b.look[0].extra - a.look[0].extra || byPath(a, b));
}

const BACK_JUDGED = ['same', 'better', 'worse'];
/** The page's answer in one sentence for the device shown, and what it means: { title, sub, tone }. */
export function attentionAnswer(rows, device) {
    const on = VIEW_WORD[device] ?? '';
    const checks = attentionChecks(rows);
    if (checks.length) {
        const back = checks.every((r) => r.look[0].k === 'quick_backs');
        const clicks = checks.every((r) => r.look[0].k !== 'quick_backs');
        const n = checks.length;
        return { tone: 'crit', title: `${n} page${n === 1 ? ' needs' : 's need'} a look${on}${back ? ': visitors click, then come straight back' : clicks ? ': visitors click there and nothing happens' : ''}`,
            sub: clicks ? 'They click on something that is not a link, or that does not respond.' : 'Coming straight back usually means that what they opened was not what they wanted.' };
    }
    const beside = rows.filter((r) => r.beside?.quick_backs), compared = rows.filter((r) => BACK_JUDGED.includes(r.change?.problems.quick_backs));
    const judged = new Set([...beside, ...compared]).size;
    if (!judged) return { tone: null, title: `Too few visits${on} to say`, sub: 'Pick more days, or All devices.' };
    const than = [beside.length ? 'the pages like it' : '', compared.length ? 'before' : ''].filter(Boolean).join(', or than ');
    const most = judged * 2 >= rows.length;   // "Nothing to fix" is not said from a few pages
    return { tone: most ? 'ok' : null, title: most ? `Nothing to fix${on}: no page stands out` : `No page stands out${on}, but most have too few visits`, sub: `${judged} of ${rows.length} page${rows.length === 1 ? '' : 's'} had enough visits to judge. None is clearly worse than ${than}.` };
}

/** The three questions under the answer, for the device shown: [{ key, ask, answer, line, tone }]. The first two add every
 * page read, so they count page visits: a visitor counts once on each page seen. */
export function attentionTiles(d, device, rows) {
    const now = d.totals?.[device], was = d.totals_before?.[device];
    if (!now) return [];
    const FEW = 'Too few visits to say';
    const enough = (x) => Boolean(x && x.of >= d.min_visits);
    const rate = (x) => x.went / x.of;
    const { quick_backs: back, dead_clicks: dead, rage_clicks: rage } = now;
    const named = rows.filter((r) => r.look.some((l) => l.k !== 'quick_backs')).length;
    const rare = Math.max(rate(dead), rage.of ? rate(rage) : 0) < 0.01;
    const c = d.compare?.on ? d.counts?.[device] : null;
    const judged = rows.some((r) => BACK_JUDGED.includes(r.change?.verdict));
    const names = (v) => {
        const all = attentionMoved(rows, v).map((r) => attentionName(r.path));
        return `${v === 'worse' ? 'Worse' : 'Better'}: ${all.slice(0, 2).join(', ')}${all.length > 2 ? ` and ${all.length - 2} more` : ''}`;
    };
    const both = (f) => [c.worse ? f('worse') : '', c.better ? f('better') : ''].filter(Boolean);
    const change = !c ? ['Not compared', 'No earlier days to set these beside.'] : !judged ? [FEW, 'No page has enough visits on both sides.']
        : c.worse || c.better ? [both((v) => `${c[v]} ${v}`).join(', '), `${both(names).join('. ')}.`] : ['No', 'No page is clearly better or worse than before.'];
    return [
        { key: 'find', ask: 'Do visitors find what they want?', answer: enough(back) ? `${shareText(rate(back))} come straight back` : FEW,
            line: enough(was?.quick_backs) ? `Before: ${shareText(rate(was.quick_backs))}` : `${fmtInt(back.went)} of ${fmtInt(back.of)} page visits`, tone: null },
        { key: 'click', ask: 'Do they click things that do nothing?', answer: !enough(dead) ? FEW : named ? `On ${named} page${named === 1 ? '' : 's'}` : rare ? 'Almost never' : 'Sometimes',
            line: `${fmtInt(dead.went)} of ${fmtInt(dead.of)} page visits${rage.went ? `; ${fmtInt(rage.went)} clicked one spot again and again` : ''}`, tone: enough(dead) && !named && rare ? 'ok' : null },
        { key: 'change', ask: 'Did any page change?', answer: change[0], line: change[1], tone: null },
    ];
}

const ATTENTION_NAMES = { '/search': 'Search results', '/collections/all': 'All products (all)', '/cart': 'Cart' };
/** A page's name in words; its address stands beside it, as two pages can share a name. */
export function attentionName(path) {
    return ATTENTION_NAMES[path] ?? pageName(path);
}

/** What the pages it is set beside are called. */
export function likeIt(kind, k) {
    if (k !== 'quick_backs') return 'All other pages';
    return kind === 'product' ? 'Other product pages' : 'Other product lists';
}

const ON_A = { desktop: 'computer', tablet: 'tablet' };
/** What to do about a problem on a page of this kind, on the device shown (a phone for all devices). */
export function attentionTodo(kind, path, k, device) {
    const on = `on a ${ON_A[device] ?? 'phone'}`;
    if (k !== 'quick_backs') return WHY_TODO[k];
    if (path === '/search') return `Search your 5 most common words ${on}. Are the right products at the top?`;
    if (kind === 'list') return `Open this page ${on} and open the first 5 products. Does each one show the photo, price and size the list showed?`;
    return `Open this page ${on} and try its links and photos. Does each one open what you expect?`;
}

/** The table's last column in a word or two: { text, tone }; tone is the pill's colour, null for plain text. */
export function attentionResult(row) {
    const v = row.change?.verdict;
    if (row.look.length) return { text: 'Needs a look', tone: 'crit' };
    if (v === 'better') return { text: 'Got better', tone: 'ok' };
    if (row.fewerNow) return { text: 'Fewer visits now', tone: null };
    if (row.few) return { text: 'Too few visits to say', tone: null };
    if (row.beside?.quick_backs || row.change?.problems.quick_backs === 'same') return { text: 'Nothing unusual', tone: null };
    return v === 'new' ? { text: 'New page', tone: null } : { text: 'Nothing to compare with', tone: null };
}

/** The biggest move, in points, among the figures judged to have changed: the most worsening for a page that got
 * worse (positive), the most improvement for one that got better (negative); 0 otherwise. Sorts the two filters. */
function moved(now, before, change) {
    if (!before || !change || !['worse', 'better'].includes(change.verdict)) return 0;
    const moves = ATTENTION_RANKED.filter((k) => change.problems[k] === change.verdict).map((k) => (now.problems[k].rate - before.problems[k].rate) * 100);
    return change.verdict === 'worse' ? Math.max(...moves) : Math.min(...moves);
}

/* Got worse / Got better (manager's request, 17 Dec 2026; docs/plans/cro-attention-changes.md): this week against the
 * week before, judged by cro/attention.py; these are only the words. */
/** The filter beside the device picker, with how many pages each holds on that device. */
export function attentionFilters(counts, device, all) {
    const c = counts?.[device] ?? { worse: 0, better: 0 };
    return [{ key: 'all', label: `All pages (${all})` }, { key: 'worse', label: `Got worse (${c.worse})` }, { key: 'better', label: `Got better (${c.better})` }];
}

/** "Dec 16". */
export function shortDay(iso) {
    const [, m, d] = iso.split('-').map(Number);
    return `${MONTHS[m - 1]} ${d}`;
}

/** The line above the table: which days are compared and which have no Clarity figures, or why they are not
 * compared. Null when there is nothing to compare: no stored rows, or "No comparison" picked. */
export function compareLine(c) {
    if (!c?.before) return null;
    const days = `${fmtSpan(c.this.from, c.this.to)} against ${fmtSpan(c.before.from, c.before.to)}.`;
    if (c.on) {
        const gaps = [...c.this.missing, ...c.before.missing].map(shortDay);
        return `${days}${gaps.length ? ` No Clarity figures for: ${gaps.join(', ')}.` : ''} A page is called better or worse only when the change is too big to be chance.`;
    }
    if (c.starts) return `Changes start on ${shortDay(c.starts)}, once Clarity has ${c.min_days} days read in each week.`;
    if (c.before.from < CLARITY_FIRST) return `${days} Changes are not shown: Clarity has figures only from ${fmtSpan(CLARITY_FIRST, CLARITY_FIRST)}.`;
    return `${days} Changes are not shown: each side needs ${c.min_days} day${c.min_days === 1 ? '' : 's'} of Clarity figures, and has ${c.this.days} and ${c.before.days}.`;
}

/** "Changed Dec 12" for a page the team marked as changed in the days compared (newest change first); null otherwise. */
export function changedText(changed, path) {
    const items = changed?.[path];
    return items?.length ? `Changed ${shortDay(items[0].date)}` : null;
}

/* Why a page got worse or better (owner, 17 Dec 2026: "flowmerce me bhi pata chale ki why page decrease"). Clarity says
 * what changed, never why, so the cause is the team's own change-log words, given as the likely cause. */
/** What to do about a figure that got worse. */
const WHY_TODO = {
    rage_clicks: 'Watch some visits and find the spot clicked again and again: a button, slider or filter that does not work or is slow. Fix it or take it out.',
    dead_clicks: 'Open the click map and find where visitors click. Make that photo or text a link to what they expect.',
};
const VIEW_WORD = { all: '', mobile: ' on phones', desktop: ' on computers', tablet: ' on tablets' };

/**
 * The likely cause of a page getting worse or better, from the team's own change log (`changes`: [{ date, change }], newest
 * first), as { label, text, marked }; without a change, where else to look. With `compare` (the days), only changes after
 * the first day compared with and up to the last day read can explain the move: one on that first day touches both sides
 * alike, one made after the last day read none.
 */
export function attentionCause(verdict, changes, compare = null) {
    const inside = (c) => !compare || (c.date > compare.before.from && c.date <= compare.this.to);
    const said = (changes ?? []).filter(inside).map((c) => `${shortDay(c.date)}${c.change ? ` ("${c.change}")` : ''}`);
    const worse = verdict === 'worse', many = said.length > 1;
    if (said.length) return { label: 'Likely cause', marked: true, text: `The team changed this page on ${said.join(' and on ')}. ${worse ? `Check ${many ? 'those changes' : 'that change'} first.` : `${many ? 'Those changes' : 'That change'} likely helped.`}` };
    return { label: 'Cause', marked: false, text: worse ? 'No change was marked for this page in these dates. Check whether new ads or a sale sent different visitors here.'
        : 'No change was marked for this page. If you know what changed (ads, a sale, the theme), mark it with "We changed this page" on Page clicks so the team knows what worked.' };
}

/** The page's full address on the store's web address, for Clarity's URL box. */
export function pageAddress(home, path) {
    return home ? `https://${home}${path}` : path;
}

/* ------------------------------------------------------------------ homepage ideas */
/* Owner, 11 Dec 2026 (docs/plans/cro-homepage-ideas.md): our homepage against the brands we watch. The figures come
 * from /api/cro/homepage-ideas (cro/homepage_ideas.py and cro/homepage_read.py); these are only their words. */

/** The devices the homepage figures are shown for (GA4's names). */
export const HOMEPAGE_DEVICES = [{ key: 'mobile', label: 'Phones' }, { key: 'desktop', label: 'Computers' }];

/* Plain names for a homepage's parts (owner, 14 Dec 2026: "user friendly karo"; theme words such as "Cpc bf deals",
 * "Custom content" or "App block" meant nothing to the team). A kind that says what the part is wins; a generic kind
 * ("custom_content", a numbered app block, a theme's own name) is named from its words when they show what it is. */
const SECTION_NAMES = {
    hero: 'Main photo', static_primary_hero: 'Main photo', hero_banner: 'Main photo', full_hero: 'Main photo', split_hero: 'Main photo',
    main_banner: 'Main photo', slideshow: 'Main photo (slides)', hero_slideshow: 'Main photo (slides)', hero_slider: 'Main photo (slides)',
    trust: 'Trust badges', categories: 'Categories', collection_list: 'Categories', visual_category: 'Categories', featured_collections: 'Categories',
    shop_by_category: 'Categories', collection_links: 'Categories', best_sellers: 'Best sellers', best_seller: 'Best sellers',
    featured_products: 'Featured products', featured_collection: 'Product row', product_carousel: 'Product row', products_carousel: 'Product row',
    collection_tabs: 'Product tabs', reviews: 'Reviews', review_cards: 'Reviews', testimonials: 'Reviews', newsletter: 'Newsletter sign-up',
    instafeed: 'Instagram', featured_blog: 'Journal', journal: 'Journal', about: 'Our story', promo_banner: 'Offer banner', countdown_timer: 'Countdown',
    recent: 'Recently viewed', logo_list: 'Logos', press: 'Press logos', video: 'Video', image_banner: 'Main photo',
    featured_product: 'Featured product', main_product: 'Featured product', product_grid: 'Product row',
};
const GENERIC_NAMES = {
    banners: 'Banners', shoppable_banners: 'Banners', image_with_text: 'Picture and text', text_with_media: 'Picture and text',
    rich_text: 'Text', richtext: 'Text', text: 'Text', multi_column: 'Columns', multicolumn: 'Columns', collage: 'Picture collage',
    gallery: 'Pictures', custom_content: 'Content block', mixed: 'Mixed block',
};
// What a part's own words show it is, first match wins (an offer before trust badges: "45% off, free shipping" is an offer).
const NAME_FROM_WORDS = [
    ['Instagram', /instagram/i],
    ['Offer banner', /(?<!\d)\d{1,3}\s?%\s*off|\$\s?\d[\d,.]*\s*off|\bsale\b(?!\s*price)|\bdeals?\b/i],
    ['Trust badges', /free (us |usa )?shipping|easy returns|secure (& |and )?(safe )?checkout|money.back|guarantee/i],
    ['Reviews', /\breviews?\b|testimonials?/i],
    ['Newsletter sign-up', /newsletter|subscribe/i],
    ['Our story', /our story|about us/i],
];

/** A part of a homepage in plain words: "Strip at the very top", what its kind or its words show it is, "Block from an
 * app" for an app's numbered block, else the theme's kind in words. */
export function sectionName(s) {
    if (s.role === 'top_bar') return 'Strip at the very top';
    const kind = String(s.kind || '').replace(/-/g, '_').toLowerCase().replace(/^(index|home|lf|ss)_/, '');
    if (SECTION_NAMES[kind]) return SECTION_NAMES[kind];
    if (/product/.test(kind)) return 'Product row'; // its "Sale price" and "(120 reviews)" make it no offer or reviews part
    const said = [s.text, ...(s.headings ?? []), ...(s.buttons ?? [])].filter(Boolean).join(' · ');
    const guess = NAME_FROM_WORDS.find(([, re]) => re.test(said));
    if (guess) return guess[0];
    if (GENERIC_NAMES[kind]) return GENERIC_NAMES[kind];
    if (!kind || /^[0-9a-f_]{12,}$/.test(kind) || /\d{6,}/.test(kind)) return 'Block from an app';
    const words = kind.replace(/_/g, ' ').trim();
    return words.charAt(0).toUpperCase() + words.slice(1);
}

/** The strip at the top in one line, with repeats dropped: themes put a phone and a computer copy of each message in
 * the page, so any run of 4 words already said is left out ("Up to 70% off ... Up to 70% off sitewide" keeps one). */
export function topStripText(text) {
    // Messages the theme already separates (| · •) are compared whole, so two that share their first words
    // ("Free shipping over $50 | Free shipping over $100") both stay; repeats inside one message are dropped by words.
    const seenMessages = new Set();
    return String(text || '').split(/\s*[|·•]\s*/).map(dropRepeats).filter((m) => {
        const k = m.toLowerCase();
        if (!m || seenMessages.has(k)) return false;
        seenMessages.add(k);
        return true;
    }).join(' · ');
}

function dropRepeats(message) {
    const words = message.split(/\s+/).filter(Boolean);
    const key = (i) => words.slice(i, i + 4).map((w) => w.toLowerCase().replace(/[^a-z0-9%$]/g, '')).join(' ');
    const seen = new Set();
    const kept = [];
    for (let i = 0; i < words.length;) {
        if (i + 4 <= words.length && seen.has(key(i))) {
            i += 4;
            while (i < words.length && seen.has(key(i - 3))) i += 1; // the rest of the same repeat
            continue;
        }
        if (i + 4 <= words.length) seen.add(key(i));
        kept.push(words[i]);
        i += 1;
    }
    return kept.join(' ');
}

/** The prices a part shows, as a range: "Prices shown: $22.99 to $67.99"; null when none can be read. */
export function pricesText(prices) {
    const n = (prices ?? []).map((p) => Number(String(p).replace(/[^0-9.]/g, ''))).filter((v) => Number.isFinite(v) && v > 0);
    if (!n.length) return null;
    const lo = Math.min(...n);
    const hi = Math.max(...n);
    const sign = String(prices.find((p) => /[^\d\s.,]/.test(String(p))) ?? '$').match(/[^\d\s.,]+/)?.[0] ?? '$';
    const f = (v) => `${sign}${v.toLocaleString('en-US', { minimumFractionDigits: Number.isInteger(v) ? 0 : 2, maximumFractionDigits: 2 })}`;
    return lo === hi ? `Price shown: ${f(lo)}` : `Prices shown: ${f(lo)} to ${f(hi)}`;
}

/** What a site's newest read says, in words. */
export const HOMEPAGE_STATUS = {
    read: null,
    refused: 'The site does not allow reading.',
    not_readable: 'This homepage cannot be read without a browser.',
    failed: 'The last read failed; it is tried again during the week.',
    not_read_yet: 'Not read yet: homepages are read once a week.',
};

/**
 * The figures line for one device: homepage visits' order rate against the store's, and Clarity's scroll, quick backs
 * and script errors on the homepage. Missing parts are null.
 */
export function homepageFigures(figures, device) {
    const v = figures?.ga4?.visits?.[device] ?? null;
    const c = figures?.clarity?.devices?.[device] ?? null;
    return {
        homeRate: v?.home_rate ?? null, storeRate: v?.store_rate ?? null, homeVisits: v?.home_visits ?? null,
        scroll: c && c.visits ? c.scroll : null, clarityVisits: c?.visits ?? null,
        quickBacks: c && c.visits ? c.problems?.quick_backs?.rate ?? null : null,
        scriptErrors: c && c.visits ? c.problems?.script_errors?.rate ?? null : null,
        next: figures?.ga4?.next?.[device]?.pages ?? [],
    };
}

/* "Quick fixes for our homepage" (owner, 14 Dec 2026): three checks Flowmerce makes on our own homepage from the weekly
 * read, with no Claude and no cost: the main photo has words and a button, the page shows one offer and not several,
 * and no words from a season that is over. `today` is the store's own day (YYYY-MM-DD), passed in so tests can set it. */

// When each season's words are out of date: month and day of the store's today. Sales often run a few days past the
// day itself (Black Friday into Cyber Week), so each ends a little after it.
const SEASONS = [
    { word: 'Thanksgiving', re: /thanksgiving/i, over: (m) => m === 12 || m <= 10 },
    { word: 'Black Friday', re: /black\s*friday|\bbfcm\b/i, over: (m, d) => (m === 12 && d >= 8) || m <= 10 },
    { word: 'Cyber Monday', re: /cyber\s*(monday|week)/i, over: (m, d) => (m === 12 && d >= 8) || m <= 10 },
    { word: 'Halloween', re: /hallowe.?en/i, over: (m, d) => (m === 11 && d >= 8) || m === 12 || m <= 8 },
    { word: 'Fall', re: /\b(fall|autumn)\s+(collection|decor|table|favou?rites|edit|sale|and|celebration)|\b(for|this|your)\s+(fall|autumn)\b/i, over: (m) => m === 12 || m <= 8 },
    { word: 'Christmas', re: /christmas|\bxmas\b/i, over: (m, d) => (m === 12 && d >= 28) || m <= 9 },
    { word: "Valentine's Day", re: /valentine/i, over: (m, d) => (m === 2 && d >= 16) || (m >= 3 && m <= 11) },
];

/** Where a part sits, as the part-by-part list numbers it. */
function partWhere(s, i) {
    return s.role === 'top_bar' ? 'the strip at the very top' : `part ${i + 1}`;
}

/** The different offers the strip at the top and the headings show: each "N% off" once, and "$N off" amounts together
 * (a "spend more, save more" ladder is one offer). Buttons are left out: "Quilts up to 61% off" is one sale's detail. */
export function offersSeen(sections) {
    const pcts = [];
    const dollars = [];
    for (const s of sections ?? []) {
        const said = [s.role === 'top_bar' ? s.text : '', ...(s.headings ?? [])].join(' · ');
        for (const m of said.matchAll(/(?<!\d)(\d{1,3})\s?%\s*off/gi)) if (!pcts.includes(`${m[1]}% off`)) pcts.push(`${m[1]}% off`);
        for (const m of said.matchAll(/\$\s?(\d[\d,]*)(?:\.\d\d)?\s*off/gi)) if (!dollars.includes(`$${m[1]} off`)) dollars.push(`$${m[1]} off`);
    }
    return dollars.length ? [...pcts, dollars.join(' / ')] : pcts;
}

/** Season words that are over on `today`, each with the first place it was seen. */
export function staleWords(sections, today) {
    const [, m, d] = String(today || '').split('-').map(Number);
    if (!m || !d) return [];
    const out = [];
    for (const season of SEASONS) {
        if (!season.over(m, d)) continue;
        const i = (sections ?? []).findIndex((s) => season.re.test([s.text, ...(s.headings ?? []), ...(s.buttons ?? [])].join(' · ')));
        if (i >= 0) out.push({ word: season.word, where: partWhere(sections[i], i), at: i, re: season.re });
    }
    return out;
}

/** A part's place on the page as "Each homepage, part by part" numbers and names it: "Part 5 · Offer banner". */
export function placeName(s, i) {
    return s.role === 'top_bar' ? 'Strip at the very top' : `Part ${i + 1} · ${sectionName(s)}`;
}

/** The short piece of a part's words that holds `re`'s first match: the heading or the strip's sentence when it is
 * short, else the match with 4 words before and 3 after ("…SALE UP TO 70% OFF + 90 Days…"). Null when nothing matches. */
export function quoteWith(s, re) {
    const find = new RegExp(re.source, re.flags.replace('g', ''));
    const pieces = s.role === 'top_bar'
        ? [...topStripText(s.text).split(' · ').flatMap((m) => m.split(/(?<=[.!])\s+/)), ...(s.headings ?? []), ...(s.buttons ?? [])].filter(Boolean)
        : [...(s.headings ?? []), ...(s.buttons ?? []), s.text].filter(Boolean);   // a season word may sit in a button
    const piece = pieces.find((p) => find.test(p));
    if (!piece) return null;
    if (piece.length <= 60) return piece;
    const m = piece.match(find);
    const left = piece.slice(0, m.index);
    const right = piece.slice(m.index + m[0].length);
    const before = left.split(/\s+/).filter(Boolean);
    const after = right.split(/\s+/).filter(Boolean);
    // a word the match starts or ends inside stays whole: "$700," keeps its comma, "(70%" its bracket
    const head = before.slice(-4).join(' ') + (/\s$/.test(left) ? ' ' : '');
    const tail = (/^\s/.test(right) ? ' ' : '') + after.slice(0, 3).join(' ');
    return `${before.length > 4 ? '…' : ''}${(head + m[0] + tail).trim()}${after.length > 3 ? '…' : ''}`;
}

const OFFER_WORDS = [
    [/(?<!\d)(\d{1,3})\s?%\s*off/gi, (m) => `${m[1]}% off`],
    [/\$\s?(\d[\d,]*)(?:\.\d\d)?\s*off/gi, (m) => `$${m[1]} off`],
];
// the offer's own words, any spacing ("20%  off" is quoted from the strip's "20% off"), never inside a bigger number
const literally = (text) => new RegExp(`(?<![\\d.,])${text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s*')}`, 'i');

/** Each part that says a different offer, with its words, in page order. A repeat of an offer already listed is left
 * out, so the lines show where each offer that `offersSeen` counts first appears. */
export function offerPlaces(sections) {
    const seen = new Set();
    const out = [];
    (sections ?? []).forEach((s, i) => {
        const said = [s.role === 'top_bar' ? s.text : '', ...(s.headings ?? [])].join(' · ');
        const quotes = [];
        for (const [re, name] of OFFER_WORDS) {
            for (const m of said.matchAll(re)) {
                const offer = name(m);
                if (seen.has(offer)) continue;
                const q = quoteWith(s, literally(m[0]));
                if (!q) continue;   // not quotable here: a later part that shows it lists it
                seen.add(offer);
                if (!quotes.includes(q)) quotes.push(q);
            }
        }
        if (quotes.length) out.push({ place: placeName(s, i), said: quotes, quoted: true });
    });
    return out;
}

/** The three checks on our newest read, or null when our homepage has not been read. Every check gives the same
 * parts (owner, 17 Dec 2026: "which page, and where"), so a new check fits the card as it is: a title, where on the
 * page (each part with its own words) and what to do. */
export function homepageChecks(site, today) {
    if (!site || !site.is_ours || site.status !== 'read' || !site.sections?.length) return null;
    const out = [];
    const i = site.sections.findIndex((s) => s.role !== 'top_bar');
    const first = site.sections[i];
    if (first && first.images > 0 && !first.headings?.length && !first.buttons?.length)
        out.push({ key: 'photo', title: 'The main photo at the top has no words and no button',
            where: [{ place: placeName(first, i), said: [`${first.images} picture${first.images === 1 ? '' : 's'}, no heading, no button`] }],
            todo: 'Put one short line on the photo that says what we sell, and a "Shop now" button. It is the first thing every visitor sees.' });
    const offers = offersSeen(site.sections);
    if (offers.length >= 2)
        out.push({ key: 'offers', title: `${offers.length} different offers on one page: ${offers.join(', ')}`, where: offerPlaces(site.sections),
            todo: 'Choose one main offer for the week and use the same words in the strip at the top and in the first offer banner.' });
    const stale = staleWords(site.sections, today);
    if (stale.length)
        out.push({ key: 'season', title: stale.length === 1 ? `"${stale[0].word}" is still on the page, but its season is over`
            : `${stale.slice(0, -1).map((w) => `"${w.word}"`).join(', ')} and "${stale[stale.length - 1].word}" are still on the page, but their seasons are over`,
            where: [...new Set(stale.map((w) => w.at))].map((at) => ({ place: placeName(site.sections[at], at),
                said: [...new Set(stale.filter((w) => w.at === at).map((w) => quoteWith(site.sections[at], w.re)).filter(Boolean))], quoted: true })),
            todo: 'Change them to the season we are in now, or remove them.' });
    return out;
}

/** How homepage visits buy against the whole store, in one plain sentence; null without both figures. Within a tenth
 * either way counts as about the same. */
export function orderRateVerdict(home, store) {
    if (home === null || home === undefined || !store) return null;
    if (home < store * 0.9) return 'Visitors who start on the homepage buy less often than the store as a whole, so the homepage has room to do better.';
    if (home > store * 1.1) return 'Visitors who start on the homepage buy more often than the store as a whole.';
    return 'Visitors who start on the homepage buy about as often as the store as a whole.';
}

/**
 * Offers calendar (owner, 12 Dec 2026; docs/plans/cro-offers-calendar.md): one week's offers in short lines for a
 * calendar cell, the main discount first, then free shipping. Empty when the homepage showed no offer.
 */
export function offerLines(o) {
    if (!o)
        return [];
    const lines = [];
    if (o.pct)
        lines.push(o.pct_up_to ? `Up to ${o.pct}% off` : `${o.pct}% off`);
    else if (o.dollars_off)
        lines.push(`$${o.dollars_off} off`);
    else if (o.product_pct)
        lines.push(`Some products ${o.product_pct}% off`);
    else if (o.sale)
        lines.push('Sale');
    if (o.free_ship_over === 0)
        lines.push('Free shipping, all orders');
    else if (o.free_ship_over)
        lines.push(`Free shipping over $${o.free_ship_over}`);
    else if (o.free_ship)
        lines.push('Free shipping');
    return lines;
}

/** The small tags under a calendar cell: events, a deadline and codes. */
export function offerTags(o) {
    if (!o)
        return [];
    return [...(o.events ?? []), ...(o.deadline ? [o.deadline] : []), ...(o.codes ?? []).map((c) => `Code ${c}`)];
}

const range = ([a, b], f) => (a === b ? f(a) : `${f(a)}–${f(b)}`);
const shipOurs = (c) => (!c.ours_free_ship ? 'ours none shown'
    : c.ours_free_ship_over === 0 ? 'ours on every order'
        : c.ours_free_ship_over ? `ours over $${c.ours_free_ship_over}` : 'ours yes, no minimum shown');
const shipTheirs = (c) => {
    if (!c.theirs_with_free_ship)
        return 'theirs none shown';
    const n = `theirs ${c.theirs_with_free_ship} of ${c.theirs_read} brands`;
    const lo = c.theirs_free_ship_over;
    if (!lo)
        return n;
    return lo[1] === 0 ? `${n}, on every order` : `${n}, minimum ${range(lo, (v) => `$${v}`)}`;
};

/* "They do it, we don't" (owner, 12 Dec 2026; cro/homepage_signals.py): ten things a homepage can do to sell, ours
 * against the watched brands read this week. The server finds them and orders the rows; these are only the words. */

/** Where on the page a signal was seen: the strip at the very top or the section's number, as the side-by-side view numbers them. */
export function signalWhere(found) {
    if (found.top_bar)
        return 'in the strip at the very top';
    return found.at <= 3 ? 'near the top of the page' : 'further down the page';
}

/** The card's answer-first line, or null when no watched brand was read. */
export function gapsText(g) {
    if (!g || !g.read)
        return null;
    const read = `We checked ${g.read} competitor homepage${g.read === 1 ? '' : 's'}`;
    if (!g.ours_read)
        return `${read}, but our own homepage could not be checked this week, so there is nothing to compare yet.`;
    if (!g.gaps)
        return `${read}. They do nothing on this list that we don't.`;
    return `${read}. They do ${g.gaps} thing${g.gaps === 1 ? '' : 's'} that we don't.`;
}

/**
 * "Where our homepage visitors go" (owner, 12 Dec 2026; cro/homepage_attention.py): a page path in words,
 * '/collections/rectangle-tablecloths' -> 'Rectangle tablecloths', '/search' -> 'Search'.
 */
export function pageName(path) {
    const parts = String(path || '').split('/').filter(Boolean);
    if (!parts.length)
        return 'Homepage';
    if (parts.length === 1)
        return parts[0] === 'collections' ? 'All collections' : words(parts[0]);
    const name = words(parts[parts.length - 1]);
    return parts[0] === 'blogs' && parts.length > 2 ? `Blog: ${name}` : name;
}

function words(slug) {
    let raw = slug;
    try {
        raw = decodeURIComponent(slug);
    }
    catch {
        // a malformed '%' (for example '/collections/50%-off') is shown as it is
    }
    const s = raw.replace(/[-_]+/g, ' ').trim();
    const out = s.charAt(0).toUpperCase() + s.slice(1);
    return out.length > 70 ? `${out.slice(0, 69)}\u2026` : out;
}

/** The parts of our homepage that link to a page, in words; null when none does. */
export function linkedFrom(parts) {
    if (!parts || !parts.length)
        return null;
    return parts.map((p) => `${p.name} (${signalWhere(p)})`).join(', ');
}

/** Why "Where our homepage visitors go" has nothing to show yet, or null when it has. */
export function attentionEmpty(a) {
    if (!a)
        return 'Not read yet.';
    if (a.state === 'no_read')
        return 'Our homepage has not been read yet. It is read once a week.';
    if (a.state === 'no_links')
        return 'This fills in after the next weekly read of our homepage (or press Sync now).';
    if (a.state === 'no_ga4')
        return 'GA4\u2019s figures for the pages opened after the homepage are not in yet.';
    return null;
}

/** One row's count, for example "4 of 10 brands". */
export function gapCount(row, read) {
    return `${row.brands.length} of ${read} brand${read === 1 ? '' : 's'} do${row.brands.length === 1 && read === 1 ? 'es' : ''} this`;
}

/** The comparison line above the calendar: our biggest discount and free shipping against the watched brands'. */
export function offersCompareText(c) {
    if (!c || !c.theirs_read)
        return null;
    const ours = c.ours_pct ? `ours ${c.ours_pct}%` : 'ours none shown';
    const theirs = c.theirs_pct ? `theirs ${range(c.theirs_pct, (v) => `${v}%`)} (${c.theirs_with_pct} of ${c.theirs_read} brands)` : 'theirs none shown';
    return `Biggest discount: ${ours}, ${theirs}. Free shipping: ${shipOurs(c)}; ${shipTheirs(c)}.`;
}

/** "Did it work?" (owner, 14 Dec 2026): where a homepage change's 14-day check stands, in plain words. */
export function checkText(check) {
    if (!check)
        return null;
    if (check.ready)
        return 'The check is finished. See the result in Experiments.';
    if (!check.day)
        return `The check starts tomorrow and runs ${check.days} days.`;
    return `Checking: day ${check.day} of ${check.days}.`;
}

/** The share of homepage visits that ordered, before and after a change, for one device (GA4's weekly figures), or null
 * when there is no "before" figure. `when` is the date words of the read that brings the "after" figure. */
export function weeklyText(weekly, device, when) {
    const rate = (side) => side?.devices?.[device]?.rate ?? null;
    const pctOf = (v) => `${(v * 100).toFixed(1)}%`;
    const b = rate(weekly?.before);
    const a = rate(weekly?.after);
    if (b === null)
        return null;
    const before = `Before: ${pctOf(b)} of homepage visits ordered.`;
    if (a === null)
        return `${before} After: comes with the weekly read of ${when}.`;
    const diff = (a - b) * 100;
    return `${before} After: ${pctOf(a)} (${diff >= 0 ? '+' : ''}${diff.toFixed(1)} points).`;
}

/** The ideas still to try, and those marked "Not for us", from "They do it, we don't" and the team's marks. */
export function ideasByMark(rows, marks) {
    const m = marks ?? {};
    const gaps = (rows ?? []).filter((r) => r.gap);
    return {
        toTry: gaps.filter((r) => !m[r.key]),
        notForUs: gaps.filter((r) => m[r.key]?.state === 'not_for_us'),
    };
}

/** The ideas a manager sees first (owner, 17 Dec 2026: "only important suggestions"): the `n` likeliest to help,
 * Claude's own order kept within each level, and the rest behind "More ideas". */
export function ideasFirst(items, n = 3) {
    const rank = { high: 0, medium: 1, low: 2 };
    const sorted = [...(items ?? [])].map((x, i) => [x, i])
        .sort(([a, i], [b, j]) => (rank[a.confidence] ?? 2) - (rank[b.confidence] ?? 2) || i - j).map(([x]) => x);
    return { top: sorted.slice(0, n), more: sorted.slice(n) };
}

/** Claude's homepage ideas (phase B, 14 Dec 2026): the ideas still to decide on and those marked "Not for us". An idea
 * marked "We did this" moves to "Changes we made". */
export function claudeIdeasByMark(items, marks) {
    const m = marks ?? {};
    return {
        toTry: (items ?? []).filter((x) => !m[x.key]),
        notForUs: (items ?? []).filter((x) => m[x.key]?.state === 'not_for_us'),
    };
}

const FIGURE_DEVICE = { phone: 'Phones', computer: 'Computers' };

/** One of our figures an idea quotes, in words: "Phones: 5.6% of visits that start on the homepage order". */
export function ideaFigureText(name, value) {
    const [device, rest = ''] = String(name).split(/\.(.*)/s);
    const who = FIGURE_DEVICE[device] ?? device;
    const v = Number(value);
    if (rest.startsWith('next_share_pct:'))
        return `${who}: ${v}% of the pages opened after the homepage are ${pageName(rest.slice('next_share_pct:'.length))}`;
    const words = {
        home_order_rate_pct: `${v}% of visits that start on the homepage order`,
        store_order_rate_pct: `${v}% of all visits order`,
        home_visits: `${Math.round(v).toLocaleString('en-US')} visits started on the homepage in 4 weeks`,
        scroll_pct: `visitors see about ${v}% of the homepage`,
        quick_backs_pct: `${v}% of homepage visitors come straight back`,
        script_errors_pct: `a script error in ${v}% of homepage visits`,
    }[rest];
    return `${who}: ${words ?? `${rest} ${v}`}`;
}

/** How an idea's result will be seen. */
export function ideaMeasureText(measure) {
    if (measure?.kind === 'next_page_share')
        return `More homepage visitors open ${pageName(measure.page)} next (Where our homepage visitors go, weekly).`;
    if (measure?.kind === 'scroll')
        return 'Visitors scroll further down our homepage (Clarity).';
    return 'More visitors who start on the homepage order (a 14-day check in Experiments once marked "We did this").';
}

export const IDEA_CONFIDENCE = { high: { tone: 'ok', label: 'Likely to help' }, medium: { tone: 'info', label: 'May help' }, low: { tone: 'neutral', label: 'Worth a try' } };

/** The line under Claude's ideas: when they were made, from how many brands, the cost and what the check dropped. */
export function ideasMadeText(ideas, when) {
    if (!ideas?.made_at)
        return null;
    const parts = [`Made ${when} from ${ideas.brands.length} brand${ideas.brands.length === 1 ? '' : 's'}' homepages`];
    if (ideas.cost_usd !== null && ideas.cost_usd !== undefined)
        parts.push(`Claude cost $${Number(ideas.cost_usd).toFixed(2)} that week`);
    if (ideas.dropped)
        parts.push(`${ideas.dropped} idea${ideas.dropped === 1 ? '' : 's'} left out (words or figures that did not match, repeats, or ideas already marked)`);
    return `${parts.join(' · ')}.`;
}

/** Bundles (components/croBundles.jsx): what the Confidence labels mean, with this answer's own thresholds
 *  (baskets.py trust: min_orders, chance_limit), for its info mark. */
export function trustInfo(t) {
    return 'Confidence: how sure we are the two are not together this often by luck, allowing for how many pairs are checked at once. '
        + `High: ${t.min_orders.toLocaleString('en-US')}+ orders together and a check so strict that we are ${pct(100 - t.chance_limit * 100, 0)} sure not even one High pair is luck. `
        + `Medium: under ${pct(t.chance_limit * 100, 0)} chance of luck on its own, but not after that strict allowance. Low: could be chance. `
        + 'Extra orders: orders together beyond what chance would give.';
}

/* ------------------------------------------------------------------ Page clicks (components/croPageClicks.jsx) */
/** "95% range: 6.5% to 9.1%" for an info mark (owner, 17 Dec 2026: rates as Meta shows them, the range behind the "i"). */
export function rangeText(lo, hi) {
    return `95% range: ${lo.toFixed(1)}% to ${hi.toFixed(1)}%`;
}

/** "about $1,213" for whole cents; null when there is no amount. */
export function aboutMoney(cents) {
    return cents ? `about ${money(cents / 100, 'USD', 0)}` : null; // money() rounds to whole dollars
}

/** What a product page is compared with, itself left out: "Other tablecloths", "Other products". */
export function othersText(comparedWith) {
    return comparedWith === 'all products' ? 'Other products' : `Other ${comparedWith.toLowerCase()}`;
}

/** What the phone / computer comparison says, short: "Phone lower: 7.7% vs 8.6% on computer"; null when there are too few
 *  views to tell. */
export function phoneText(devices) {
    if (!devices || devices.phone === 'too_few') return null;
    const pc = devices.desktop.rate, ph = devices.mobile.rate;
    if (devices.phone === 'same') return `Phone and computer alike: ${ph.toFixed(1)}% and ${pc.toFixed(1)}%`;
    return `Phone ${devices.phone}: ${ph.toFixed(1)}% vs ${pc.toFixed(1)}% on computer`;
}

/* ------------------------------------------------------------- Page clicks phase 2 (components/croPageChanges.jsx) */
/** "Did the fix work?" verdicts (modules/cro/page_changes.py judge). */
export const CHANGE_VERDICT = {
    better: { label: 'Better', color: 'var(--good, #067647)' },
    worse: { label: 'Worse', color: 'var(--bad, #b42318)' },
    not_sure: { label: 'Not clear yet', color: 'var(--ink-2)' },
    too_early: { label: 'Too early', color: 'var(--muted)' },
    too_few: { label: 'Too few views', color: 'var(--muted)' },
};

/** What a changed page's rate measures, in words. */
export function changeUnit(kind) {
    return kind === 'product' ? 'of 100 views add to cart' : 'product pages opened per 100 views';
}

/** "Before: 17.1, since: 17.4 product pages opened per 100 views."; null without figures. */
export function changeLine(c) {
    const f = c.figures;
    if (!f) return null;
    const r = (x) => (x === null || x === undefined ? '—' : x.toFixed(1));
    return `Before: ${r(f.before.rate)}, since: ${r(f.after.rate)} ${changeUnit(c.kind)}.`;
}

/** What the verdict means, in plain words. */
export function changeMeaning(c, minViews) {
    const f = c.figures;
    if (!f) return 'GA4 did not answer for this page just now; it is tried again on the next opening.';
    const shop = `${f.shop_change > 0 ? '+' : ''}${f.shop_change.toFixed(1)}%`;
    if (f.verdict === 'too_few')
        return `Only ${f.before.views.toLocaleString('en-US')} views in the 28 days before the change: too few to compare with. Week by week still shows how it goes.`;
    if (f.verdict === 'too_early')
        return `${f.days_after} days and ${f.after.views.toLocaleString('en-US')} views since the change. A verdict needs a full week and ${minViews} views.`;
    if (f.verdict === 'better') return `Clearly better than before, even allowing for the whole shop (${shop} in the same days). Keep it.`;
    if (f.verdict === 'worse') return `Clearly worse than before, even allowing for the whole shop (${shop} in the same days). Think about undoing it.`;
    return `Not clearly different yet. The whole shop moved ${shop}, so about ${f.expected?.toFixed(1) ?? '—'} was expected. It gets clearer as days pass.`;
}

/* ---------------------------------------------------------------- Why checkouts are left (owner, 17 Dec 2026)
 * Words for the Cart & checkout card (modules/cro/checkout_why.py; docs/plans/cro-checkout-why.md). Every figure
 * comes from /api/cro/checkout-why; these only turn it into one plain line and one thing to do. */

/** A card's country code as a name ('US' -> 'United States'); Shopify's own words when it is not a code. */
export function countryName(code) {
    const c = String(code ?? '').trim();
    if (!c) return 'Unknown';
    try {
        return new Intl.DisplayNames(['en'], { type: 'region' }).of(c) ?? c;
    } catch {
        return c;
    }
}

/** A way to pay as people say it (modules/cro/checkout_why.py way_of): Shopify's wallet name, "typed_card" for a
 * card typed in by hand, or the method (paypal). */
export function wayName(key) {
    const k = String(key ?? '').trim();
    const NAMES = { typed_card: 'Card typed in by hand', shopify_pay: 'Shop Pay', apple_pay: 'Apple Pay', google_pay: 'Google Pay',
        paypal: 'PayPal', shopify_installments: 'Shop Pay Installments' };
    if (NAMES[k]) return NAMES[k];
    if (!k || k === 'other') return 'Other';
    return k.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
}

/** A row's result in words a manager reads in 3 seconds (owner, 17 Dec 2026: "Like the rest" was not understood).
 * `failed` for the card tables (payments fail) instead of checkouts left. Only "check" and "less" get a coloured chip;
 * Normal and Too few stay plain text, so the eye goes to what needs doing. */
export function verdictWords(verdict, failed = false) {
    const word = failed ? 'Fails' : 'Left';
    if (verdict === 'likely') return { label: `${word} more · check`, lane: 'lane-event' };
    if (verdict === 'less') return { label: `${word} less`, lane: 'lane-live' };
    if (verdict === 'too_little') return { label: 'Too few to judge', lane: null };
    return { label: 'Normal', lane: null };
}

/** How the result column is read, once above the tables. */
export const VERDICT_KEY = 'Normal: about the same as the others. Check: clearly worse, not by chance. Too few to judge: under 30.';

/** The "All figures" tables: [part, title, name column, others column, one line saying how to read it, failed]. */
export const CHECKOUT_TABLES = [
    ['products', 'Products', 'Product', 'Other products', 'How often each product is left in checkout, next to all other products.', false],
    ['bands', 'Basket size (after discounts)', 'Basket', 'Other baskets', 'How often each basket size is left, next to the other sizes.', false],
    ['codes', 'Discount codes', 'Code', 'Other checkouts', 'How often checkouts with each code are left, next to the other checkouts.', false],
    ['card_brands', 'Cards', 'Card', 'Other cards', 'How often payments fail on each card, next to the other cards.', true],
    ['card_countries', 'Card country', 'Country', 'Other countries', 'How often payments fail on cards from each country, next to other countries.', true],
    ['ways', 'Ways to pay', 'Way to pay', 'Other ways', 'How often payments fail for each way to pay, next to the other ways.', true],
];

/** The days the ways to pay cover: the last 30 complete days, whatever range the page shows, the same days as Shopify's
 * reasons (owner, 18 Dec 2026). Said wherever a ways figure stands next to figures for the page's days. Pure. */
export function waysDays(d) {
    return d?.ways_from ? `Last 30 complete days: ${fmtDay(d.ways_from)} – ${fmtDay(d.ways_to)}.` : '';
}

/** The parts that count failed payments (no money left in checkout: the payment failed, the shopper may pay again). */
const FAIL_PARTS = new Set(['card_brands', 'card_countries', 'ways']);

/** How each table's names are shown; others as Shopify gives them. */
export const TABLE_NAMES = { card_countries: countryName, ways: wayName };

const REASON_KINDS = [
    ['products', 'Product', (r) => `"${r.label}" is left in ${pct(r.share, 1)} of checkouts, the rest of the store ${pct(r.rest_share, 1)}`,
        () => 'Open its product page on a phone: check the price, photos, size and delivery words.'],
    ['bands', 'Basket size', (r) => `Baskets of ${r.label} are left ${pct(r.share, 1)}, other baskets ${pct(r.rest_share, 1)}`,
        () => 'Next to the checkout button, show the delivery date, free returns and secure payment.'],
    ['codes', 'Discount code', (r) => `Checkouts with code ${r.label} are left ${pct(r.share, 1)}, the rest ${pct(r.rest_share, 1)}`,
        (r) => `Try ${r.label} in a real checkout on a few products, and make its terms and end date clear where it is shown.`],
    ['card_brands', 'Card', (r) => `${r.label} payments fail ${pct(r.share, 1)}, other cards ${pct(r.rest_share, 1)}`,
        () => 'In Shopify Payments, look at the declined payments for this card; ask Shopify support if it keeps happening.'],
    ['card_countries', 'Card country', (r) => `Cards from ${countryName(r.label)} fail ${pct(r.share, 1)}, other cards ${pct(r.rest_share, 1)}`,
        () => 'In Shopify Payments, check the fraud filter and the 3-D Secure setting for these cards.'],
    ['ways', 'Way to pay', (r) => `${wayName(r.label)}: ${pct(r.share, 1)} of payments fail, other ways ${pct(r.rest_share, 1)}`,
        (r) => (r.key === 'typed_card' ? 'Put Shop Pay, Apple Pay and PayPal first in checkout: they fill in the card, so fewer payments fail.'
            : `In Shopify Payments, look at the failed ${wayName(r.label)} payments; ask Shopify support if it keeps happening.`)],
];

/** The groups judged "likely" as {key, kind, title, todo, cents, count} lines: biggest extra value left in checkout
 * first, card failures (no value: the money was not lost, the payment failed) after, in Shopify's order. Pure. */
export function checkoutReasons(d) {
    const out = [];
    for (const [part, kind, title, todo] of REASON_KINDS) {
        for (const r of d?.[part] ?? []) {
            if (r.verdict !== 'likely') continue;
            const card = FAIL_PARTS.has(part);
            const failed = `${r.went.toLocaleString('en-US')} of ${r.of.toLocaleString('en-US')} payment attempts failed`;
            out.push({ key: `${part}-${r.key}`, kind, title: title(r), todo: todo(r), cents: card ? null : r.extra_cents,
                count: card ? (part === 'ways' && waysDays(d) ? `${failed}. ${waysDays(d)}` : failed) : `${r.went.toLocaleString('en-US')} left of ${r.of.toLocaleString('en-US')}` });
        }
    }
    const at = (x) => (x.cents === null ? -1 : x.cents);
    return out.sort((a, b) => at(b) - at(a));
}

/** What the orders say about shipping, as one plain fact (left checkouts show no shipping before the address step).
 * No verdict (reviewer, 17 Dec 2026): free shipping on every order does not show shoppers were never charged. */
export function shippingLine(s) {
    if (!s?.orders) return null;
    if (!s.paid) return `All ${s.orders.toLocaleString('en-US')} orders had free shipping.`;
    const free = s.orders - s.paid;
    return `${s.paid.toLocaleString('en-US')} of ${s.orders.toLocaleString('en-US')} orders paid for shipping (${free.toLocaleString('en-US')} were free).`;
}

/** The ways to pay shown as tiles, each {key, name, share, of}: the card typed in by hand first whenever there is one (it
 * fails most: CPC, 30 days to 16 Dec 2026, 49% against 1% on Shop Pay), then the most used, four in all. Pure. */
export function waysShown(ways) {
    const rows = (ways ?? []).filter((r) => r.of > 0);
    const typed = rows.find((r) => r.key === 'typed_card');
    const top = [...rows].sort((a, b) => b.of - a.of).filter((r) => r !== typed).slice(0, typed ? 3 : 4);
    return (typed ? [typed, ...top] : top).map((r) => ({ key: r.key, name: wayName(r.label), share: r.share, of: r.of }));
}

/** Shopify's error codes on failed tries (modules/cro/payment_failures.py REASONS) as what it means and what to do.
 * Every shopper counted here paid on a later try, so a "fraud" stop here stopped a real buyer. */
export const PAY_FAIL_REASONS = {
    bank: { label: 'The bank said no', means: 'The shopper\'s bank declined: not enough money, or it blocked an online or foreign payment.',
        todo: 'Nothing to fix in the store. Keep Shop Pay, PayPal and Apple Pay easy to see, so the shopper can pay another way.' },
    fraud: { label: 'Stopped as possible fraud', means: 'The bank or Shopify\'s fraud check stopped the payment, though these shoppers were real: they paid on a later try.',
        todo: 'In Shopify Payments, look at the fraud and 3-D Secure settings: they stop real buyers too.' },
    details: { label: 'Card details typed wrong', means: 'Wrong card number, security code (CVC) or expiry date.',
        todo: 'Put Shop Pay and Apple Pay first: they fill in the card, so nothing is typed wrong.' },
    verification: { label: 'Bank check (OTP) not passed', means: 'The bank\'s extra check, a code or an app approval, failed or was closed.',
        todo: 'Nothing to change in the store: the bank asks for it.' },
    setup: { label: 'Store payment setup', means: 'A problem in the store\'s payment settings, not the shopper\'s card.',
        todo: 'Open Settings > Payments in Shopify now and check it.' },
    other: { label: 'Other, or no reason given', means: 'Shopify gave a rare reason, or none.', todo: null },
};

/** The failed-try reasons as plain lines {key, label, means, todo, count, codes}, in the server's order. Pure. */
export function payFailLines(p) {
    return (p?.reasons ?? []).map((r) => {
        const w = PAY_FAIL_REASONS[r.key] ?? PAY_FAIL_REASONS.other;
        return { key: r.key, label: w.label, means: w.means, todo: w.todo,
            count: `${r.tries.toLocaleString('en-US')} of ${(p.tries ?? 0).toLocaleString('en-US')} failed tries (${pct(r.share, 0)})`,
            codes: (r.codes ?? []).map(([c, n]) => `${c} ${n}`).join(' · ') };
    });
}

/** Why the reasons are short or missing, in plain words; null when all was read. */
export function payStoppedLine(p) {
    if (!p?.stopped) return null;
    if (p.missing) return 'Shopify could not give the orders just now. Open it again later.';
    return 'Only part of the orders could be read just now, so these counts are low. It reads them again on the next open.';
}

/* "Decisions" on the Action plan (owner, 18 Dec 2026; docs/plans/cro-decisions.md). The server decides and writes every
 * card; these are only the lines around them. */

/** The quick fixes that show before "Show more": the first three, and every payment alert (they stand first). */
export const decisionsShown = (rows) => rows.slice(0, Math.max(3, rows.filter((x) => x.urgent).length));

/** How many decisions there are, in one line: "3 things to do now · 1 to look at first · 4 can wait". With none, every
 * check must have been made before it says so. */
export function decisionsLine(d) {
    const wait = d.decisions.filter((x) => x.wait).length;
    const sure = d.decisions.filter((x) => x.sure && !x.wait).length;
    const look = d.decisions.length - sure - wait;
    if (!d.decisions.length) return d.not_checked.length ? 'Nothing found yet, but not everything could be checked.' : 'Nothing to do now. The checks found nothing.';
    return [sure ? `${sure} thing${sure === 1 ? '' : 's'} to do now` : '', look ? `${look} to look at first` : '', wait ? `${wait} can wait` : ''].filter(Boolean).join(' · ');
}

/** The answer after the team set one card aside (today, the store's day): `list` is fixed or ignored. */
export function putAside(d, key, list) {
    const card = d.decisions.find((x) => x.key === key);
    return card ? { ...d, decisions: d.decisions.filter((x) => x !== card), [list]: [{ ...card, fixed_on: d.today }, ...(d[list] ?? [])] } : d;
}

/** The answer after a card is opened again: back in its place in the list (`order`, its place on the server). */
export function openAgain(d, key) {
    const list = ['fixed', 'ignored'].find((l) => d[l]?.some((x) => x.key === key));
    if (!list) return d;
    const card = d[list].find((x) => x.key === key);
    const { fixed_on: _day, ...open } = card;
    return { ...d, [list]: d[list].filter((x) => x !== card), decisions: [...d.decisions, open].sort((a, b) => a.order - b.order) };
}

/** Why a card is ignored; the server keeps the same keys (modules/cro/set_aside.py). */
export const IGNORE_REASONS = [
    { key: 'already_done', label: 'Already done' },
    { key: 'not_our_brand', label: 'Not right for our brand' },
    { key: 'not_now', label: 'Not now' },
    { key: 'wrong_info', label: 'Wrong information' },
    { key: 'other', label: 'Other' },
];
export const NOTE_MAX = 500;

/** What is still missing before a card can be ignored; '' when nothing is. */
export const ignoreProblem = (reason, note) => (!reason ? 'Choose a reason first.' : reason === 'other' && !note.trim() ? 'Write a short note first.' : '');

/** The History: the server's lines, and the cards set aside before it kept lines (31 Dec 2026), which have no reason or
 *  note. Newest first, each card once; a card that stands under To do now (`actions`: Claude's) is not history. */
export function historyRows(kept, recs, d, actions) {
    const open = new Set([...(d?.decisions ?? []), ...(actions ?? [])].map((x) => x.key));
    const out = (kept ?? []).filter((r) => !open.has(r.key));
    const seen = new Set(out.map((r) => r.key));
    const add = (x, status, on) => { if (!seen.has(x.key)) { seen.add(x.key); out.push({ key: x.key, title: x.title, status, reason: '', note: '', by: '', on: on || null, back_on: null }); } };
    for (const r of recs ?? []) if (r.status === 'done' || r.status === 'ignored') add(r, r.status, r.status_updated_at?.slice(0, 10));
    for (const x of d?.fixed ?? []) add(x, 'done', x.fixed_on);
    for (const x of d?.ignored ?? []) add(x, 'ignored', x.fixed_on);
    return out.sort((a, b) => String(b.on ?? '').localeCompare(String(a.on ?? '')));
}

const TOP_CARDS = 5;
/** The open checks in three groups, each in the server's order (modules/cro/priority.py): `top` is "Top 5" of Most extra sales;
 *  `smaller` the rest; `ideas` the ones no figure of ours asks for. A check that is part of another card's problem stays away
 *  while that card is open, unless somebody already works on it. */
export function planGroups(recs) {
    const open = (recs ?? []).filter((r) => r.status !== 'done' && r.status !== 'ignored');
    const top = open.filter((r) => r.top).slice(0, TOP_CARDS);
    const keys = new Set(open.map((r) => r.key));
    const rest = open.filter((r) => !top.includes(r) && (!keys.has(r.part_of) || r.task || r.owner || r.status === 'in_progress'));
    return { top, smaller: rest.filter((r) => r.kind !== 'playbook'), ideas: rest.filter((r) => r.kind === 'playbook') };
}
/** The six parts of the website the open checks are sorted into (owner, after the manager's yes; the server says which: priority.py). */
export const PLACES = [
    { key: 'home', label: 'Home page', icon: 'home' }, { key: 'category', label: 'Category pages', icon: 'overview' }, { key: 'product', label: 'Product pages', icon: 'tag' },
    { key: 'checkout', label: 'Cart and checkout', icon: 'cart' }, { key: 'search', label: 'Search', icon: 'search' }, { key: 'store', label: 'Whole store', icon: 'store' },
];
/** Checks about a whole group of shoppers (a device, a source, a way to pay): the same shoppers are in the other problems too. */
const SHARED = new Set(['device_gap', 'source_test', 'payment_method', 'cvr_drop']);
/** Extra sales of a part's problems, no shopper counted twice: the separate problems together, or one shared check when that is more. */
const moneyOf = (rows) => Math.max(rows.filter((r) => !SHARED.has(r.kind)).reduce((a, r) => a + (r.impact ?? 0), 0), ...rows.filter((r) => SHARED.has(r.kind)).map((r) => r.impact ?? 0));
/** One bucket per part: `proven` (enough proof, also the ones in the first five) with their `money`, `smaller`, `ideas`, how many are
 *  `overdue`, and `inside`: the other part whose open card already holds this part's problem (`part_of`). */
export function placeBuckets(recs) {
    const { top, smaller, ideas } = planGroups(recs);
    const shown = new Map([...top, ...smaller].map((r) => [r.key, r]));
    const label = (r) => PLACES.find((p) => p.key === (r?.place ?? 'store')).label;
    const joined = (recs ?? []).filter((r) => !shown.has(r.key) && r.status !== 'done' && r.status !== 'ignored' && shown.has(r.part_of));
    return PLACES.map((p) => {
        const mine = (r) => (r.place ?? 'store') === p.key;
        const proven = [...top, ...smaller.filter((r) => r.top)].filter(mine);
        const inside = joined.filter(mine).map((r) => label(shown.get(r.part_of))).find((l) => l !== p.label) ?? null;
        return { ...p, proven, money: moneyOf(proven), smaller: smaller.filter((r) => mine(r) && !r.top), ideas: ideas.filter(mine),
            overdue: [...top, ...smaller, ...ideas].filter((r) => mine(r) && r.overdue).length, inside };
    });
}
/** Whether the store's own reports were all read. The ads check may be missing (no Meta account set): the notice above names it, the
 *  buckets do not change for it. Its name is the one service.py gives. */
export const storeRead = (skipped) => (skipped ?? []).every((s) => s.startsWith('ads x landing pages'));
/** The filters over Most extra sales: the five first, then each part with its number of proven problems and how many cards are overdue.
 *  An empty part shows no number while a report is not read: a 0 there would say "no problem". */
export const planFilters = (buckets, allRead) => [{ key: 'top', label: 'Top 5' }, ...buckets.map((b) => {
    const n = !b.proven.length && bucketLine(b, allRead) === NOT_READ ? '' : ` ${b.proven.length}`;
    return { key: b.key, label: `${b.label}${n}${b.overdue ? ` · ${b.overdue} overdue` : ''}` };
})];
/** The tabs of the Action plan. To do counts the quick fixes and the proven problems; a tab says no number while a list it counts is not read. */
export function planTabs({ decisions, recs, actions, history }) {
    const todo = decisions && recs ? (decisions.decisions?.length ?? 0) + placeBuckets(recs).reduce((a, b) => a + b.proven.length, 0) : null;
    const tab = (key, label, n) => ({ key, label: n === null || n === undefined ? label : `${label} (${n})` });
    return [tab('todo', 'To do', todo), tab('claude', 'Claude’s ideas', actions?.length), tab('results', 'Results'), tab('history', 'History', history)];
}
const NOT_READ = 'Not all data read';
/** What an empty part says. "Nothing open", not "no problem": a card may be fixed or ignored, or a report not read. */
export function bucketLine(b, allRead) {
    if (b.inside) return `Counted in ${b.inside}`;
    if (b.smaller.length || b.ideas.length) return 'Nothing proven yet';
    return allRead ? 'Nothing open' : NOT_READ;
}
export const PROOF = { strong: 'Strong proof', some: 'Some proof', weak: 'Not sure yet' };

/** "31 Dec · asha · Not now · comes back 30 Jan". */
export const historyLine = (r) => [r.on ? fmtDay(r.on) : '', r.by ? r.by.split('@')[0] : '', r.reason, r.back_on ? `comes back ${fmtDay(r.back_on)}` : ''].filter(Boolean).join(' · ');

/** Who the ready message is for. */
export const copyLabel = (x) => (x.needs_yes ? 'Copy message for the manager' : 'Copy message for the team');

/** The first sentence only: the reason in one line. A sentence end inside an open quote does not count ("Sale is here! Up
 *  to 30% off" is one heading); a quote that never closes gives the whole text, never half a heading. */
export function firstSentence(text) {
    const s = String(text || '').trim();
    for (const m of s.matchAll(/[.!?]["”]?(?=\s+[A-Z]|$)/g)) {
        const part = s.slice(0, m.index + m[0].length);
        const count = (q) => part.split(q).length - 1;
        if (count('"') % 2 === 0 && count('“') === count('”')) return part;
    }
    return s;
}
/** What follows the first sentence, for the fold below it ('' when there is no more). */
export const afterFirst = (text) => String(text || '').trim().slice(firstSentence(text).length).trim();

/* ------------------------------------------------------------------ shopper journey */
/** Where shoppers leave, one entry per step that has a next one: the step's key, how many went no further, and the
 *  words for it (for one, for more). */
const LOSSES = [
    { k: 'v', from: 'sessions', to: 'added_to_cart', one: 'visitor never adds to cart', many: 'visitors never add to cart' },
    { k: 'c', from: 'added_to_cart', to: 'reached_checkout', one: 'cart never reaches checkout', many: 'carts never reach checkout' },
    { k: 'k', from: 'reached_checkout', to: 'completed_checkout', one: 'checkout is never finished', many: 'checkouts are never finished' },
];
/** A count out of `total` as "6 add", "1 adds", "fewer than 1 adds" or "none add"; never a 0 when there were some. */
const perHundred = (n, total, one, many, about = '') => {
    if (!n) return `none ${many}`;
    if (n / total < 0.01) return `fewer than 1 ${one}`;   // before rounding: 0.5% is not "1"
    const share = Math.round((n / total) * 100);
    return `${about}${share} ${share === 1 ? one : many}`;
};
/**
 * The Shopper journey's answer (30 Dec 2026): `left`, how many went no further by step key; `worst`, the
 * step where most people were lost (null when nobody was); and the sentence in two parts, `text` and `loss`. Under 100
 * visits it gives the real counts, since "out of 100" would promise more than the days hold.
 */
export function journeyAnswer(t) {
    const losses = LOSSES.map((l) => ({ ...l, n: Math.max(0, (t[l.from] ?? 0) - (t[l.to] ?? 0)) }));
    const worst = losses.reduce((a, b) => (b.n > a.n ? b : a));
    const carts = t.added_to_cart ?? 0, sales = t.completed_checkout ?? 0;
    return {
        left: Object.fromEntries(losses.map((l) => [l.k, l.n])),
        worst: worst.n ? worst.k : null,
        text: t.sessions < 100
            ? `Out of ${t.sessions} ${t.sessions === 1 ? 'visitor' : 'visitors'}, ${carts} added to cart and ${sales} bought.`
            : `Out of 100 visitors, ${perHundred(carts, t.sessions, 'adds to cart', 'add to cart')} and ${perHundred(sales, t.sessions, 'buys', 'buy', 'about ')}.`,
        loss: worst.n ? `Biggest loss: ${fmtInt(worst.n)} ${worst.n === 1 ? worst.one : worst.many}.` : null,
    };
}

/* CRO > Products (owner, 1 Jan 2027): one thing at a time, in plain words. */
export const PRODUCT_TABS = [{ key: 'todo', label: 'What to do' }, { key: 'money', label: 'Refunds and prices' }, { key: 'together', label: 'Bought together' }, { key: 'all', label: 'All products' }];
/** How many buy, out of 100 views: "1.4 of 100 buy"; "nobody bought" at none; two decimals when one would read 0.0. */
export function buyText(rate) {
    if (rate === null || rate === undefined) return 'no figure yet';
    return rate === 0 ? 'nobody bought' : `${rate.toFixed(rate < 0.05 ? 2 : 1)} of 100 buy`;
}
/** "1.4 of 100 buy. Others: 2.3": a product beside its category. Two decimals when one would show the same number twice or 0.0. */
export function buyBeside(rate, others) {
    if (others === null || others === undefined) return buyText(rate);
    const one = (x) => x.toFixed(1);
    const fine = (others > 0 && others < 0.05) || (rate > 0 && (rate < 0.05 || one(rate) === one(others)));
    return fine ? `${rate ? `${rate.toFixed(2)} of 100 buy` : buyText(rate)}. Others: ${others.toFixed(2)}` : `${buyText(rate)}. Others: ${one(others)}`;
}
/** How much of the range the views under All products cover, when that is not all of it: '' when it is. */
export function viewsNote(views, source) {
    if (source !== 'ga4') return views.state === 'not_configured' || views.state === 'ga4_error' ? 'Views not shown: GA4 could not be read.' : 'Views not shown: GA4 has none for these days.';
    return views.days < views.window_days ? `Views cover ${views.days} of ${views.window_days} days. Orders cover all of them.` : '';
}
/** Product groups need GA4_DAYS days of views (MIN_VIEW_DAYS in modules/cro/products.py): a shorter range can never have them. */
export const GA4_DAYS = 7;
export const tooFewDays = (views) => views.state === 'collecting' && views.window_days < GA4_DAYS;
