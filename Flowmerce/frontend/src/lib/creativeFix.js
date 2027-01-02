/* Creative > "Fix this ad": the words of a verdict and the results to choose from (owner, 31 Dec 2026; CREATIVE_FIX_ADS;
 * docs/plans/creative-next-ads.md, section 5). The server decides the verdict (backend creative/diagnosis.py); this file
 * only says it. NO MONEY: makers read these lines on To make. No packages, so the tests run it as it is. */

const WORTH_FIXING = ['bring_back', 'fix_opening', 'fix_later', 'fix_click'];
const NO_VERSION = ['not_the_ad', 'stop'];
const PART = { p1: 'the opening', p2: 'the second quarter', p3: 'the middle', p4: 'the ending', click: 'the click' };
const MATCH = { product: 'a winner for this product', product_type: 'a winner for the same type of product', category: 'a winner in the same category', other: 'the nearest winner; it sells something else' };
const CHANGE = { hook_first_shot: 'a new opening shot', hook_text: 'a new first line on screen', hook_voiceover: 'a new first spoken line', scene_change: 'an earlier scene change', short_cut: 'a shorter cut',
    headline: 'a new headline', lifestyle: 'the product in a lived-in room', carousel: 'a carousel' };
const TAG = { visual_style: 'Look', hook_type: 'Hook', offer: 'Offer' };

export const worthFixing = (fix) => WORTH_FIXING.includes(fix?.verdict);
/** Whether "Make a new version" stays on the card: not where a new version cannot help, or nothing is wrong. */
export const offersVersion = (c) => !c.fix || !(NO_VERSION.includes(c.fix.verdict) || (c.fix.verdict === 'keep' && c.verdict !== 'winner'));

/** The share at the weak point: whole for viewers; clicks are few in a hundred, so with one decimal. */
const share = (point, v) => (point === 'click' ? `${v.toFixed(1)}%` : `${Math.round(v)}%`);
const does = (point) => (point === 'click' ? 'of the people shown it click' : 'stay through it');

/** What the ad is lacking, its figure beside the usual; empty when it is only worn out. */
export function lackingLine({ point, lacking }) {
    return lacking ? `${share(point, lacking.share)} ${does(point)}; ${share(point, lacking.usual)} is usual here.` : '';
}

/** What to do about an ad, as [heading, sentence, tone]. */
export function verdictWords(fix, { verdict, marketplace, running } = {}) {
    switch (fix.verdict) {
        case 'keep': return verdict === 'winner' ? [running === false ? 'Nothing to fix' : 'Keep it running', '', 'ok'] : ['Keep', 'Doing its job; nothing to fix.', 'ok'];
        case 'bring_back': return ['Bring it back', 'Sold well before; worn out. Make the same ad again with one thing changed.', 'warn'];
        case 'not_the_ad': return ['Not the ad', 'People click and do not buy: look at the product page, the price and the offer.', 'warn'];
        case 'stop': return ['Do not remake it', fix.kindLosses ? `This kind of ad has lost ${fix.kindLosses} times here and never won.` : 'It sold nothing in a fair test and is weak in more than one place.', 'crit'];
        case 'sells_elsewhere': return ['Unclear', `It sells on ${marketplace ?? 'another shop'}, and Meta does not see those sales. Check the sales there before deciding.`, 'neutral'];
        case 'no_clear_reason': return ['Lost, no clear reason', 'No single weak point shows in the figures. Look at the ad before remaking it, or let it go.', 'neutral'];
        default: return [`Lacking: ${PART[fix.point]}`, lackingLine(fix), 'warn'];
    }
}

/** What the winner to learn from does at the weak point, and how near it is to this ad. */
export function lessonLine({ point, learnFrom: w }) {
    if (!w) return 'No winner to learn from yet.';
    const there = w.share === null ? '' : `${share(point, w.share)} ${does(point)}; `;
    return `${there}${MATCH[w.match]}.`;
}

/** The first change to try; "Make the fix" takes the next one when this is already started. */
export const changeLine = (fix) => `First change to try: ${CHANGE[fix.changes[0]]}.`;

/** How the winner is made differently, as [tag, this ad's, the winner's]. */
export const differences = (fix) => (fix.differs ?? []).map((d) => [TAG[d.what], d.this, d.winner]);

/** The card once the earlier sales are known (`confirmed`: a losing ad's fix with the quarter its strip marks). A line
 * about what was on screen belongs to the old quarter, so it goes when the quarter changed. */
export function confirmedCard(c, confirmed) {
    if (!confirmed) return c;
    const { gap, ...fix } = confirmed;
    const moved = gap?.part !== c.video?.gap?.part;
    return { ...c, fix, video: c.video ? { ...c.video, gap } : c.video, notes: moved && c.notes ? { ...c.notes, left: null } : c.notes };
}

/** Whether the viewers line stays: a verdict that is not the winner's own replaces "Fix the ...". */
export const keepsViewersLine = (c) => !c.fix || c.verdict === 'winner' || !c.video.gap;

export const FIX_RESULTS = [['fix', 'To fix'], ['stop', 'Stop']];
export const isFixResult = (result) => FIX_RESULTS.some(([k]) => k === result);
export const hasFixResult = (c, result) => (result === 'fix' ? worthFixing(c.fix) : c.fix?.verdict === 'stop');
