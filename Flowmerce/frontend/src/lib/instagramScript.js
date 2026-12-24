/*
 * The rules behind a post's script and shot plan on screen (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md,
 * section 4). The server writes, checks and stores the plan (instagram/script_service.py); here are only the words the
 * panel shows and the plan as a person changed it, sent back whole. Nothing here changes the object it is given.
 */
import { hasWords } from './instagram.js';

/** The post's older boxes that hold the plan's words (or are about to): the panel draws the plan instead of them. */
export function planFields(script) {
    if (!script?.available) return [];
    return script.state === 'writing' || script.counts ? script.boxes : [];
}

/** The boxes left out of the panel: all the plan fills but those with words somebody typed and has not saved. */
export const hiddenBoxes = (script, unsaved) => planFields(script).filter((box) => !unsaved.includes(box));

/** Gemini's script is plain text in the boxes (owner, 24 Dec 2026): its camera angles, the Shot list, stand right under the
 * Script at the Script step, so both are read and changed together. Other steps, and Claude's shot plan, stay as they were. */
export function withAngles(fields, stage, script) {
    if (stage !== 'script' || !script?.as_text || !fields.includes('script') || fields.includes('shot_list')) return fields;
    return fields.flatMap((f) => (f === 'script' ? [f, 'shot_list'] : [f]));
}

/** Boxes Flowmerce does not write for every format: optional once a post has a plan. */
const MORE_WORDS = ['cta', 'pinned_comment', 'story_frames'];
/**
 * The Script stage's boxes while the post has a plan (owner, 22 Dec 2026; instagram-content-planner-fixes.md, 3.5):
 * `open` stay on screen, `more` fold under "More words (optional)", `later` wait for the final pack, which writes them. A
 * box with stored words is open. One somebody typed in (`touched`: where it stood then, placeOf) stays there whatever is
 * saved or written meanwhile, so nobody loses it, or the cursor, while typing. Other stages keep all boxes open.
 */
export function earlyBoxes(stage, fields, page, touched) {
    if (stage !== 'script') return { open: fields, more: [], later: [] };
    const planned = planFields(page.script).length > 0;
    const place = (f) => touched[f] ?? (planned && !hasWords(page.post[f]) ? emptyPlace(f, page) : 'open');
    const at = (where) => fields.filter((f) => place(f) === where);
    return { open: at('open'), more: at('more'), later: at('later') };
}
function emptyPlace(field, page) {
    if (MORE_WORDS.includes(field)) return 'more';
    return field === 'hashtags' && page.pack?.boxes?.hashtags ? 'later' : 'open';
}
/** Where a box stands when somebody starts typing in it: open or in the fold (the full post folds early hashtags too). */
export const placeOf = (field, page) => (earlyBoxes('script', [field], page, {}).open.length ? 'open' : 'more');

/** Unsaved changes split in two: what can be saved, and the boxes the plan took over while somebody typed in them. */
export function splitChanges(changed, script) {
    const taken = planFields(script);
    const entries = Object.entries(changed);
    return { free: Object.fromEntries(entries.filter(([box]) => !taken.includes(box))), held: entries.map(([box]) => box).filter((box) => taken.includes(box)) };
}

/** While a plan waits to be read, "Good to shoot" closes Idea and Script, so the panel shows no second Done for them. */
export function closedByGoodToShoot(stage, script) {
    return ['idea', 'script'].includes(stage) && Boolean(script?.counts) && !script.good_at;
}

/** What the panel says over the plan: { word, tone }. A Story has no Script step, so its frames ask to be read. */
export function planStatus(script) {
    if (script.good_at) return { word: 'Good to shoot', tone: 'ok' };
    return { word: script.form.row_name === 'Frame' ? 'Frames to read' : 'Script to read', tone: 'info' };
}

/** "Shot 2 · 3-9 s", "Slide 1". */
export function rowTitle(form, row, i) {
    return `${form.row_name} ${i + 1}${form.timed ? ` · ${row.from}-${row.to} s` : ''}`;
}

/** The editor reads a row as a cut: words, voice and sound first, how it was filmed last. */
const FOR_THE_CUT = ['words', 'sticker', 'voice', 'sound'];
/** The row's filled fields as [label, words], what happens left out (it is the row's headline), then its products. */
export function rowLines(form, row, forCut = false) {
    const fields = form.fields.filter((f) => f.key !== 'action' && row[f.key]);
    const first = forCut ? fields.filter((f) => FOR_THE_CUT.includes(f.key)) : [];
    const lines = [...first, ...fields.filter((f) => !first.includes(f))].map((f) => [f.label, row[f.key]]);
    const products = (row.products ?? []).map((p) => p.title).join(' · ');
    return products ? [...lines, ['Products', products]] : lines;
}

/** The plan's problems of one row; `null` for those of the whole plan. */
export const problemsOf = (script, row) => script.problems.filter((p) => p.row === row);

export const secondsOf = (row) => row.to - row.from;
export const withSeconds = (row, seconds) => ({ ...row, to: row.from + seconds });

/** The plan with one row changed, moved, removed or added after another. The server counts the seconds again. */
export const changeRow = (plan, i, row) => ({ ...plan, rows: plan.rows.map((r, j) => (j === i ? row : r)) });
export const removeRow = (plan, i) => ({ ...plan, rows: plan.rows.filter((_, j) => j !== i) });
export function moveRow(plan, i, by) {
    const to = i + by;
    if (to < 0 || to >= plan.rows.length) return plan;
    const rows = plan.rows.filter((_, j) => j !== i);
    rows.splice(to, 0, plan.rows[i]);
    return { ...plan, rows };
}
export function addRow(plan, i, row) {
    return { ...plan, rows: [...plan.rows.slice(0, i + 1), row, ...plan.rows.slice(i + 1)] };
}
const NEW_SHOT_SECONDS = 3;
export function emptyRow(form) {
    return { ...Object.fromEntries(form.fields.map((f) => [f.key, ''])), from: 0, to: form.timed ? NEW_SHOT_SECONDS : 0, products: [] };
}

/** The draft as a viewer would see it: the plan's on-screen words without the "Shot 1 (0-3 s):" the post's box carries
 * for the team. */
export function asSeen(draft, script) {
    if (!script?.counts || !script.plan) return draft;
    return { ...draft, on_screen_text: script.plan.rows.map((r) => r.words).filter(Boolean).join('\n') };
}

/** One line about a plan: "Reel plan, 9 shots, 22 s". */
export function planSize(form, plan) {
    const n = plan.rows.length;
    return `${n} ${form.row_name.toLowerCase()}${n === 1 ? '' : 's'}${form.timed ? `, ${plan.length} s` : ''}`;
}

/** An earlier version in one line, plan or words somebody typed. */
export function earlierText(entry, form) {
    if (entry.plan) return `${planSize(form, entry.plan)}: ${entry.plan.big_idea}`;
    return `Words written by hand: ${Object.keys(entry.words ?? {}).map((k) => k.replace(/_/g, ' ')).join(', ')}`;
}

export const SCRIPT_STATE = { failed: ['Try again', 'crit'], ready: ['To read', 'info'], writing: ['Being written', ''] };
