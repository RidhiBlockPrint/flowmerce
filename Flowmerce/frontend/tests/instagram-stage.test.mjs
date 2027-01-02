// Run with: node --test tests/instagram-stage.test.mjs   (from the frontend folder; no packages needed)
// The calmer post panel (owner, 18 Dec 2026; docs/plans/instagram-post-panel.md, phase A): a post opens on its current
// stage and asks only for what that stage needs; fields follow the format; nothing typed is ever hidden.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CARDS_PER_DAY, STAGE_SHORT, cardFacts, monthCountsLine, storyFramesToSend, currentStage, dayCards, fieldShown, initials, peekFields, postedUnchecked, sectionFields, sectionOf, stageDots, STAGE_ORDER } from '../src/lib/instagram.js';

const ORDER = ['idea', 'script', 'shoot', 'editing', 'verification', 'post'];
/** A post with its six steps; `states` sets some, e.g. { idea: 'done' }; the rest are To do. */
const post = (states = {}, extra = {}) => ({
    format: 'reel', purpose: 'educational', archived: false, products: [], assets: [],
    steps: ORDER.map((step) => ({ step, state: states[step] ?? 'todo' })), ...extra,
});
const allDone = Object.fromEntries(ORDER.map((s) => [s, 'done']));

test('the stages run in the workflow order', () => {
    assert.deepEqual(STAGE_ORDER, ORDER);
});

test('a post is at the first step still to do', () => {
    assert.equal(currentStage(post()), 'idea');
    assert.equal(currentStage(post({ idea: 'done' })), 'script');
    assert.equal(currentStage(post({ idea: 'done', script: 'skipped' })), 'shoot', 'a skipped step is passed');
    assert.equal(currentStage(post({ idea: 'done', script: 'done', shoot: 'done', editing: 'done' })), 'verification');
});

test('a step sent back is the current one again, even with later steps done', () => {
    assert.equal(currentStage(post({ idea: 'done', script: 'todo', shoot: 'done', editing: 'done' })), 'script');
});

test('a post whose Post step is done is posted, whatever else is open', () => {
    assert.equal(currentStage(post(allDone)), 'posted');
    assert.equal(currentStage(post({ ...allDone, verification: 'todo' })), 'posted');
});

test('posted without Verification counts only a Verification still to do, not a skipped one', () => {
    assert.equal(postedUnchecked(post({ ...allDone, verification: 'todo' })), true);
    assert.equal(postedUnchecked(post({ ...allDone, verification: 'skipped' })), false);
    assert.equal(postedUnchecked(post(allDone)), false);
    assert.equal(postedUnchecked(post({ verification: 'todo' })), false, 'not posted yet');
});

test('every step skipped, or all done but Post skipped, is finished', () => {
    assert.equal(currentStage(post(Object.fromEntries(ORDER.map((s) => [s, 'skipped'])))), 'finished');
    assert.equal(currentStage(post({ ...allDone, post: 'skipped' })), 'finished');
});

test('an archived post is archived, wherever its steps are', () => {
    assert.equal(currentStage(post(allDone, { archived: true })), 'archived');
    assert.equal(currentStage(post({}, { archived: true })), 'archived');
});

test('the stage line marks done, skipped, the current step and later ones', () => {
    assert.deepEqual(stageDots(post({ idea: 'done', script: 'skipped' })).map((d) => d.mark),
        ['done', 'skipped', 'current', 'later', 'later', 'later']);
    assert.ok(!stageDots(post(allDone)).some((d) => d.mark === 'current'), 'a posted post has no current dot');
});

test('each stage asks for its own fields and no others', () => {
    assert.deepEqual(peekFields('idea', post()).ask, ['title', 'publish_day', 'publish_time', 'format', 'purpose', 'pillar']);
    assert.deepEqual(peekFields('script', post()).ask, ['hook', 'script', 'on_screen_text', 'voiceover', 'caption', 'cta', 'hashtags', 'pinned_comment', 'story_frames']);
    assert.deepEqual(peekFields('shoot', post()).ask, ['shot_list', 'props', 'assets', 'products']);
    assert.deepEqual(peekFields('editing', post()).ask, ['assets', 'edit_prompts', 'audio', 'ai_media'], 'a Reel takes audio, not alt text, here');
    assert.deepEqual(peekFields('verification', post()).ask, []);
    assert.deepEqual(peekFields('post', post()).ask, ['publish_time', 'instagram_url']);
    assert.deepEqual(peekFields('archived', post()).ask, []);
});

test('read-only previews show only words that exist and are not asked for', () => {
    const p = post({}, { hook: 'Three ways to style it', script: '', caption: 'New in', hashtags: '#tablecloth' });
    assert.deepEqual(peekFields('shoot', p).read, ['hook'], 'an empty script is not previewed');
    assert.deepEqual(peekFields('post', p).read, ['caption', 'hashtags']);
});

test('a product post shows its products from the Idea stage; others once a product is chosen', () => {
    assert.ok(peekFields('idea', post({}, { purpose: 'product' })).ask.includes('products'));
    assert.ok(!peekFields('idea', post()).ask.includes('products'));
    assert.ok(peekFields('idea', post({}, { products: [{ id: 'quilt', title: 'Quilt' }] })).ask.includes('products'));
});

test('a carousel or single image is asked for alt text at Editing, not audio', () => {
    assert.deepEqual(peekFields('editing', post({}, { format: 'carousel' })).ask, ['assets', 'edit_prompts', 'alt_text', 'ai_media']);
    assert.deepEqual(peekFields('editing', post({}, { format: 'image' })).ask, ['assets', 'edit_prompts', 'alt_text', 'ai_media']);
    assert.deepEqual(peekFields('editing', post({}, { format: 'story' })).ask, ['assets', 'edit_prompts', 'audio', 'ai_media']);
    assert.deepEqual(peekFields('editing', post({}, { format: 'gif' })).ask, ['assets', 'edit_prompts', 'audio', 'alt_text', 'ai_media'], 'a format the team added keeps both');
});

test('a Story without Script writes its hook and on-screen text at Editing', () => {
    const story = post({ script: 'skipped' }, { format: 'story', on_screen_text: 'Sale today' });
    assert.deepEqual(peekFields('editing', story).ask, ['assets', 'edit_prompts', 'audio', 'ai_media', 'hook', 'on_screen_text', 'story_frames']);
    assert.deepEqual(peekFields('editing', story).read, [], 'on-screen text is asked for, not previewed');
    assert.ok(!peekFields('editing', post({}, { format: 'story' })).ask.includes('hook'), 'not while its Script step is open');
});

test('each format leaves out only its own fields', () => {
    assert.deepEqual(peekFields('script', post({}, { format: 'story' })).ask, ['hook', 'on_screen_text', 'cta', 'story_frames']);
    assert.deepEqual(peekFields('script', post({}, { format: 'carousel' })).ask, ['hook', 'script', 'on_screen_text', 'caption', 'cta', 'hashtags', 'pinned_comment', 'story_frames']);
    assert.deepEqual(peekFields('script', post({}, { format: 'image' })).ask, ['hook', 'on_screen_text', 'caption', 'cta', 'hashtags', 'pinned_comment', 'story_frames']);
    assert.deepEqual(sectionFields('editing', post({}, { format: 'image' })), ['edit_prompts', 'alt_text', 'ai_media']);
    assert.deepEqual(sectionFields('script', post({}, { format: 'gif' })), ['hook', 'script', 'on_screen_text', 'voiceover', 'caption', 'cta', 'hashtags', 'pinned_comment', 'story_frames']);
});

test('a field a format leaves out is still drawn while it holds words', () => {
    const story = post({}, { format: 'story', caption: 'Written before it became a Story' });
    assert.equal(fieldShown('caption', story), true);
    assert.ok(peekFields('script', story).ask.includes('caption'));
    assert.ok(sectionFields('script', story).includes('caption'));
    assert.equal(fieldShown('caption', post({}, { format: 'story', caption: '   ' })), false, 'spaces are not words');
});

test('once posted, the Instagram link is asked for while empty and shown once filled', () => {
    assert.deepEqual(peekFields('posted', post(allDone)).ask, ['instagram_url']);
    assert.deepEqual(peekFields('finished', post()).ask, ['instagram_url']);
    const linked = post(allDone, { instagram_url: 'https://www.instagram.com/p/abc/' });
    assert.deepEqual(peekFields('posted', linked), { ask: [], read: ['instagram_url'] });
});

test('the full post puts every field in one section only', () => {
    const p = post();
    const all = ORDER.flatMap((stage) => sectionFields(stage, p));
    assert.equal(new Set(all).size, all.length);
    assert.equal(all.length, 25, 'with props, the pinned comment, story frames (18 Dec 2026) and the editing prompts (31 Dec 2026)');
});

test('every field the post form edits has a section on the full post', () => {
    // The form's fields are instagramPost.jsx's WORDS and postDraft; a new one without a section would never be drawn.
    const src = readFileSync(new URL('../src/components/instagramPost.jsx', import.meta.url), 'utf8');
    const words = [...src.slice(src.indexOf('export const WORDS'), src.indexOf('];', src.indexOf('export const WORDS'))).matchAll(/\['(\w+)', '/g)].map((m) => m[1]);
    const start = src.indexOf('export function postDraft');
    const draft = src.slice(start, src.indexOf('\n}', start));
    const named = [...draft.matchAll(/\b(\w+): /g)].map((m) => m[1]).filter((k) => !['ai_label_on'].includes(k));
    assert.ok(words.length >= 11 && named.includes('instagram_url'), 'the form was read');
    for (const field of [...words, ...named, 'publish_day', 'publish_time']) assert.ok(sectionOf(field), `${field} has a section`);
});

test('"Edit on full post" lands on the section where the field is written', () => {
    assert.equal(sectionOf('script'), 'script');
    assert.equal(sectionOf('shot_list'), 'shoot');
    assert.equal(sectionOf('notes'), 'idea');
    assert.equal(sectionOf('instagram_url'), 'post');
    assert.equal(sectionOf('version'), undefined);
});

test('words typed and not saved stay in the panel when the step moves on', () => {
    const atShoot = post({ idea: 'done', script: 'done' });
    assert.deepEqual(peekFields('shoot', atShoot, ['hook', 'caption']).ask, ['shot_list', 'props', 'assets', 'products', 'hook', 'caption']);
    assert.deepEqual(peekFields('shoot', { ...atShoot, hook: 'Stored hook' }, ['hook']).read, [], 'not also previewed');
    assert.ok(peekFields('shoot', atShoot, ['ai_label_on']).ask.includes('ai_media'), 'the AI label is part of the AI field');
    assert.deepEqual(peekFields('shoot', atShoot, ['version']).ask, ['shot_list', 'props', 'assets', 'products'], 'only form fields');
});

test('at Editing, audio or alt text a format would not ask for is kept while it holds words', () => {
    assert.ok(peekFields('editing', post({}, { format: 'image', audio: 'Soft piano' })).ask.includes('audio'));
    assert.ok(peekFields('editing', post({}, { format: 'reel', alt_text: 'A blue quilt' })).ask.includes('alt_text'));
});

// ---- Phase B: the calendar cards (owner, 18 Dec 2026) ----

const PEOPLE = [{ id: 'p1', name: 'Asha Rao' }, { id: 'p2', name: 'Ravi' }, { id: 'p3', name: '  ' }, { id: 'p4', name: 'Asha  Devi Rao' }];

test('initials come from the first and last name, or the first two letters of one name', () => {
    assert.equal(initials(PEOPLE, 'p1'), 'AR');
    assert.equal(initials(PEOPLE, 'p2'), 'RA');
    assert.equal(initials(PEOPLE, 'p4'), 'AR', 'first and last of three names, extra spaces ignored');
    assert.equal(initials(PEOPLE, null), '', 'nobody yet');
    assert.equal(initials(PEOPLE, 'gone'), '', 'no longer on the team');
    assert.equal(initials(PEOPLE, 'p3'), '', 'a blank name');
});

test('a post card shows its current stage and who has that step', () => {
    const p = post({ idea: 'done', script: 'done' });
    p.steps[2].owner_id = 'p1';
    assert.deepEqual(cardFacts({ ...p, at_risk: false }, null, PEOPLE), { stage: 'shoot', word: 'Shoot', short: 'Sh', ownerId: 'p1', owner: 'AR', late: false });
    assert.deepEqual(cardFacts(post(allDone), null, PEOPLE), { stage: 'posted', word: 'Posted', short: 'Pd', ownerId: null, owner: '', late: false });
    assert.equal(cardFacts({ ...p, at_risk: true }, null, PEOPLE).late, true, 'late only when a step is late');
});

test('an "All work" card is its step, late only when that step is', () => {
    const p = post();
    const step = { step: 'editing', owner_id: 'p2', flag: 'soon', state: 'todo' };
    assert.deepEqual(cardFacts({ ...p, at_risk: true }, step, PEOPLE), { stage: 'editing', word: 'Editing', short: 'Ed', ownerId: 'p2', owner: 'RA', late: false });
    assert.equal(cardFacts(p, { ...step, flag: 'late' }, PEOPLE).late, true);
});

test('a post read without its steps still gets a card (nobody has it yet)', () => {
    assert.deepEqual(cardFacts({ archived: false }, null, PEOPLE), { stage: 'finished', word: 'Finished', short: 'Fi', ownerId: null, owner: '', late: false });
});

test('a day shows three cards, then "+N more"; exactly three shows no "+0 more"', () => {
    const items = (n) => Array.from({ length: n }, (_, i) => i);
    assert.equal(CARDS_PER_DAY, 3);
    assert.deepEqual(dayCards(items(0)), { shown: [], more: 0 });
    assert.deepEqual(dayCards(items(3)), { shown: [0, 1, 2], more: 0 });
    assert.deepEqual(dayCards(items(4)), { shown: [0, 1, 2], more: 1 });
    assert.deepEqual(dayCards(items(6)), { shown: [0, 1, 2], more: 3 });
    assert.deepEqual(dayCards(items(6), true), { shown: [0, 1, 2, 3, 4, 5], more: 0 }, 'opened: every card');
});

test('the calendar shows the stage cards only with the switch, and opens as the list on a phone', () => {
    const src = readFileSync(new URL('../src/components/instagramCalendar.jsx', import.meta.url), 'utf8');
    assert.match(src, /const stageCards = !\(me\?\.pagesOff \?\? \[\]\)\.includes\('instagramStagePanel'\);/);
    assert.match(src, /fallback: stageCards && phone \? 'list' : 'month'/, 'a phone opens the list only with the switch');
    assert.match(src, /const cards = stageCards \? \{ people: d\.people, brandDot: !brand, look, today: d\.today, tools: workPage && canChange, onSaved: q\.reload \} : null;/, 'cards only with the switch');
    assert.match(src, /<MonthGrid [^>]*?cards=\{cards\} onOpen/, 'the month grid');
    assert.match(src, /cards \? <DayCards [^]*?: <>\s*\{items\.slice\(0, SHOWN_PER_DAY\)/, 'off: today\'s chips');
    assert.match(src, /if \(cards\) return \(<ul/, 'the list keeps today\'s rows when off');
});

test('every stage has its own two-letter code for the phone grid', () => {
    const codes = STAGE_ORDER.concat(['posted', 'finished', 'archived']).map((stage) => STAGE_SHORT[stage]);
    assert.ok(codes.every((code) => /^[A-Z][a-z]$/.test(code)), 'two letters each');
    assert.equal(new Set(codes).size, codes.length, 'no two stages share a code');
});

test('in the calmer panel Send back waits for its note, as the server does (phase C)', () => {
    const post = readFileSync(new URL('../src/components/instagramPost.jsx', import.meta.url), 'utf8');
    const stage = readFileSync(new URL('../src/components/instagramPostStage.jsx', import.meta.url), 'utf8');
    assert.match(post, /const missingNote = noteNeeded && !note\.trim\(\);/);
    assert.match(post, /disabled=\{!!save\.busy \|\| missingNote\}/);
    assert.match(post, /<SendBack post=\{p\} save=\{save\} noteNeeded=\{noteNeeded\}\/>/, 'the full post passes it on');
    assert.match(stage, /<SendBack post=\{p\} save=\{save\} noteNeeded\/>/, 'the panel');
    assert.match(stage, /<Steps page=\{page\} canChange=\{canChange\} save=\{save\} noteNeeded\/>/, 'the full post');
});

// ---- The calendar sheets' boxes (owner, 18 Dec 2026; docs/plans/instagram-calendar-sheet-gaps.md)
test('props are asked for at Shoot and written in the Shoot section', () => {
    assert.ok(peekFields('shoot', post()).ask.includes('props'));
    assert.equal(sectionOf('props'), 'shoot');
    assert.ok(!peekFields('script', post()).ask.includes('props'));
});

test('the editing prompts are written at Editing, on every format, and only there', () => {
    for (const format of ['reel', 'carousel', 'image', 'story']) {
        assert.ok(peekFields('editing', post({}, { format })).ask.includes('edit_prompts'), `${format}: the panel`);
        assert.ok(sectionFields('editing', post({}, { format })).includes('edit_prompts'), `${format}: the full post`);
    }
    assert.equal(sectionOf('edit_prompts'), 'editing');
    assert.ok(!peekFields('shoot', post()).ask.includes('edit_prompts'));
    assert.match(POST_SRC, /\['edit_prompts', 'Editing prompts[^']*', 10000/, 'as long as the server allows');
});

test('the pinned comment and story frames are written at Script', () => {
    assert.equal(sectionOf('pinned_comment'), 'script');
    assert.equal(sectionOf('story_frames'), 'script');
});

test('a Story leaves out the pinned comment unless it already holds one', () => {
    assert.ok(!sectionFields('script', post({}, { format: 'story' })).includes('pinned_comment'));
    assert.ok(sectionFields('script', post({}, { format: 'story', pinned_comment: 'Which would you pick?' })).includes('pinned_comment'));
    assert.ok(sectionFields('script', post({}, { format: 'story' })).includes('story_frames'), 'a Story keeps its frames');
});

test('the person posting sees the pinned comment and the frames, read only', () => {
    const frames = [{ text: 'New in', sticker: 'Poll', asset: '' }];
    const ready = post({ idea: 'done', script: 'done', shoot: 'done', editing: 'done', verification: 'done' },
        { caption: 'A caption', pinned_comment: 'Which would you pick?', story_frames: frames });
    assert.deepEqual(peekFields('post', ready).read, ['caption', 'pinned_comment', 'story_frames']);
    assert.ok(peekFields('editing', ready).read.includes('story_frames'), 'Editing sees what frames to make');
    assert.ok(!peekFields('post', post()).read.includes('story_frames'), 'no frames, nothing shown');
});

test('a frame typed and not saved stays asked for after its step is done', () => {
    const p = post({ idea: 'done', script: 'done' });
    assert.ok(peekFields('shoot', p, ['story_frames']).ask.includes('story_frames'));
});

test('frames are sent trimmed, and a frame left blank is dropped', () => {
    assert.deepEqual(storyFramesToSend([{ text: ' New in ', sticker: ' Poll ', asset: '' }, { text: ' ', sticker: '', asset: ' ' }]),
        [{ text: 'New in', sticker: 'Poll', asset: '' }]);
    assert.deepEqual(storyFramesToSend(undefined), []);
});

const LISTS = { format: [{ key: 'reel', label: 'Reel' }, { key: 'carousel', label: 'Carousel' }, { key: 'story', label: 'Story' }, { key: 'image', label: 'Single image' }] };

test('the month line counts feed posts by format and Story days', () => {
    const counts = { formats: { reel: 15, carousel: 6, story: 10 }, feed: 21, story_days: 10 };
    assert.equal(monthCountsLine(counts, LISTS), 'Feed posts 21 (Reel 15 · Carousel 6 · Single image 0) · Story days 10');
});

test('an empty month reads zeros, never a blank', () => {
    assert.equal(monthCountsLine({ formats: {}, feed: 0, story_days: 0 }, LISTS), 'Feed posts 0 (Reel 0 · Carousel 0 · Single image 0) · Story days 0');
    assert.equal(monthCountsLine(undefined, LISTS), 'Feed posts 0 (Reel 0 · Carousel 0 · Single image 0) · Story days 0');
});

test('a format the team added, or one since removed from Lists, is still counted', () => {
    const counts = { formats: { reel: 1, gif: 2 }, feed: 3, story_days: 0 };
    assert.equal(monthCountsLine(counts, LISTS), 'Feed posts 3 (Reel 1 · Carousel 0 · Single image 0 · gif 2) · Story days 0');
});

const STAGE_SRC = readFileSync(new URL('../src/components/instagramPostStage.jsx', import.meta.url), 'utf8');
const POST_SRC = readFileSync(new URL('../src/components/instagramPost.jsx', import.meta.url), 'utf8');
const CSS_SRC = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');

test('both post panels edit the story frames and the two new boxes', () => {
    assert.match(POST_SRC, /\['props', 'Props for the shoot', 1000/);
    assert.match(POST_SRC, /\['pinned_comment', 'Pinned comment', 1000/);
    assert.match(POST_SRC, /<StoryFrames value=\{draft\.story_frames\}/, 'the old panel');
    assert.match(STAGE_SRC, /field === 'story_frames'[^\n]*<StoryFrames/, 'the calmer panel');
});

test('the full post prints its brief, and only the brief is printed', () => {
    assert.match(STAGE_SRC, /window\.print\(\)/);
    assert.match(STAGE_SRC, /createPortal\(<PostBrief/);
    assert.match(CSS_SRC, /@media print[^}]*body:has\(> \.ig-brief\) > \*:not\(\.ig-brief\)/);
});

test('the calendar shows the month counts beside the purposes', () => {
    const CAL_SRC = readFileSync(new URL('../src/components/instagramCalendar.jsx', import.meta.url), 'utf8');
    assert.match(CAL_SRC, /monthCountsLine\(d\.counts, d\.lists\)/);
});
