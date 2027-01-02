// Run with: node --test tests/instagram-shoot-days.test.mjs   (from the frontend folder; no packages needed)
// Shoot days and the filming places on the screen (owner, 22 Dec 2026, phase C of docs/plans/instagram-content-planner-fixes.md).
// Which posts stand on which day and what could be filmed together are the server's rules (backend test_shoot_days.py).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { PAGE_TABS, SECTION_FIELDS, fieldShown, pageFor, peekFields, sectionFields } from '../src/lib/instagram.js';
import { dayTitle, lateOn, placeName, postsText, readyLines, shotsText, ticksWith, toMove } from '../src/lib/instagramShootDays.js';

const LISTS = { place: [{ key: 'kitchen', label: 'Kitchen' }] };
const NAMES = { ridhi: 'Ridhi', cpc: 'CPC' };
const source = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8');

test('a post without a place stands under "Place not set"; a place taken off the list keeps its key', () => {
    assert.equal(placeName(LISTS, ''), 'Place not set');
    assert.equal(placeName(LISTS, 'kitchen'), 'Kitchen');
    assert.equal(placeName(LISTS, 'attic'), 'attic');
});

test('a post says its number of shots and its length', () => {
    assert.equal(shotsText({ name: 'Shot', count: 5, seconds: 22 }), '5 shots, 22 s');
    assert.equal(shotsText({ name: 'Slide', count: 1, seconds: 0 }), '1 slide');
    assert.equal(shotsText(null), '');
    assert.equal(postsText(1), '1 post');
});

test('today is named, other days by their date', () => {
    assert.match(dayTitle('2026-12-17', '2026-12-17'), /^Today · Thursday,? 17 December$/);
    assert.match(dayTitle('2026-12-18', '2026-12-17'), /^Friday,? 18 December$/);
});

test('the list names the store of each product only when both are filmed that day, and leaves empty lines out', () => {
    const store = (brand, products) => ({ brand, products, sizes: [] });
    const shared = { props: ['Bowls'], people: [], times: ['Morning'] };
    assert.deepEqual(readyLines({ stores: [store('ridhi', ['Cloth'])], ...shared }, NAMES), [['Products', ['Cloth']], ['Props', ['Bowls']], ['Time of day', ['Morning']]]);
    assert.deepEqual(readyLines({ stores: [store('ridhi', ['Cloth']), store('cpc', ['Napkins'])], ...shared }, NAMES).slice(0, 2),
        [['Products, Ridhi', ['Cloth']], ['Products, CPC', ['Napkins']]]);
});

test('another day warns when the script comes later or the next step is due before it', () => {
    const shoot = { script_due: '2026-12-18', next_step: { label: 'Editing', due_on: '2026-12-20' } };
    assert.equal(lateOn('2026-12-17', shoot), 'Its script is due only on 18 Dec.');
    assert.equal(lateOn('2026-12-18', shoot), '');
    assert.equal(lateOn('2026-12-20', shoot), '', 'the same day is not late');
    assert.equal(lateOn('2026-12-21', shoot), 'Editing is due on 20 Dec, before this day.');
    assert.equal(lateOn('2026-12-21', { script_due: null, next_step: null }), '');
    assert.equal(lateOn('', shoot), '');
});

test('only the ticked posts are sent, each with the version the person saw', () => {
    const shoots = [{ post_id: 'a', version: 3, title: 'x' }, { post_id: 'b', version: 5, title: 'y' }];
    assert.deepEqual(toMove(shoots, ['b']), [{ post_id: 'b', version: 5 }]);
    assert.deepEqual(ticksWith(['a'], 'b'), ['a', 'b']);
    assert.deepEqual(ticksWith(['a', 'b'], 'a'), ['b']);
});

test('the filming place is asked for at Shoot, and only while the server sends one', () => {
    const post = (more) => ({ format: 'reel', purpose: 'product', steps: [{ step: 'shoot', state: 'todo' }], ...more });
    assert.equal(peekFields('shoot', post({ place: null })).ask[0], 'place');
    assert.equal(peekFields('shoot', post({})).ask.includes('place'), false);
    assert.equal(sectionFields('shoot', post({ place: 'kitchen' })).includes('place'), true);
    assert.equal(fieldShown('place', post({})), false);
    assert.ok(SECTION_FIELDS.shoot.includes('place'));
});

test('Shoot days has its own address, and the old Shoot & edit page keeps its own', () => {
    assert.ok(PAGE_TABS.includes('shoot-days'));
    assert.deepEqual(pageFor('shoot-days', true), { tab: 'shoot-days', column: '' });
    assert.deepEqual(pageFor('shoot', true), { tab: 'content', column: 'shoot' });
    assert.match(source('views/Instagram.jsx'), /tab === 'shoot-days' \? <ShootDaysPage key=\{brand \?\? 'all'\}/);
});

test("opening the page is one request; the printed day and a day's props are read only when pressed", () => {
    const page = source('components/instagramShootDays.jsx');
    assert.equal((page.match(/useApi\(/g) ?? []).length, 2);
    assert.equal((page.match(/useApi\(asked \? [^\n]* : null\)/g) ?? []).length, 1, 'the props wait for their button');
    assert.equal((page.match(/api\.get\(/g) ?? []).length, 1);
    assert.match(page, /const read = async[^]*?api\.get\([^]*?onClick=\{read\}>Print the day</);
});

test('view-only people get no Move, no place to choose and no Film together', () => {
    const page = source('components/instagramShootDays.jsx');
    assert.match(page, /const canChange = useChangeable\('instagram'\);/);
    for (const shown of [/\{canChange && !s\.place \? <PlaceChooser /, /actions=\{canChange \? <Button [^\n]*>Give them a new day</, /\{canChange \? <Button [^\n]*>Film together</, /\{canChange \? <Button [^\n]*>Move</])
        assert.match(page, shown);
});

test('posts that stayed are named with the reason, and the page is read again only once that is closed', () => {
    const page = source('components/instagramShootDays.jsx');
    assert.match(page, /if \(out\.not_moved\.length\) setStayed\(out\.not_moved\);\s*else finish\(\);/);
    assert.match(page, /title="These posts were not moved" onClose=\{finish\} footer=\{<Button variant="primary" onClick=\{finish\}>/);
    assert.equal(page.match(/onMoved\(\)/g).length, 1, 'a read that fails never takes the names away');
    assert.match(page, /\{stayed\.map\(\(s\) => <li key=\{s\.post_id\}><b>\{s\.title\}<\/b> \{s\.why\}<\/li>\)\}/);
});

test('words on paper open the print window once', () => {
    assert.match(source('components/instagramPaper.jsx'), /setTimeout\(\(\) => window\.print\(\)\);\s*return \(\) => \{ clearTimeout\(soon\);[^]*?\}, \[\]\);/);
});

test('a hand-written Story prints its frames, on the post and on the shoot day alike', () => {
    assert.match(source('components/instagramShootDays.jsx'), /\{s\.words\.story_frames \? <FramesOnPaper frames=/);
    assert.match(source('components/instagramPostStage.jsx'), /<FramesOnPaper frames=\{draft\.story_frames\}/);
});

test('"No shoots planned" is not said beside late shoots', () => {
    assert.match(source('components/instagramShootDays.jsx'), /\{d\.total \|\| d\.late\.length \? null : <Card><Empty/);
});

test('no words about filming places outside the switch', () => {
    assert.doesNotMatch(source('views/Instagram.jsx'), /filming place/i);
});

test('Lists shows the filming places only while they come with the lists', () => {
    assert.match(source('components/instagramLists.jsx'), /\['place', 'Filming places'\]/);
    assert.match(source('components/instagramLists.jsx'), /KINDS\.filter\(\(\[kind\]\) => lists\[kind\]\)\.map/);
});
