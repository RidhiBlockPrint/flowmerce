/* Creative > To make: the board's words and small rules (owner, 22 Dec 2026; docs/plans/creative-winners-and-to-make.md).
 * The server decides every move (backend creative/board.py); this file only says what to show. No packages, so the
 * tests run it as it is. */

export const STAGES = [['idea', 'Idea'], ['brief', 'Brief'], ['making', 'Making'], ['review', 'Review'], ['live', 'Live'], ['dropped', 'Dropped']];
export const STAGE_NAME = Object.fromEntries(STAGES);
export const PAGE = 15;   // a page (owner, 2 Dec 2026)
const DUE_SOON_DAYS = 2;

/** What each stage is for, said above its cards. */
export const STAGE_HELP = {
    idea: 'Suggestions only. Start one and it moves to Brief.',
    brief: 'Give it an owner, a due date and approved words, then start making it.',
    making: 'Being made now.',
    review: 'Made, waiting for a check before it goes to Meta.',
    live: 'The new ad is in Meta.',
    dropped: 'Not being made. Bring one back to carry on with it.',
};
/** The button that moves a card to a stage. */
export const MOVE_LABEL = { brief: 'Back to Brief', making: 'Start making', review: 'Send to review', dropped: 'Drop' };
export const moveLabel = (from, to) => (from === 'review' && to === 'making' ? 'Send back to Making' : from === 'dropped' ? 'Bring back' : MOVE_LABEL[to]);

/** Where the board opens: the furthest work waiting for somebody, else the ideas. */
export const openStage = (cards) => ['review', 'making', 'brief'].find((s) => cards.some((c) => c.stage === s)) ?? 'idea';

/** The due date as [words, tone]; finished work is never late. */
export function dueNote(due, stage, today) {
    if (!due) return stage === 'live' || stage === 'dropped' ? null : ['No due date', 'neutral'];
    const days = Math.round((Date.parse(due) - Date.parse(today)) / 86400000);
    if (stage === 'live' || stage === 'dropped') return null;
    if (days < 0) return [days === -1 ? '1 day late' : `${-days} days late`, 'crit'];
    if (days === 0) return ['Due today', 'warn'];
    if (days === 1) return ['Due tomorrow', 'warn'];
    return [`Due in ${days} days`, days <= DUE_SOON_DAYS ? 'warn' : 'neutral'];
}

const dayWords = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
const TEST_STAGE = { passed: ['Passed its test', 'ok'], failed: ['Did not pass', 'crit'], winner: ['Winner', 'ok'], unclear: ['Unclear', 'neutral'], early: ['Too early', 'neutral'] };

/** Where a live card's test stands, as [words, tone] (owner, 29 Dec 2026; CREATIVE_TEST_PLAN); null before its first
 * result. An answer that is late stays "no answer yet": the ad has not had its full test. */
export function testNote(result, today) {
    if (!result) return null;
    if (result.stage !== 'testing') return TEST_STAGE[result.stage] ?? null;
    return [result.answerFrom > today ? `Testing: earliest answer on ${dayWords(result.answerFrom)}` : 'Testing: no answer yet', 'info'];
}

/** What a card still needs, as a sentence; empty when it is ready. */
export function needsLine(missing) {
    if (!missing?.length) return '';
    const last = missing[missing.length - 1];
    return `Needs ${missing.length === 1 ? last : `${missing.slice(0, -1).join(', ')} and ${last}`}.`;
}

/** Whether the signed-in person may change the board: My creatives at full, or nobody signs in here. */
export const boardChangeable = (levels) => !levels || levels.creators === 'full';

/** A change of a card, made from the state on screen, so nobody's newer work is overwritten. */
export const changeOf = (card, what) => ({ seen: card.updatedAt, ...what });
