/**
 * Instagram > Creators and Collaborations (owner, 17 Dec 2026; docs/plans/instagram-creators.md): the plain helpers
 * behind the two pages, kept out of the JSX so node tests can check them. The rules (score, gates, red flags, reminder
 * dates, code windows) are the server's (backend modules/instagram/vetting.py and collabs.py); these only shape what
 * it sends for the screen, and mirror the one gate rule so the decision list can follow the gates while typing.
 */
import { money } from './cro.js';

export const DECISION_LABEL = { found: 'Found', proceed: 'Proceed', conditional: 'Conditional', drop: 'Drop' };
export const DECISION_TONE = { found: 'neutral', proceed: 'ok', conditional: 'warn', drop: 'crit' };
export const GATE_STATE_LABEL = { pass: 'Pass', fail: 'Fail', unknown: 'Not known' };
export const GROUP_LABEL = { reaching: 'Reaching out', agreed: 'Agreed', gifted: 'Gifted', posted: 'Posted', closed: 'Closed' };
export const CLOSE_LABEL = { repeat: 'Repeat partner', one_off: 'One-off', do_not_work: 'Do not work with' };
export const TEMPLATE_LABEL = {
    first_message: 'First message', follow_up: 'Follow-up', agreement: 'Agreement', brief: 'Brief', arrival_check: 'Arrival check',
};
export const BRAND_NAME = { ridhi: 'Ridhi Block Print', cpc: 'Cotton Print Club' };
export const PERIODS = [30, 90, 365];

/** The decisions the four gates allow (the server's rule, vetting.allowed_decisions): a failed gate allows found or
 * drop; a gate not known yet (or not marked) allows conditional at most; four passes allow all. */
export function allowedDecisions(gates, gateKeys) {
    const states = gateKeys.map((k) => gates?.[k] ?? 'unknown');
    if (states.includes('fail')) return ['found', 'drop'];
    if (states.includes('unknown')) return ['found', 'conditional', 'drop'];
    return ['found', 'proceed', 'conditional', 'drop'];
}

/** A rate as a percent with one decimal, or "—" when there is none (no followers yet). */
export function rateText(rate) {
    return rate === null || rate === undefined ? '—' : `${(rate * 100).toFixed(1)}%`;
}

/** The score as "72 / 100", or "Not rated" before any criterion is rated. */
export function scoreText(score) {
    return score === null || score === undefined ? 'Not rated' : `${score} / 100`;
}

/** Money by currency, never added across currencies: "$81.50 · ₹500.00"; "—" for none; no currency, a plain amount. */
export function moneyText(byCurrency) {
    return moneyLines(byCurrency).join(' · ');
}

/** The same figures as moneyText, one entry per currency (["—"] when there is none), for a tile that puts each on its
 * own line. */
export function moneyLines(byCurrency) {
    const parts = Object.entries(byCurrency ?? {}).filter(([, cents]) => cents).map(([cur, cents]) => money(cents / 100, cur));
    return parts.length ? parts : ['—'];
}

/** Gift cost per post received, counting only rounds with a cost typed; "—" with no costed post. Costs are typed in
 * the shop's own currency, which the page knows only from that brand's code sales: with exactly one currency there
 * it is shown ("$24.50"), otherwise the plain amount ("24.50"), never a guessed currency. */
export function costPerPost(figures) {
    if (!figures?.costed_posts || figures.cost_cents === null) return '—'; // no cost, or this person may not see money
    const amount = figures.cost_cents / figures.costed_posts / 100;
    const currencies = Object.keys(figures.net ?? {}).filter(Boolean);
    return currencies.length === 1 ? money(amount, currencies[0]) : amount.toFixed(2);
}

/** The share of gifts that became posts (the plan: about half is usual), "50% of gifts"; nothing before a gift. */
export function postShareText(figures) {
    if (!figures?.gifts) return '';
    return `${Math.round((figures.posts / figures.gifts) * 100)}% of gifts`;
}

/** A typed cost back in the form's words: 2450 cents → "24.50". */
export function centsToAmount(cents) {
    return cents === null || cents === undefined ? '' : (cents / 100).toFixed(2);
}

/** A message template filled in as plain text: {name}, {product}, {brand} and {handle} replaced when known; the
 * rest ({post you liked}) left for the person to write. Never HTML. */
export function fillIn(template, { name = '', handle = '', product = '', brand = '' } = {}) {
    const values = { name: name || (handle ? `@${handle}` : ''), handle: handle ? `@${handle}` : '', product, brand: BRAND_NAME[brand] ?? '' };
    return String(template ?? '').replace(/\{(name|handle|product|brand)\}/g, (all, key) => values[key] || all);
}

/** The prints of a round as words for a message: "Indigo Paisley Quilt and Sage Runner". */
export function printsText(products) {
    const titles = (products ?? []).map((p) => p.title).filter(Boolean);
    if (titles.length < 2) return titles[0] ?? '';
    return `${titles.slice(0, -1).join(', ')} and ${titles[titles.length - 1]}`;
}

/** Each stage of a round, in order, as the stage list shows it: { key, label, on, skipped }. */
export function stageRows(stages, stageList) {
    return (stageList ?? []).map(({ key, label }) => {
        const mark = stages?.[key];
        return { key, label, on: mark?.on ?? '', skipped: !!mark?.skipped };
    });
}

/** What puts back a press of the next button: the dates and fields it changed, as they were (closing also dates
 * Closed). */
export function undoOf(round, saves) {
    const { stages = {}, ...fields } = saves;
    const dated = [...Object.keys(stages), ...('close_outcome' in fields ? ['closed'] : [])];
    return {
        ...Object.fromEntries(Object.keys(fields).map((k) => [k, round[k] ?? ''])),
        stages: Object.fromEntries(dated.map((k) => [k, round.stages?.[k] ?? null])),
    };
}

/** The label of the round's current stage. */
export function stageLabel(stage, stageList) {
    return stageList?.find((s) => s.key === stage)?.label ?? stage;
}

/** A creator as the list and the rounds name them: "@handle", or "Removed creator" once forgotten. */
export function handleText(handle) {
    return handle ? `@${handle}` : 'Removed creator';
}

/** The fields of a form that differ from the stored record (what a save sends). */
export function changedOnly(before, after) {
    const out = {};
    for (const k of Object.keys(after)) if (JSON.stringify(before?.[k] ?? null) !== JSON.stringify(after[k] ?? null)) out[k] = after[k];
    return out;
}

/** One history line of a creator or round in words. */
export function creatorHistoryText(h) {
    const c = h.change ?? {};
    if (c.forgotten) return 'Forgotten';
    if (c.created === true) return 'Added';
    if (typeof c.created === 'number') return `Gift round ${c.created} started`;
    if (c.reshare) return 'Reshare planned in the calendar';
    if (c.address_link) return c.address_link === 'received' ? 'Delivery address received from the creator' : 'Private address link made';
    if (c.amazon_link) return `Amazon link of ${c.gift_order} ${c.amazon_link}`;
    if ('gift_cost_same' in c) return c.gift_cost_same ? 'Typed gift cost is the same gift as the order' : 'Typed gift cost is another gift than the order';
    if (c.gift_order && c.arrived) return `Gift order ${c.gift_order} delivered by Amazon: arrival date filled in`;
    if (c.gift_order && c.sent) return `Gift order ${c.gift_order} sent to Amazon`;
    if (c.gift_order && c.live) return `Gift order ${c.gift_order} cancelled`;
    if (c.gift_order) return `Test gift order ${c.gift_order} ${c.cancelled ? 'cancelled' : 'made, not sent'}`;
    if (c.saved) return `Lists saved: ${c.saved.join(', ').replace(/_/g, ' ')}`;
    if (c.do_not_work === true) return 'Marked Do not work with';
    if (Array.isArray(c.stages)) return `Stages: ${c.stages.join(', ').replace(/_/g, ' ')}`;
    const fields = Object.keys(c).map((k) => FIELD_WORDS[k] ?? k.replace(/_/g, ' '));
    return fields.length ? `Changed ${fields.join(', ')}` : 'Changed';
}

const FIELD_WORDS = { contact_email: 'contact email', gift_cost_cents: 'gift cost', red_flag_ticks: 'red flags', niche_tags: 'niches',
    numbers_read_at: 'numbers date', posted_url: 'post link', ad_code_received: 'partnership-ad code' };

/** Weights as typed numbers, and their total (must be 100 to save). */
export function weightsTotal(weights) {
    return Object.values(weights ?? {}).reduce((n, w) => n + (Number(w) || 0), 0);
}
