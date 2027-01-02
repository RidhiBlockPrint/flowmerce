/*
 * The rules behind a post's final pack on screen (owner, 22 Dec 2026: "Build part C"; docs/plans/instagram-content-engine.md,
 * sections 1, 5 and 6). The server writes, checks and stores the pack (instagram/pack_service.py); here is only what the
 * panel draws where. Nothing here changes the object it is given.
 */
import { fmtDay } from './format.js';
import { hasWords } from './instagram.js';

/** Where the two links are pasted: the clips' folder and the final cut. */
const LINK_STAGES = ['shoot', 'editing'];
/** Where the pack's words are read, changed and copied; once posted only its links and reply are still of use. */
const PACK_STAGES = ['verification', 'post'];
const AFTER_POSTING = ['posted', 'finished'];
/** What the panel no longer asks for while the links are pasted: Flowmerce writes them with the pack; an editing prompt
 * is optional, so its empty box waits in the full post. */
const NOT_ASKED_BY_THE_LINKS = ['assets', 'edit_prompts', 'audio', 'alt_text'];

const isOn = (pack) => Boolean(pack?.available);
export const takesLinks = (pack, stage) => isOn(pack) && LINK_STAGES.includes(stage);
export const showsWords = (pack, stage) => isOn(pack) && PACK_STAGES.includes(stage);
export const showsPack = (pack, stage) => isOn(pack) && [...PACK_STAGES, ...AFTER_POSTING].includes(stage);

/** The post's boxes the pack draws itself at this stage. */
export const packBoxes = (pack, stage) => (showsWords(pack, stage) ? Object.values(pack.boxes) : []);

/** The boxes the links never hide: those somebody typed in, and editing prompts that are written (the editor needs them). */
export const keptBesideLinks = (post, unsaved) => (hasWords(post.edit_prompts) ? [...unsaved, 'edit_prompts'] : unsaved);

/** The fields the panel still draws by itself. A field somebody typed in stays while the links are pasted; at the check
 * and at posting the pack draws its own boxes, typed words included. */
export function besidePack(fields, pack, stage, typed) {
    if (takesLinks(pack, stage)) return fields.filter((f) => !NOT_ASKED_BY_THE_LINKS.includes(f) || typed.includes(f));
    const drawn = [...packBoxes(pack, stage), ...(showsWords(pack, stage) && pack.final_cut ? ['assets'] : [])];
    return fields.filter((f) => !drawn.includes(f));
}

/** The full post's section the pack stands in: the one that is open at this stage. */
export const packSection = (stage) => (stage === 'verification' ? 'verification' : 'post');

/** What is wrong with one part of the words that will go out. */
export const packProblems = (pack, part) => pack.problems.filter((p) => p.part === part);

/** What goes in Instagram's one caption box: the caption, then the hashtags on their own line. */
export const captionToPaste = (draft) => [draft.caption.trim(), draft.hashtags.trim()].filter(Boolean).join('\n\n');

/** The ready answer to "where can I buy it?", with the link. */
export function replyToPaste(pack) {
    const url = pack.links?.main?.url;
    return [pack.words?.reply, url].filter(Boolean).join(' ');
}

/** At Post only: the bio link is changed when the post goes out, and only while the one last noted is another. */
export const bioToChange = (pack, stage) => isOn(pack) && stage === 'post' && Boolean(pack.bio);

/** What the store's bio link was last set to, when and by whom. */
export const bioLast = (last) => (last ? `The bio link was last set to ${last.url} on ${fmtDay(last.set_on)} by ${last.by}.` : 'Nobody has noted yet what the bio link is.');

/** What the panel says over the pack: { word, tone }. */
export function packStatus(pack) {
    if (pack.state === 'writing') return { word: 'Being written', tone: '' };
    if (pack.problems.length) return { word: pack.problems.length === 1 ? '1 thing to check' : `${pack.problems.length} things to check`, tone: 'warn' };
    return pack.words ? { word: 'Written', tone: 'info' } : { word: 'Not written yet', tone: '' };
}

/** Whether somebody approved or posted the words: Flowmerce then puts new ones beside the boxes, never in them. */
export const isChecked = (post) => post.steps.some((s) => ['verification', 'post'].includes(s.step) && s.state === 'done');

/** The addresses somebody can paste for this post: the store's Amazon page, and a tagged link a product, with why a kept
 * one is not in use. */
export function amazonChoices(links) {
    const page = { key: '', label: 'The store’s Amazon page (used for every post)', url: links.store_page ?? '' };
    return [page, ...links.products.map((p) => ({ key: p.id, label: `Tagged link: ${p.title}`, url: p.pasted ?? '', why: p.pasted ? p.why : '' }))];
}
