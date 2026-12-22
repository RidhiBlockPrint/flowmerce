/**
 * Ads page helpers: tabs, choices, labels, date ranges, sorting and filtering shared by views/Ads.jsx and
 * components/ads.jsx. The figures themselves come from /api/ads/... (docs/plans/ads-module.md); nothing here works
 * out a business figure. Rates from the API are already percentages (3.6 means 3.6%), ROAS and MER are plain ratios
 * (1.87 means $1.87 of sales per $1 spent) and money is in US dollars.
 */
import { money } from './cro.js';
import { addDays } from './format.js';

/** `only`: the tab belongs to one platform and is hidden while the other is chosen. `range`: it reads a date range.
 * `platforms: false`: the tab shows Meta and Google together, so the platform switch is hidden. */
export const TABS = [
    { key: 'overview', label: 'Overview', range: true },
    // The media buyer's one ranked list a day (owner, 11 Dec 2026; docs/plans/ads-today.md): the last 7 full days, no
    // range bar, Meta and Google cards together.
    { key: 'today', label: 'Today', platforms: false },
    // Set-up mistakes on live Meta ads and new ABO ad sets (team feedback, 12 Dec 2026): no range bar, Meta only.
    { key: 'checks', label: 'Checks', only: 'meta' },
    { key: 'campaigns', label: 'Campaigns', range: true },
    { key: 'creatives', label: 'Creatives', only: 'meta', range: true },
    // Live test ads ready for their product's scaling campaign, with the changes to make (team feedback, 12 Dec 2026:
    // out of Advanced, 8 purchases and ROAS above 1.9).
    { key: 'gap', label: 'ABO → CBO', only: 'meta' },
    // Who buys each product, where they live, winners to remake for a related product (team feedback, 12 Dec 2026):
    // its own 30 settled days, no range bar, Meta only.
    { key: 'audiences', label: 'Audiences', only: 'meta' },
    // Opened now and then: under the sidebar's Advanced group.
    // Why the Meta ads lose money (docs/plans/ads-root-cause.md): its own 7/14/28 settled-day window, not the range bar.
    { key: 'diagnosis', label: 'Diagnosis', only: 'meta', advanced: true },
    { key: 'rules', label: 'Rules', advanced: true },
];
/** Ads > Checks: each check's name on its pill, coloured by how sure it is (fix: clearly wrong; look: a person checks once). */
export const CHECK_KIND = { page: 'Landing page', offer: 'Offer or code', budget: 'Budget', vertical: 'Vertical version',
    mix: 'Video and still', few_ads: 'Ads in ad set', fresh: 'Fresh creative', page_load: 'Page loads',
    claim: 'Claim', rule: 'Rule' };
// The word before where an ad set's problem sits (Ads > Checks); a campaign's or product line's "where" names itself.
export const CHECK_LEVEL = { ad_set: 'Ad set · ', campaign: '', line: '' };
export const CHECK_TONE = { fix: 'crit', look: 'warn' };
export const tabsFor = (platform) => TABS.filter((t) => !t.only || platform === 'all' || t.only === platform);

/** One brand at a time: two brands' ad accounts are never added together. `tz` is the Meta account's time zone. */
export const BRANDS = [
    { key: 'ridhi', label: 'Ridhi', tz: 'Asia/Kolkata' },
    { key: 'cpc', label: 'CPC', tz: 'America/Chicago' },
];
export const PLATFORMS = [
    { key: 'all', label: 'All' },
    { key: 'meta', label: 'Meta' },
    { key: 'google', label: 'Google' },
];
export const PLATFORM_LABEL = { meta: 'Meta', google: 'Google' };

/** The platform the page shows: a tab that belongs to one platform always shows that platform. */
export function platformFor(tabKey, chosen) {
    const only = TABS.find((t) => t.key === tabKey)?.only;
    const picked = PLATFORMS.some((p) => p.key === chosen) ? chosen : 'all';
    return only && picked !== 'all' && picked !== only ? only : picked;
}

export const CAMPAIGN_TYPES = [
    { key: 'cbo', label: 'CBO', platform: 'meta' },
    { key: 'abo', label: 'ABO', platform: 'meta' },
    { key: 'catalog', label: 'Catalog', platform: 'meta' },
    { key: 'retargeting', label: 'Retargeting', platform: 'meta' },
    { key: 'pmax', label: 'Performance Max', platform: 'google' },
    { key: 'search', label: 'Search', platform: 'google' },
    { key: 'display', label: 'Display', platform: 'google' },
    { key: 'shopping', label: 'Shopping', platform: 'google' },
];

export const AD_STATUS = {
    ACTIVE: { label: 'Active', tone: 'ok' },
    PAUSED: { label: 'Paused', tone: 'neutral' },
    ADSET_PAUSED: { label: 'Ad set paused', tone: 'neutral' },
    REMOVED: { label: 'Removed', tone: 'neutral' },
    // Meta ads (and their ad sets / campaigns) that Meta's lists no longer show; their days still count.
    ARCHIVED: { label: 'Archived or deleted', tone: 'neutral' },
};

/** The rule set's answer for one ad (Rules tab), in the order the chips are shown. */
export const VERDICTS = {
    scale: { label: 'Scale', tone: 'ok', help: 'Proven and still strong: raise its budget.' },
    graduate: { label: 'Graduate', tone: 'ok', help: 'A test ad that passed: move it into the scaling campaign.' },
    hold: { label: 'Hold', tone: 'neutral', help: 'Doing its job: leave it alone.' },
    iterate: { label: 'Iterate', tone: 'warn', help: 'Between stop and scale: make a new version that fixes its weakest step.' },
    stop: { label: 'Stop', tone: 'crit', help: 'Failed its test or fell below the stop line.' },
    continue: { label: 'Continue test', tone: 'info', help: 'Has a purchase but has not spent enough to judge.' },
    testing: { label: 'In test', tone: 'neutral', help: 'Still below the test spend.' },
};
export const VERDICT_ORDER = ['scale', 'graduate', 'hold', 'iterate', 'stop', 'continue', 'testing'];

export const GAP_VERDICTS = {
    add: { label: 'Add to CBO', tone: 'ok' },
    watch: { label: 'Watch', tone: 'info' },
    already: { label: 'Already in', tone: 'neutral' },
    stop: { label: 'Stop', tone: 'crit' },
    early: { label: 'Too early', tone: 'neutral' },
};

/* Ads > Today (owner, 11 Dec 2026; docs/plans/ads-today.md). The kinds' names come from the server (/api/ads/today
 * `groups`); only their colour is chosen here. */
export const TODAY_TONES = {
    stop: 'crit', offer: 'crit', setup: 'crit', budget: 'warn', idle: 'warn', stalled: 'warn', diagnosis: 'warn', result: 'ok', refresh: 'ok', test: 'info',
    grow: 'info', google: 'info', iterate: 'accent',
};
/** Today's cards shown at a time (owner, 2 Dec 2026: lists show 15 rows). */
export const TODAY_PAGE = 15;
/** The Done button names where the change is made: a Diagnosis card is fixed on the site or in the shop, not in an
 * ad account. */
export const todayDoneLabel = (card) => (card.group === 'diagnosis' ? 'Done' : card.platform === 'google' ? 'Done in Google Ads' : 'Done in Ads Manager');
/** The store line's word against the break-even (the server's `state`); none with no ad spend. The brand makes money
 * only above it (owner, 11 Dec 2026), so exactly at it is a warning, not good news. */
export const BREAK_EVEN_WORD = {
    above: { tone: 'ok', word: 'above break-even' },
    at: { tone: 'warn', word: 'at break-even' },
    below: { tone: 'crit', word: 'below break-even' },
};
export const breakEvenWord = (state) => BREAK_EVEN_WORD[state] ?? { tone: 'neutral', word: 'no ad spend in these days' };
/** How a saved mark reads in Today's history (a snooze is saved as skipped with a day). */
export const TODAY_HISTORY = { done: 'Done', skipped: 'Dismissed', open: 'Reopened' };
/** The day "Look again" offers first: three days after the ad account's today. */
export const lookAgainDefault = (today) => addDays(today, 3);
/** The earliest look-again day among waiting ads or snoozed cards (YYYY-MM-DD), or null when none has one. */
export const nextLook = (items) => items.map((x) => x.look_again).filter(Boolean).sort()[0] ?? null;
/** The folded line under Today's list: how many ads and tests wait for more data, and the first day one is due. */
export function waitingLine(count, items, fmt) {
    if (!count)
        return 'Nothing is waiting for more data.';
    const next = nextLook(items);
    return `${count} waiting for more data${next ? ` · next look ${fmt(next)}` : ''}`;
}
/**
 * "Write all empty texts" (Creative's version briefs): Claude writes one row at a time, in order, so a page shows its
 * progress and an allowance that runs out stops the rest. `writeOne(id)` writes one row (it throws to stop);
 * `onStep(done, total)` reports progress. Resolves to the number written; rows written before a failure stay.
 */
export async function writeEach(ids, writeOne, onStep = () => {}) {
    let done = 0;
    for (const id of ids) {
        onStep(done, ids.length);
        await writeOne(id);
        done += 1;
    }
    onStep(done, ids.length);
    return done;
}

/** The scaling gate and the day colours: a label, the theme colour to draw it with, the ink for text in it, and its
 *  pale background. */
export const GATE = {
    green: { label: 'Green', word: 'Room to scale', color: 'var(--theme-good-strong)', ink: 'var(--ok)', soft: 'var(--ok-soft)' },
    amber: { label: 'Amber', word: 'Hold', color: 'var(--theme-usual-strong)', ink: 'var(--warn)', soft: 'var(--warn-soft)' },
    red: { label: 'Red', word: 'Cut back', color: 'var(--theme-low-strong)', ink: 'var(--crit)', soft: 'var(--crit-soft)' },
    unknown: { label: 'No call', word: 'No call yet', color: 'var(--faint)', ink: 'var(--muted)', soft: 'var(--surface-3)' },
};

/** Every setting on the Rules tab, grouped as it is shown. `only` hides a field unless the Meta account is in that currency. */
export const RULE_GROUPS = [
    { title: 'Money and goals', fields: [
        { key: 'fx_rate', label: 'Rupees for one US dollar', unit: 'Rs', only: 'INR', hint: 'Meta is billed in rupees; its figures are shown in dollars at this rate. The rate is saved with the day it was set.' },
        { key: 'goal_daily_sales', label: 'Daily store sales goal', unit: '$' },
        { key: 'bulk_order_min', label: 'Bulk order: leave out orders above', unit: '$', hint: 'Left out of the "excl. bulk" figures and of the scaling gate.' },
    ] },
    { title: 'Targets', fields: [
        { key: 'target_roas', label: 'Meta ROAS target' },
        { key: 'target_mer', label: 'MER target' },
        { key: 'mer_floor', label: 'MER floor while scaling' },
        { key: 'break_even_mer', label: 'Break-even MER', hint: 'Store sales per $1 of all ad spend (bulk orders left out) at which the brand breaks even. Ads > Today measures the last 7 days against it.' },
    ] },
    { title: 'Scaling gate (MER without bulk orders)', fields: [
        { key: 'gate_green_3d', label: 'Green: 3-day MER at least' },
        { key: 'gate_green_7d', label: 'Green: 7-day MER at least' },
        { key: 'gate_red', label: 'Red: MER below' },
    ] },
    { title: 'CBO budgets', fields: [
        { key: 'budget_up_7d', label: 'Raise: 7-day ROAS at least' },
        { key: 'budget_up_3d', label: 'Raise: 3-day ROAS at least' },
        { key: 'budget_down_7d', label: 'Lower: 7-day ROAS below' },
        { key: 'budget_down_3d', label: 'Lower: 3-day ROAS below' },
        { key: 'budget_step_pct', label: 'Budget step', unit: '%' },
        { key: 'cbo_min_ads', label: 'Fewest delivering ads in a CBO' },
        { key: 'cbo_max_ads', label: 'Most delivering ads in a CBO', hint: 'ABO → CBO names the weakest ads to pause above this.' },
    ] },
    { title: 'ABO → CBO', fields: [
        { key: 'move_cbo_purchases', label: 'Move: lifetime purchases at least', hint: 'Only ads still running in testing.' },
        { key: 'move_cbo_roas', label: 'Move: lifetime ROAS above' },
    ] },
    { title: 'Set-up checks', fields: [
        { key: 'scale_set_min_ads', label: 'Fewest live ads in a scaling ad set', hint: 'The team\'s rule; Meta sets none.' },
        { key: 'fresh_ad_days', label: 'New ad for each product line at least every', unit: 'days' },
        { key: 'page_load_min_clicks', label: 'Page loads: judge an ad from this many clicks', hint: 'In 7 days.' },
        { key: 'page_load_min_pct', label: 'Page loads: look at an ad under this % reaching the page', unit: '%', hint: 'A rule of thumb, not Meta\'s.' },
    ] },
    { title: 'Audiences', fields: [
        { key: 'segment_spend_x', label: 'Judge a segment from this × cost per purchase', hint: 'Of its product line, over 30 days.' },
        { key: 'segment_weak_pct', label: 'Flag ROAS under this % of the line', unit: '%' },
    ] },
    { title: 'Creative tests and proven ads', fields: [
        { key: 'test_spend', label: 'Test spend', unit: '$', hint: 'No purchase at this spend: stop.' },
        { key: 'proven_spend', label: 'Proven at lifetime spend', unit: '$' },
        { key: 'stop_roas', label: 'Stop: ROAS below' },
        { key: 'scale_roas', label: 'Scale or proven: ROAS at least' },
        { key: 'scale_3d_roas', label: 'Scale: 3-day ROAS at least' },
        { key: 'scale_min_purchases', label: 'Scale: 7-day purchases at least' },
        { key: 'graduate_min_purchases', label: 'Proven test ad: lifetime purchases at least', hint: 'For Creatives and test results; ABO → CBO has its own.' },
    ] },
    { title: "Judging a test: the media buyer's rule", fields: [
        { key: 'win_roas', label: 'Win: ROAS at least', hint: "Used while the media buyer's rule is switched on (ADS_SHEET_TEST_RULE)." },
        { key: 'extend_roas', label: 'More days: ROAS at least', hint: 'Below this the ad is turned off.' },
        { key: 'extend_days', label: 'More days to give' },
    ] },
    { title: 'Copy tests', fields: [
        { key: 'copy_winner_purchases', label: 'Winner: lifetime purchases at least', hint: "Flowmerce's starting value; the sheet named 6 winners without a number." },
        { key: 'copy_test_days', label: 'Judge after days' },
        { key: 'copy_min_purchases', label: 'Winning text: purchases at least' },
    ] },
    { title: 'Audience tests', fields: [
        { key: 'audience_min_purchases', label: 'Winner: lifetime purchases at least' },
        { key: 'audience_min_roas', label: 'Winner: lifetime ROAS at least' },
        { key: 'audience_daily_budget', label: 'Daily budget per copy', unit: '$' },
        { key: 'audience_test_days', label: 'Judge after days' },
        { key: 'audience_win_pct', label: 'TEST wins: ROAS higher by at least', unit: '%' },
        { key: 'audience_test_purchases', label: 'TEST wins: purchases at least' },
        { key: 'audience_max_running', label: 'Tests running at once, at most' },
    ] },
    { title: 'Live offer', fields: [
        { key: 'max_offer_pct', label: 'Highest live discount', unit: '%', hint: 'A live ad offering more gets an Old sale text card on Today. 0 turns this off.' },
    ] },
];

/* ------------------------------------------------------------------ formatting */
/** Whole dollars by default: $1,235. */
export const usd = (v, digits = 0) => money(v, 'USD', digits);
/** A ROAS or MER ratio: 1.87 (a dash when there was no spend). */
export const x2 = (v) => (v === null || v === undefined || Number.isNaN(v) ? '—' : Number(v).toFixed(2));
/** A rate that is already in percent units: 3.6 -> "3.6%". */
export const pct1 = (v) => (v === null || v === undefined || Number.isNaN(v) ? '—' : `${Number(v).toFixed(1)}%`);
/** How a ratio compares with its target: 'ok' at or above it, 'warn' within 30% below, 'crit' further below. */
export function ratioTone(value, target) {
    if (value === null || value === undefined || !target) return '';
    return value >= target ? 'ok' : value >= target * 0.7 ? 'warn' : 'crit';
}
/**
 * The Campaigns table's column sets (team feedback, 12 Dec 2026: more figures per campaign and ad set to judge its
 * health). Campaign, Spend and ROAS always show; each set adds its columns. `good: 'down'` marks a cost, where a
 * rise is bad; `hide` hides a column on a phone. The names are Ads Manager's (owner, 19 Dec 2026), so the team reads the
 * same words in both; `google` is the name used as soon as a Google campaign is on screen (columnName): Google's figure
 * is plain clicks, so "Outbound" over it would be wrong.
 */
export const CAMPAIGN_COLUMN_SETS = [{ key: 'money', label: 'Money' }, { key: 'delivery', label: 'Delivery' }, { key: 'funnel', label: 'Funnel' }];
export const CAMPAIGN_COLUMNS = {
    money: [
        { key: 'value', label: 'Sales', format: 'usd', title: 'Purchase value Meta or Google reports' },
        { key: 'purchases', label: 'Purchases', format: 'int' },
        { key: 'cpa', label: 'Cost per purchase', format: 'usd2', good: 'down', title: 'Amount spent ÷ purchases' },
        { key: 'aov', label: 'Avg order', format: 'usd', title: 'Sales ÷ purchases', hide: true },
        { key: 'roas_3d', label: '3-day ROAS', format: 'x2', title: 'ROAS of the last 3 days', hide: true, noChange: true },
    ],
    delivery: [
        { key: 'impressions', label: 'Impressions', format: 'int' },
        { key: 'cpm', label: 'CPM', format: 'usd2', good: 'down', title: 'Cost per 1,000 impressions' },
        { key: 'clicks', label: 'Outbound clicks', google: 'Clicks', format: 'int', title: 'Outbound clicks: people who left Meta for the site (Google: clicks)' },
        { key: 'ctr', label: 'Outbound CTR', google: 'CTR', format: 'pct', title: 'Outbound clicks ÷ impressions (Google: clicks ÷ impressions)' },
        { key: 'cpc', label: 'Cost per outbound click', google: 'CPC', format: 'usd2', good: 'down', title: 'Amount spent ÷ outbound clicks (Google: ÷ clicks)' },
        { key: 'hook_rate', label: 'Hook', format: 'pct', title: 'Video ads only: 3-second views ÷ impressions', hide: true },
    ],
    funnel: [
        { key: 'lpv', label: 'Landing page views', format: 'int', title: 'Meta only' },
        { key: 'atc', label: 'Adds to cart', format: 'int' },
        { key: 'atc_rate', label: 'Page → cart', format: 'pct', title: 'Adds to cart ÷ landing page views' },
        { key: 'ic', label: 'Checkouts initiated', format: 'int', hide: true },
        { key: 'ic_rate', label: 'Cart → checkout', format: 'pct', title: 'Checkouts initiated ÷ adds to cart', hide: true },
        { key: 'checkout_buy_rate', label: 'Checkout → buy', format: 'pct', title: 'Purchases ÷ checkouts initiated', hide: true },
        { key: 'cost_per_atc', label: 'Cost/cart', format: 'usd2', good: 'down', title: 'Amount spent ÷ adds to cart' },
    ],
};

/** A column's heading: Ads Manager's name, or the one that is true for both when a Google campaign is shown. */
export const columnName = (col, anyGoogle) => (anyGoogle && col.google) || col.label;

/** The settings a Rules draft really changes: only fields the person typed in, compared with the rules as last read. */
export function ruleChanges(saved, draft, defaults) {
    return Object.fromEntries(Object.entries(draft ?? {})
        .filter(([k, v]) => k in defaults && Number(v) !== saved[k])
        .map(([k, v]) => [k, Number(v)]));
}

/** Whether a headline figure's change leaves out today, still running (owner, 18 Dec 2026): it then compares the days
 *  before today with as many days of the comparison, so the tile names both figures. */
export const withoutToday = (b) => b.compared_value !== null && b.compared_value !== undefined && b.compared_value !== b.value;

/** Audiences (owner, 18 Dec 2026): a group with fewer sales than this can look good or bad by luck. */
export const FEW_SALES = 5;

/** Whether a group's Meta ROAS rests on so few sales that it could be luck (some sales, under FEW_SALES). */
export const fewSales = (purchases) => purchases > 0 && purchases < FEW_SALES;

/** Rules that may be saved as 0: it switches their check off. */
export const ZERO_ALLOWED = new Set(['max_offer_pct']);

/** A Rules save error with the setting's name as the page shows it ("gate_red must be…" → "'Red: MER below' must be…"). */
export function ruleError(err) {
    const m = /^([a-z0-9_]+) must be/.exec(err?.message ?? '');
    const field = m && RULE_GROUPS.flatMap((g) => g.fields).find((f) => f.key === m[1]);
    if (!field) return err;
    const out = new Error(err.message.replace(m[1], `'${field.label}'`));
    return Object.assign(out, { status: err.status, code: err.code });
}

/**
 * The Campaigns headline for the campaigns on screen (the filters apply): total spend, and each platform's own ROAS
 * and purchases, never added together, since Meta and Google can claim the same order; `below` counts the Meta
 * campaigns (brand search left out) under the Meta ROAS target, the only target there is (tester review, 18 Dec 2026).
 */
export function campaignStrip(campaigns, target) {
    const spent = campaigns.filter((c) => c.spend > 0);
    const platforms = ['meta', 'google'].map((platform) => {
        const mine = spent.filter((c) => c.platform === platform);
        const spend = mine.reduce((t, c) => t + c.spend, 0);
        const value = mine.reduce((t, c) => t + (c.roas ?? 0) * c.spend, 0);
        return { platform, count: mine.length, spend, roas: spend ? value / spend : null,
            purchases: mine.reduce((t, c) => t + (c.purchases ?? 0), 0) };
    }).filter((p) => p.count);
    const meta = spent.filter((c) => c.platform === 'meta' && !c.is_brand);
    return { spend: spent.reduce((t, c) => t + c.spend, 0), platforms, hasMeta: meta.length > 0,
        below: meta.filter((c) => c.roas !== null && c.roas < target).length };
}

/** Hours after which an account's last read counts as old: live reads Meta and Google every hour, so three missed
 * rounds are worth saying (tester review, 18 Dec 2026). */
export const READ_LATE_HOURS = 3;

/**
 * What to tell a person about an account's last read, or null when it is fresh and worked: the figures on every Ads
 * page come from the saved reads, so a failed or stalled read would otherwise look like today's numbers.
 * `account` is one entry of /ads/settings `accounts`; `now` is passed in so the rule is testable.
 */
export function readProblem(account, now) {
    if (!account) return null;
    const name = PLATFORM_LABEL[account.platform] ?? account.platform;
    const at = account.last_read_at ? new Date(account.last_read_at) : null;
    const hours = at ? (now - at) / 3600000 : null;
    if (account.status === 'failed')
        return { tone: 'crit', title: `The last ${name} read did not finish`,
            text: `${account.last_error || 'No reason was given.'} The figures are from the last read that worked; ask whoever looks after the ad accounts to check it.`, at };
    if (hours === null)
        return { tone: 'warn', title: `${name} has not been read yet`, text: 'These pages fill after the first hourly read.', at };
    if (hours >= READ_LATE_HOURS)
        return { tone: 'warn', title: `${name} figures are ${Math.floor(hours)} hours old`,
            text: 'The hourly read has not run since then, so the newest day may be missing spend or sales.', at };
    return null;
}

/** A change in percent between two values, or null when it cannot be worked out. */
export const changeOf = (cur, prev) => (cur === null || cur === undefined || !prev ? null : Math.round((cur / prev - 1) * 1000) / 10);

/** What the page says for an API error it can explain, or null for the generic error box. */
export function explainAdsError(err) {
    if (err?.status === 404 && err?.code !== 'not_found')
        return { title: 'Ads is not connected yet', tone: 'info', text: 'These screens are ready, but the live Meta and Google data is the next build step. The preview copy shows them with sample numbers.' };
    if (err?.code === 'not_configured')
        return { title: 'Ads is not connected yet', tone: 'warn', text: 'The ad account keys or the Ads tables are not set up on the server.' };
    if (err?.code === 'token_expired')
        return { title: 'The ad account sign-in has expired', tone: 'crit', text: err.message };
    // A brand without a Google Ads account (or not read yet) is not an error: say why, calmly.
    if (err?.code === 'google_not_connected')
        return { title: 'Google Ads is not connected for this brand', tone: 'info', text: err.message };
    return null;
}

/* ------------------------------------------------------------------ date ranges
 * The same date picker and comparison menu as the CRO page (components/croDates.jsx, keys from lib/cro.js): Today,
 * Yesterday, Last N days / weeks / months, Period to date, Black Friday Cyber Monday, Quarters or a custom range,
 * compared with the previous period, the previous year (same dates or same weekdays), a custom period or nothing.
 * A range lives in the address (?r=last-7-days, or ?r=custom&from=...&to=...) with ?cmp= and ?cfrom=, so a link
 * opens the same view. The default is the last 7 complete days against the 7 before. */
export const DEFAULT_RANGE = 'last-7-days';

/* ------------------------------------------------------------------ tables: sorting and filtering */
const valueAt = (row, key) => key.split('.').reduce((o, k) => (o === null || o === undefined ? o : o[k]), row);

/** Rows sorted by a column (`key` may be nested: 'lifetime.roas'). Empty values always go last. */
export function sortRows(rows, key, dir = 'desc') {
    const sign = dir === 'asc' ? 1 : -1;
    return [...rows].sort((a, b) => {
        const x = valueAt(a, key), y = valueAt(b, key);
        const xe = x === null || x === undefined, ye = y === null || y === undefined;
        if (xe || ye) return xe === ye ? 0 : xe ? 1 : -1;
        return (typeof x === 'string' ? x.localeCompare(y) : x - y) * sign;
    });
}

const has = (q, ...fields) => !q || fields.some((f) => String(f ?? '').toLowerCase().includes(q));

/**
 * The ads a set of filters leaves. `f`: { q, verdict, campaign, line, format, status, minSpend, view } where view is
 * 'all', 'new' (launched in the last 7 days), 'tests' (still in or just out of its test) or 'winners' (the bench).
 */
export function filterAds(ads, f = {}, winners = []) {
    const q = (f.q ?? '').trim().toLowerCase();
    const min = Number(f.minSpend) || 0;
    const bench = new Set(winners);
    return (ads ?? []).filter((a) => has(q, a.name, a.code, a.id, a.campaign, a.ad_set)
        && (!f.verdict || a.verdict === f.verdict)
        && (!f.campaign || a.campaign_id === f.campaign)
        && (!f.line || a.product_line === f.line)
        && (!f.format || a.format === f.format)
        && (!f.status || (f.status === 'active' ? a.status === 'ACTIVE' : a.status !== 'ACTIVE'))
        && a.spend >= min
        && (f.view === 'new' ? a.is_new : f.view === 'tests' ? ['testing', 'continue'].includes(a.verdict) || (a.verdict === 'stop' && a.lifetime.purchases === 0) : f.view === 'winners' ? bench.has(a.id) : true));
}

/** The campaigns a set of filters leaves. `f`: { q, type, line, status }. */
export function filterCampaigns(campaigns, f = {}) {
    const q = (f.q ?? '').trim().toLowerCase();
    return (campaigns ?? []).filter((c) => has(q, c.name, c.id)
        && (!f.type || c.type === f.type)
        && (!f.line || c.product_line === f.line)
        && (!f.status || (f.status === 'active' ? c.status === 'ACTIVE' : c.status !== 'ACTIVE')));
}

/**
 * How much of the chosen days the stored ad figures cover (Home, 8 Dec 2026). `ads.data_from` is the first day the Ads
 * answer has figures for; before it there is no ad data, which is not the same as no spend, so Home must not show $0.
 * Answers { state: 'all' | 'part' | 'none', from } where 'none' means every chosen day is before `from`.
 */
export function adsCoverage(ads) {
    const from = ads?.data_from ?? null;
    if (!from || !ads?.to || ads.from >= from) return { state: 'all', from };
    return { state: ads.to < from ? 'none' : 'part', from };
}
