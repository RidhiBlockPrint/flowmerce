// Run with: node --test tests/instagram-day-plan.test.mjs   (from the frontend folder; no packages needed)
// Instagram: the 2-day carousel and the 3-day Reel (owner, 29 Dec 2026; docs/plans/instagram-day-plan.md). The rules are
// the server's, pinned in tests/unit/instagram/test_picture_prompts.py, test_best_time.py and test_day_plan.py; these pin
// the screen: where the new parts show, what they ask for and when, and that nothing shows while the switch is off.
// Made-up data only.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { routes } from '../src/demo/modules/instagram.js';
import { routes as briefRoutes } from '../src/demo/modules/instagramBrief.js';
import { bestTimeLine, bestTimePath, canSuggestTime, copiedText, hasPicturePrompts, hourText, leftOutText, zonePlace } from '../src/lib/instagramDayPlan.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8').replaceAll('\r\n', '\n');
const parts = read('../src/components/instagramDayPlan.jsx');
const oldPanel = read('../src/components/instagramPost.jsx');
const calmPanel = read('../src/components/instagramPostStage.jsx');
const briefBox = read('../src/components/instagramBrief.jsx');
const route = (list, method, path) => list.find(([m, p]) => m === method && p === path)[2];
const page = (format, dayPlan = true) => ({ day_plan: dayPlan, post: { format } });
const FOUND = { available: true, time: '08:00', from_hour: 8, to_hour: 10, weekday: 'Monday', counted: 'store visits', in_window: 310, that_day: 2400, timezone: 'America/New_York', days: 28 };

test('picture prompts show on a carousel only, and only while the day plan is on', () => {
    assert.equal(hasPicturePrompts(page('carousel')), true);
    for (const format of ['reel', 'story', 'image']) assert.equal(hasPicturePrompts(page(format)), false);
    assert.equal(hasPicturePrompts(page('carousel', false)), false);
    assert.equal(hasPicturePrompts({ post: { format: 'carousel' } }), false);   // an older server says nothing
});

test('a time is suggested only for a post with a date, while the day plan is on', () => {
    assert.equal(canSuggestTime(page('reel'), '2027-01-04'), true);
    for (const day of ['', undefined, '04-01-2027', '2027-1-4']) assert.equal(canSuggestTime(page('reel'), day), false);
    assert.equal(canSuggestTime(page('reel', false), '2027-01-04'), false);
});

test('the time is asked for the brand and the date, safely in the address', () => {
    assert.equal(bestTimePath('cpc', '2027-01-04'), '/instagram/best-time?brand=cpc&day=2027-01-04');
    assert.equal(bestTimePath('a&b', '2027-01-04'), '/instagram/best-time?brand=a%26b&day=2027-01-04');
});

test('the suggestion is one line in the store\'s own time', () => {
    assert.equal(bestTimeLine(FOUND), "Mondays, 08:00 to 10:00 New York time: 310 of that weekday's 2,400 store visits in the last 28 days.");
    assert.equal(bestTimeLine({ available: false, why: 'Too few store visits on a Monday to suggest a time.' }), 'Too few store visits on a Monday to suggest a time.');
});

test('hours read as the store\'s clock does, midnight included', () => {
    assert.deepEqual([0, 8, 12, 22, 24].map(hourText), ['00:00', '08:00', '12:00', '22:00', '24:00']);
    assert.equal(zonePlace('America/Phoenix'), 'Phoenix');
    assert.equal(zonePlace('America/New_York'), 'New York');
});

test('copying a prompt says how many product photos to attach', () => {
    assert.match(copiedText({ n: 2, products: [{}] }), /^Slide 2 prompt copied\. Attach its product photo in Higgsfield or Gemini\.$/);
    assert.match(copiedText({ n: 3, products: [{}, {}, {}] }), /Attach its 3 product photos/);
});

test('opening a post asks for nothing more: prompts on opening the fold, the time on a press', () => {
    assert.match(parts, /\{open \? <Prompts key=\{version\} postId=\{postId\}\/> : null\}/);
    assert.match(parts, /useApi\(`\/instagram\/posts\/\$\{encodeURIComponent\(postId\)\}\/picture-prompts`, \{ remember: false \}\)/);
    assert.match(parts, /onClick=\{ask\}>Suggest a time</);
    assert.equal((parts.match(/api\.get\(/g) ?? []).length, 1);
    assert.doesNotMatch(parts, /useEffect/);
});

test('the prompts are read again after every save of the post, so none is copied stale', () => {
    assert.match(parts, /export function PicturePrompts\(\{ postId, version \}\)/);
    assert.match(parts, /<Prompts key=\{version\}/);
    assert.match(parts, /useApi\([^\n]*\{ remember: false \}\)/);
});

test('a slide without a prompt says why and has nothing to copy', () => {
    assert.match(parts, /slide\.prompt \? <SlidePrompt key=\{slide\.n\} slide=\{slide\}\/> : <SlideWithout key=\{slide\.n\} slide=\{slide\}\/>/);
    const without = parts.slice(parts.indexOf('function SlideWithout'), parts.indexOf('export function SuggestTime'));
    assert.match(without, /\{slide\.why\}/);
    assert.doesNotMatch(without, /Copy prompt|slide\.prompt|writeText/);
});

test('a prompt that leaves the Shot list out says so on its slide', () => {
    const card = parts.slice(parts.indexOf('function SlidePrompt'), parts.indexOf('function SlideWithout'));
    assert.match(card, /\{slide\.note \? <p className="small" role="status"[^\n]*\{slide\.note\}<\/p> : null\}/);
});

test('a blocked copy for Higgsfield never sends the team to the editor\'s brief', () => {
    const copying = briefBox.slice(briefBox.indexOf('const forHiggsfield'), briefBox.indexOf('return (', briefBox.indexOf('const forHiggsfield')));
    assert.match(copying, /press Copy for Higgsfield again/);
    assert.doesNotMatch(copying, /Use Download instead/);
});

test('a product without a photo is named as left out', () => {
    assert.equal(leftOutText(['New Cloth']), "Left out of every prompt, as the shop's product list has no photo of it: New Cloth.");
    assert.match(leftOutText(['A', 'B']), /no photo of them: A, B\.$/);
    assert.match(parts, /q\.data\.no_photo\.length \? /);
});

test('"Use" is offered only to people who can change the post', () => {
    assert.match(parts, /shown\?\.available && canChange \? <Button size="sm" onClick=\{\(\) => onUse\(shown\.time\)\}>/);
});

test('a suggestion made for one date is not shown for another', () => {
    assert.match(parts, /const shown = found\?\.day === day \? found\.answer : null;/);
});

test('the prompts say to shoot first and to label AI, and never offer to hide it', () => {
    assert.match(parts, /q\.data\.shoot_first/);
    assert.match(parts, /q\.data\.ai_label/);
    assert.doesNotMatch(parts, /undetect|not look like AI|hide/i);
});

test('both post panels show the two parts behind the page\'s own switch', () => {
    for (const panel of [oldPanel, calmPanel]) {
        assert.match(panel, /hasPicturePrompts\(page\)[^\n]*<PicturePrompts postId=\{p\.id\} version=\{p\.version\}\/>/);
        assert.doesNotMatch(panel, /<PicturePrompts postId=\{p\.id\}\/>/);
        assert.match(panel, /canSuggestTime\(page, draft\.publish_day\)/);
        assert.match(panel, /<SuggestTime brand=/);
    }
});

test('the edit brief offers Copy for Higgsfield only when the server sends the prompt', () => {
    assert.match(briefBox, /\{brief\.higgsfield \? <Button size="sm" variant="primary" icon="copy" onClick=\{forHiggsfield\}>Copy for Higgsfield<\/Button> : null\}/);
    assert.match(briefBox, /writeText\(brief\.higgsfield\)/);
});

test('the demo answers the two reads in the server\'s shapes', () => {
    const db = {};
    const today = route(routes, 'GET', '/instagram/today')({ query: { brand: 'all' }, db });
    assert.equal(today.day_plan, true);
    const post = db.instagram.posts.find((p) => p.products.length);
    const prompts = route(routes, 'GET', '/instagram/posts/:id/picture-prompts')({ params: { id: post.id }, db });
    if (post.format === 'carousel') assert.deepEqual([prompts.slides.length, prompts.no_photo, prompts.slides[0].why, prompts.slides[0].note, prompts.slides[3].prompt], [4, [], '', '', '']);
    else assert.deepEqual(prompts, { available: false, why: 'Picture prompts are for carousels.', slides: [] });
    const found = route(routes, 'GET', '/instagram/best-time')({ query: { brand: 'cpc', day: '2027-01-04' } });
    assert.deepEqual([found.time, found.weekday, found.timezone], ['08:00', 'Monday', 'America/Phoenix']);
    assert.throws(() => route(routes, 'GET', '/instagram/best-time')({ query: { brand: 'cpc', day: 'soon' } }), /YYYY-MM-DD/);
});

test('the demo brief offers 21 seconds and a Higgsfield prompt', () => {
    const db = {};
    route(routes, 'GET', '/instagram/today')({ query: { brand: 'all' }, db });
    const post = db.instagram.posts[0];
    const options = route(briefRoutes, 'GET', '/instagram/posts/:id/edit-brief')({ params: { id: post.id }, db }).options;
    assert.deepEqual(options.start, { seconds: 21, bpm: 100 });
    assert.ok(options.lengths.some((x) => x.seconds === 21 && x.bpm === 100 && x.real_seconds === 21.6));
});
