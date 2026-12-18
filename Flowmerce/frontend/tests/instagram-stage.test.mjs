// Run with: node --test tests/instagram-stage.test.mjs   (from the frontend folder; no packages needed)
// The calmer post panel (owner, 18 Dec 2026; docs/plans/instagram-post-panel.md, phase A): a post opens on its current
// stage and asks only for what that stage needs; fields follow the format; nothing typed is ever hidden.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { currentStage, fieldShown, peekFields, postedUnchecked, sectionFields, sectionOf, stageDots, STAGE_ORDER } from '../src/lib/instagram.js';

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
    assert.deepEqual(peekFields('script', post()).ask, ['hook', 'script', 'on_screen_text', 'voiceover', 'caption', 'cta', 'hashtags']);
    assert.deepEqual(peekFields('shoot', post()).ask, ['shot_list', 'assets', 'products']);
    assert.deepEqual(peekFields('editing', post()).ask, ['assets', 'audio', 'ai_media'], 'a Reel takes audio, not alt text, here');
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
    assert.deepEqual(peekFields('editing', post({}, { format: 'carousel' })).ask, ['assets', 'alt_text', 'ai_media']);
    assert.deepEqual(peekFields('editing', post({}, { format: 'image' })).ask, ['assets', 'alt_text', 'ai_media']);
    assert.deepEqual(peekFields('editing', post({}, { format: 'story' })).ask, ['assets', 'audio', 'ai_media']);
    assert.deepEqual(peekFields('editing', post({}, { format: 'gif' })).ask, ['assets', 'audio', 'alt_text', 'ai_media'], 'a format the team added keeps both');
});

test('a Story without Script writes its hook and on-screen text at Editing', () => {
    const story = post({ script: 'skipped' }, { format: 'story', on_screen_text: 'Sale today' });
    assert.deepEqual(peekFields('editing', story).ask, ['assets', 'audio', 'ai_media', 'hook', 'on_screen_text']);
    assert.deepEqual(peekFields('editing', story).read, [], 'on-screen text is asked for, not previewed');
    assert.ok(!peekFields('editing', post({}, { format: 'story' })).ask.includes('hook'), 'not while its Script step is open');
});

test('each format leaves out only its own fields', () => {
    assert.deepEqual(peekFields('script', post({}, { format: 'story' })).ask, ['hook', 'on_screen_text', 'cta']);
    assert.deepEqual(peekFields('script', post({}, { format: 'carousel' })).ask, ['hook', 'script', 'on_screen_text', 'caption', 'cta', 'hashtags']);
    assert.deepEqual(peekFields('script', post({}, { format: 'image' })).ask, ['hook', 'on_screen_text', 'caption', 'cta', 'hashtags']);
    assert.deepEqual(sectionFields('editing', post({}, { format: 'image' })), ['alt_text', 'ai_media']);
    assert.deepEqual(sectionFields('script', post({}, { format: 'gif' })), ['hook', 'script', 'on_screen_text', 'voiceover', 'caption', 'cta', 'hashtags']);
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
    assert.equal(all.length, 21);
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
    assert.deepEqual(peekFields('shoot', atShoot, ['hook', 'caption']).ask, ['shot_list', 'assets', 'products', 'hook', 'caption']);
    assert.deepEqual(peekFields('shoot', { ...atShoot, hook: 'Stored hook' }, ['hook']).read, [], 'not also previewed');
    assert.ok(peekFields('shoot', atShoot, ['ai_label_on']).ask.includes('ai_media'), 'the AI label is part of the AI field');
    assert.deepEqual(peekFields('shoot', atShoot, ['version']).ask, ['shot_list', 'assets', 'products'], 'only form fields');
});

test('at Editing, audio or alt text a format would not ask for is kept while it holds words', () => {
    assert.ok(peekFields('editing', post({}, { format: 'image', audio: 'Soft piano' })).ask.includes('audio'));
    assert.ok(peekFields('editing', post({}, { format: 'reel', alt_text: 'A blue quilt' })).ask.includes('alt_text'));
});
