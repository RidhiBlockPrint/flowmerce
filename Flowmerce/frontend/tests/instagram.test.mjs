// Run with: node --test tests/instagram.test.mjs   (from the frontend folder; no packages needed)
// Instagram (owner, 17 Dec 2026; docs/plans/instagram-calendar.md): the plain helpers behind the pages. The dates,
// "late" and send-back rules are the server's (backend tests/unit/instagram); these pin how the screens show them.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
    FLAG_TONE, PAGE_TABS, aiLine, changedFields, dayEntries, filterPosts, footageLinks, historyText, ideaCopy, keyFrom,
    labelOf, personName, postTimes, purposeMix, stepHref, storeDateTime,
} from '../src/lib/instagram.js';

const LISTS = { purpose: [{ key: 'educational', label: 'Educational' }, { key: 'product', label: 'Product' }], format: [{ key: 'reel', label: 'Reel' }] };
const PEOPLE = [{ id: 'p1', name: 'Asha' }];
const step = (name, due_on, extra = {}) => ({ step: name, due_on, state: 'todo', owner_id: null, flag: '', ...extra });
const post = (id, publish_day, extra = {}) => ({ id, publish_day, purpose: 'product', format: 'reel', archived: false, at_risk: false, steps: [], ...extra });

test('a step links to the page where its work is done, with its post open', () => {
    assert.equal(stepHref('abc', 'script'), '/instagram?tab=scripting&post=abc');
    assert.equal(stepHref('abc', 'editing'), '/instagram?tab=shoot&post=abc', 'editing is done on Shoot & edit');
    assert.equal(stepHref('abc', 'idea'), '/instagram?tab=ideas&post=abc');
    assert.equal(stepHref('abc', 'post'), '/instagram?tab=calendar&post=abc');
    assert.equal(stepHref('a b', 'unknown'), '/instagram?tab=calendar&post=a%20b');
    for (const s of ['idea', 'script', 'shoot', 'editing', 'verification', 'post'])
        assert.ok(PAGE_TABS.includes(new URL(stepHref('x', s), 'http://h').searchParams.get('tab')), `${s} lands on a real page`);
});

test('late shows in the red tone a pill has', () => {
    assert.deepEqual(FLAG_TONE, { late: 'crit', soon: 'warn' });
});

test('a list item a post still uses keeps its key as its name once the team removes it', () => {
    assert.equal(labelOf(LISTS, 'purpose', 'educational'), 'Educational');
    assert.equal(labelOf(LISTS, 'purpose', 'old_one'), 'old_one');
    assert.equal(labelOf(LISTS, 'pillar', ''), '');
    assert.equal(labelOf(undefined, 'purpose', 'x'), 'x');
});

test('a step without an owner says so; an owner who left is not shown as an id', () => {
    assert.equal(personName(PEOPLE, 'p1'), 'Asha');
    assert.equal(personName(PEOPLE, null), 'Nobody yet');
    assert.equal(personName(PEOPLE, 'gone'), 'Someone no longer on the team');
});

test('the calendar filters keep only matching posts and leave archived ones out', () => {
    const posts = [
        post('a', '2027-01-05', { purpose: 'educational', steps: [step('script', '2027-01-01', { owner_id: 'p1' })] }),
        post('b', '2027-01-06', { at_risk: true }),
        post('c', '2027-01-07', { archived: true }),
    ];
    assert.deepEqual(filterPosts(posts).map((p) => p.id), ['a', 'b']);
    assert.deepEqual(filterPosts(posts, { purpose: 'educational' }).map((p) => p.id), ['a']);
    assert.deepEqual(filterPosts(posts, { person: 'p1' }).map((p) => p.id), ['a']);
    assert.deepEqual(filterPosts(posts, { late: true }).map((p) => p.id), ['b']);
    assert.deepEqual(filterPosts(posts, { format: 'carousel' }), []);
    assert.deepEqual(filterPosts([]), []);
    assert.deepEqual(filterPosts(undefined), []);
});

test('Posts puts each post on its post date; All work puts each open step on its due day', () => {
    const p = post('a', '2027-01-20', { steps: [step('script', '2027-01-10'), step('shoot', '2027-01-13', { state: 'done' }), step('post', '2027-01-20')] });
    assert.deepEqual(Object.keys(dayEntries([p], 'posts')), ['2027-01-20']);
    const work = dayEntries([p], 'work');
    assert.deepEqual(Object.keys(work).sort(), ['2027-01-10', '2027-01-20'], 'the done shoot is not a reminder');
    assert.equal(work['2027-01-10'][0].step.step, 'script');
    assert.equal(work['2027-01-10'][0].post, p, 'the entry opens its post');
});

test('in All work, the person and "late only" filters pick steps, not whole posts', () => {
    const p = post('a', '2027-01-20', { steps: [step('script', '2027-01-10', { owner_id: 'p1', flag: 'late' }), step('shoot', '2027-01-13', { owner_id: 'p2' })] });
    assert.deepEqual(Object.keys(dayEntries([p], 'work', { person: 'p1' })), ['2027-01-10']);
    assert.deepEqual(Object.keys(dayEntries([p], 'work', { late: true })), ['2027-01-10']);
    assert.deepEqual(dayEntries([p], 'work', { person: 'nobody' }), {});
    assert.deepEqual(Object.keys(dayEntries([p], 'posts', { person: 'nobody' })), ['2027-01-20'], 'Posts is filtered by filterPosts');
    assert.deepEqual(dayEntries([], 'work'), {});
});

test('two posts on one day both show', () => {
    const byDay = dayEntries([post('a', '2027-02-28'), post('b', '2027-02-28')], 'posts');
    assert.deepEqual(byDay['2027-02-28'].map((e) => e.post.id), ['a', 'b']);
});

test('the purpose mix follows the list order, adds purposes since removed, and drops empty ones', () => {
    assert.deepEqual(purposeMix({ product: 3, educational: 1, retired: 2 }, LISTS).map((p) => [p.label, p.count]),
        [['Educational', 1], ['Product', 3], ['retired', 2]]);
    assert.deepEqual(purposeMix({}, LISTS), []);
    assert.deepEqual(purposeMix(undefined, undefined), []);
});

test('the AI line counts posts and gives the share to one decimal', () => {
    assert.equal(aiLine({ posts: 20, ai_posts: 1, share: 0.05 }), '1 of 20 posts use AI-made media (5%)');
    assert.equal(aiLine({ posts: 3, ai_posts: 1, share: 1 / 3 }), '1 of 3 posts use AI-made media (33.3%)');
    assert.equal(aiLine({ posts: 1, ai_posts: 0, share: 0 }), '0 of 1 post uses AI-made media (0%)');
    assert.equal(aiLine({ posts: 0, ai_posts: 0, share: 0 }), 'No posts this month yet.');
    assert.equal(aiLine(undefined), 'No posts this month yet.');
});

test('a post time shows in the store\'s zone and in India, across a day change', () => {
    // 15:00 UTC on 14 Jan 2027: 10:00 in New York (EST), 20:30 in India.
    assert.equal(postTimes('2027-01-14T15:00:00Z', 'America/New_York'), '10:00 New York · 20:30 India');
    // Summer: New York is on daylight time (UTC-4) for that date, Phoenix never is.
    assert.equal(postTimes('2027-07-14T15:00:00Z', 'America/New_York'), '11:00 New York · 20:30 India');
    assert.equal(postTimes('2027-07-14T15:00:00Z', 'America/Phoenix'), '08:00 Phoenix · 20:30 India');
    assert.equal(postTimes(null, 'America/New_York'), '');
});

test('the edit form reads the store\'s own day and time, midnight as 00:00', () => {
    assert.deepEqual(storeDateTime('2027-01-15T02:00:00Z', 'America/New_York'), { day: '2027-01-14', time: '21:00' }, 'still the 14th in New York');
    assert.deepEqual(storeDateTime('2027-01-15T05:00:00Z', 'America/New_York'), { day: '2027-01-15', time: '00:00' });
    assert.deepEqual(storeDateTime('2027-03-01T06:59:00Z', 'America/Phoenix'), { day: '2027-02-28', time: '23:59' }, 'last day of February');
});

test('a new list key keeps only what the server allows', () => {
    assert.equal(keyFrom('Behind the Scenes!'), 'behind_the_scenes');
    assert.equal(keyFrom('  UGC / Reviews  '), 'ugc_reviews');
    assert.equal(keyFrom('ಕನ್ನಡ'), '', 'a name with no a-z or 0-9 gives no key, so Add stays off');
    assert.equal(keyFrom('x'.repeat(60)).length, 40);
    assert.match(keyFrom('Q4 Gifting 2027'), /^[a-z0-9_]{1,40}$/);
});

test('history lines read as the team says them', () => {
    assert.equal(historyText({ change: { created: 'Quilt reel' } }, PEOPLE), 'Put in the calendar');
    assert.equal(historyText({ change: { sent_back_to: 'editing' } }, PEOPLE), 'Sent back to Editing');
    assert.equal(historyText({ change: { step: 'script', state: 'done', done_on: '2027-01-10' } }, PEOPLE), 'Script: Done');
    assert.equal(historyText({ change: { step: 'shoot', owner_id: 'p1' } }, PEOPLE), 'Shoot: given to Asha');
    assert.equal(historyText({ change: { step: 'shoot', owner_id: null } }, PEOPLE), 'Shoot: given to Nobody yet');
    assert.match(historyText({ change: { step: 'shoot', due_on: '2027-01-12', due_by_hand: true } }, PEOPLE), /^Shoot: due /);
    assert.equal(historyText({ change: { publish_at: 'x', publish_day: '2027-01-20', caption: 'Hi' } }, PEOPLE), 'Changed post date, caption');
    assert.equal(historyText({ change: { archived: true } }, PEOPLE), 'Archived');
    assert.equal(historyText({ change: { archived: false } }, PEOPLE), 'Brought back');
});

test('only changed fields are saved, and a new date always travels with its time', () => {
    const before = { title: 'A', caption: '', publish_day: '2027-01-20', publish_time: '10:00', products: [] };
    assert.deepEqual(changedFields(before, { ...before }), {});
    assert.deepEqual(changedFields(before, { ...before, caption: 'Hi' }), { caption: 'Hi' });
    assert.deepEqual(changedFields(before, { ...before, publish_day: '2027-01-21' }), { publish_day: '2027-01-21', publish_time: '10:00' });
    assert.deepEqual(changedFields(before, { ...before, publish_time: '11:00' }), { publish_day: '2027-01-20', publish_time: '11:00' });
    assert.deepEqual(changedFields(before, { ...before, products: [{ id: 'h', title: 'T' }] }), { products: [{ id: 'h', title: 'T' }] });
    assert.equal(before.caption, '', 'the stored copy is not changed');
});

// ---------------- review fixes (17 Dec 2026) ----------------

test('the calendar keeps the posts of one pillar', () => {
    const posts = [post('a', '2027-01-05', { pillar: 'craft' }), post('b', '2027-01-06', { pillar: 'styling' }), post('c', '2027-01-07')];
    assert.deepEqual(filterPosts(posts, { pillar: 'craft' }).map((p) => p.id), ['a']);
    assert.deepEqual(filterPosts(posts, { pillar: '' }).map((p) => p.id), ['a', 'b', 'c'], 'no pillar chosen keeps every post');
});

test('in Posts, the step filter keeps the posts whose step is still to do', () => {
    const posts = [
        post('open', '2027-01-05', { steps: [step('script', '2026-12-28')] }),
        post('done', '2027-01-06', { steps: [step('script', '2026-12-29', { state: 'done' })] }),
        post('skipped', '2027-01-07', { steps: [step('script', '2026-12-30', { state: 'skipped' })] }),
    ];
    assert.deepEqual(filterPosts(posts, { step: 'script' }).map((p) => p.id), ['open']);
});

test('in All work, the step filter shows only that step on its day', () => {
    const p = post('a', '2027-01-14', { steps: [step('script', '2027-01-04'), step('shoot', '2027-01-07'), step('post', '2027-01-14')] });
    const byDay = dayEntries([p], 'work', { step: 'shoot' });
    assert.deepEqual(Object.keys(byDay), ['2027-01-07']);
    assert.equal(byDay['2027-01-07'][0].step.step, 'shoot');
});

test('a copied idea is a new idea of the team with the same words', () => {
    const idea = { id: 'i1', version: 4, archived: true, updated_at: 'x', created_by: 'a', updated_by: 'b', title: 'Quilt flipped',
        format: 'reel', purpose: 'product', hooks: ['Which side?'], products: [{ id: 'q', title: 'Quilt' }], source: 'playbook', brand: 'both' };
    const copy = ideaCopy(idea);
    assert.equal(copy.title, 'Copy of Quilt flipped');
    assert.equal(copy.source, 'team');
    for (const gone of ['id', 'version', 'archived', 'updated_at', 'created_by', 'updated_by']) assert.ok(!(gone in copy), `${gone} is not copied`);
    assert.deepEqual([copy.format, copy.purpose, copy.hooks, copy.products, copy.brand], ['reel', 'product', ['Which side?'], [{ id: 'q', title: 'Quilt' }], 'both']);
    assert.equal(idea.title, 'Quilt flipped', 'the original is not changed');
});

test('a copied idea with a long title stays within the 300 characters the server takes', () => {
    assert.equal(ideaCopy({ title: 'x'.repeat(300) }).title.length, 300);
});

test('footage links are sent trimmed, and an empty row is dropped', () => {
    const rows = [{ label: ' Raw ', url: ' https://drive.example/raw ' }, { label: '', url: '' }, { label: 'Edit', url: '' }];
    assert.deepEqual(footageLinks(rows), [{ label: 'Raw', url: 'https://drive.example/raw' }, { label: 'Edit', url: '' }],
        'a half-filled row is kept, so the server says what is missing');
    assert.deepEqual(footageLinks(undefined), []);
});

test('a history line for footage links names them', () => {
    assert.equal(historyText({ change: { assets: [] } }, PEOPLE), 'Changed footage links');
});
