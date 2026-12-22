/* Creative > what happens in an ad's video: the words and small rules of its box (step 4, part A, owner 22 Dec 2026;
 * docs/plans/creative-material.md). The server decides every step (backend creative/video_details.py). No packages, so
 * the tests run it as it is. */

export const LOOK_AGAIN_SECONDS = 5;   // while Google watches

/** 7 -> 0:07, 75.4 -> 1:15. */
export const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
export const span = (from, to) => `${clock(from)}–${clock(to)}`;

/** The button of a Winners card, by how far its video is. */
export function notesButton(notes) {
    if (!notes) return 'Find its video';
    if (notes.state === 'reading') return 'Google is watching…';
    return notes.opening ? (notes.checked ? 'What happens in it' : 'Check what happens in it') : 'Read its video';
}

/** What was on screen where viewers left, or null when nobody knows. */
export function leftLine(notes) {
    if (!notes?.left) return null;
    const { from, to, seen } = notes.left;
    return `On screen at ${span(from, to)}: ${seen.join(' ')}${notes.checked ? '' : ' (not checked)'}`;
}

/** Whether a video fits in what is left of the week, and what to say about the money. */
export function readCost(budget) {
    const left = budget.limitUsd - budget.spentUsd;
    const fits = left + 1e-9 >= budget.videoUsd;
    const week = `$${budget.spentUsd.toFixed(2)} of $${budget.limitUsd.toFixed(2)} used this week.`;
    return { fits, line: fits ? `Costs at most $${budget.videoUsd.toFixed(2)}. ${week}` : `This week's limit is used. ${week} It starts again on Monday.` };
}

/** Whether the signed-in person may choose, read and check: Creative at full, or nobody signs in here. */
export const videoChangeable = (levels) => !levels || levels.creative === 'full';
