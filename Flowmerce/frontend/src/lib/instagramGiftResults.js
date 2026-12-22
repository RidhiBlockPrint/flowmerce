/*
 * Instagram > Gift orders: the totals, the results by creator and Amazon's Attribution report (owner, 22 Dec 2026, "build
 * part 4"; docs/plans/instagram-gift-go-live.md, 2.5 and 2.6): the pure parts of the screens. Every amount comes from the
 * server in US cents (gift_money.py); nothing is added up here.
 */
import { fmtDay, fmtInt } from './format.js';
import { moneyText } from './instagramGifts.js';

export const RESULTS_SQL = 'instagram_gift_results.sql';
export const DEFAULT_PERIOD = 90;
export const BRAND_NAMES = { ridhi: 'Ridhi', cpc: 'Cotton Print Club' };
const RESULTS_SWITCH = 'instagramGiftResults';

export const resultsOn = (me) => !(me?.pagesOff ?? []).includes(RESULTS_SWITCH);
export const usd = (cents) => moneyText(cents, 'USD');
const some = (n, one) => `${fmtInt(n)} ${one}${n === 1 ? '' : 's'}`;

/** The lines under the totals: costs typed by hand, and what could not be added. */
export function totalsNotes(t) {
    const notes = [];
    if (t.typed_rounds) notes.push(`Also ${usd(t.typed_cents)} typed by hand on ${some(t.typed_rounds, 'older round')}, not in the figures above.`);
    if (t.left_out) notes.push(`${some(t.left_out, 'gift')} without a price or fee in US dollars ${t.left_out === 1 ? 'is' : 'are'} not in the money.`);
    return notes;
}

/** What the Sales minus worth column says for one creator: {text, tone, why}. */
export function resultOf(line) {
    if (!line.tracked) return { text: 'Not tracked', tone: 'muted', why: 'No Amazon link and no discount code, so sales cannot be followed.' };
    if (line.result_cents === null) return { text: '—', tone: 'muted', why: 'A cost or the code sales are not known, or your access does not show money.' };
    return { text: usd(line.result_cents), tone: line.result_cents < 0 ? 'neg' : 'pos', why: 'Amazon and code sales, minus what the gifts were worth.' };
}

/** What a brand's figures leave out, in words; '' when nothing. */
export function leftOutText(sum) {
    const parts = [];
    if (sum.untracked) parts.push(`${some(sum.untracked, 'creator')} cannot be followed (gifts worth ${usd(sum.untracked_cents)}, counted as cost)`);
    if (sum.left_out) parts.push(`${some(sum.left_out, 'creator')} left out because a cost or the code sales are not known`);
    return parts.length ? `${parts.join('; ')}.` : '';
}

/** Whether any brand has its percentage, so the estimated profit has something to show. */
export const showsProfit = (percent) => Object.keys(percent ?? {}).length > 0;

/** What stops an upload before it is sent, or ''. The server checks everything again. */
export function uploadProblem({ brand, first, last, file }) {
    if (!brand) return 'Choose the brand.';
    if (!first || !last) return 'Type the first and last day you chose in Amazon.';
    if (last < first) return 'The last day is before the first day.';
    if (!file) return 'Choose the report file.';
    if (file.size > 5 * 1024 * 1024) return 'The file is larger than 5 MB. Choose a shorter period in Amazon.';
    return '';
}

/** What an upload did, in one sentence. */
export function uploadedText(out) {
    const unknown = out.names - out.matched;
    const parts = [`${fmtDay(out.first_day)} to ${fmtDay(out.last_day)} saved: ${some(out.matched, 'gift')} found`];
    if (unknown) parts.push(`${some(unknown, 'name')} without a gift, listed below`);
    if (out.empty) parts.push(`${some(out.empty, 'row')} without figures skipped`);
    if (out.other_currency.length) parts.push(`not added because of another currency: ${out.other_currency.slice(0, 3).join(', ')}`);
    return `${parts.join('; ')}.`;
}

/** The link's own figures so far. */
export function linkSalesText(amazon) {
    if (!amazon) return 'No report has this gift yet.';
    return `${some(amazon.clicks, 'click')} · ${some(amazon.purchases, 'order')} · ${usd(amazon.sales_cents)} on Amazon, up to ${fmtDay(amazon.last_day)}`;
}
