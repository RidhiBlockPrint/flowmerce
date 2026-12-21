// Run with: node --test tests/instagram-content.test.mjs   (from the frontend folder; no packages needed)
// Instagram > Content (owner, 21 Dec 2026; docs/plans/instagram-content-board.md): one board for Ideas, Script,
// Shoot & edit and Verification, and 15 rows a page on every long Instagram list. The server's paging and the combined
// read are pinned in the backend tests (tests/unit/instagram/test_service.py); these pin how the screens use them.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CONTENT_COLUMNS, IG_ROWS, PAGE_TABS, lastPage, pageFor, stepHref } from '../src/lib/instagram.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const board = read('../src/components/instagramContent.jsx');
const view = read('../src/views/Instagram.jsx');
const css = read('../src/app/globals.css');
const tabOf = (href) => new URL(href, 'http://h').searchParams.get('tab');

test('with Content on, an old work page opens Content at its column', () => {
    for (const tab of ['ideas', 'scripting', 'shoot', 'verification'])
        assert.deepEqual(pageFor(tab, true), { tab: 'content', column: tab });
    assert.deepEqual(pageFor('content', true), { tab: 'content', column: '' });
    assert.deepEqual(pageFor('calendar', true), { tab: 'calendar', column: '' }, 'other pages are left alone');
});

test('with Content off, the old pages open as before and Content opens Today', () => {
    for (const tab of ['ideas', 'scripting', 'shoot', 'verification'])
        assert.deepEqual(pageFor(tab, false), { tab, column: '' });
    assert.deepEqual(pageFor('content', false), { tab: 'today', column: '' });
});

test('an unknown or missing page opens Today, whether Content is on or off', () => {
    for (const on of [true, false]) {
        assert.deepEqual(pageFor('nonsense', on), { tab: 'today', column: '' });
        assert.deepEqual(pageFor(null, on), { tab: 'today', column: '' });
    }
});

test('a step link from a post lands on the board column where that step is worked', () => {
    assert.deepEqual(pageFor(tabOf(stepHref('abc', 'script')), true), { tab: 'content', column: 'scripting' });
    assert.deepEqual(pageFor(tabOf(stepHref('abc', 'editing')), true), { tab: 'content', column: 'shoot' });
    assert.deepEqual(pageFor(tabOf(stepHref('abc', 'post')), true), { tab: 'calendar', column: '' });
    assert.ok(PAGE_TABS.includes('content'));
    assert.deepEqual(CONTENT_COLUMNS, ['ideas', 'scripting', 'shoot', 'verification'], 'in the order the work goes');
});

test('the last page counts 15 rows a page, and an empty list has one page', () => {
    assert.equal(IG_ROWS, 15);
    assert.equal(lastPage(0, 15), 0);
    assert.equal(lastPage(undefined, 15), 0);
    assert.equal(lastPage(15, 15), 0, 'exactly one full page');
    assert.equal(lastPage(16, 15), 1, 'one row over opens a second page');
    assert.equal(lastPage(30, 15), 1);
    assert.equal(lastPage(31, 15), 2);
    assert.equal(lastPage(16, undefined), 1, 'an answer without a page size uses 15');
});

test('opening the board is one request, each column filed under the address its own paging uses', () => {
    assert.equal((board.match(/useApi\(`\/instagram\/content/g) ?? []).length, 1);
    assert.match(board, /useApi\(`\/instagram\/content\$\{qs\(\{ brand \}\)\}`, \{ parts \}\)/);
    assert.match(board, /c === 'ideas' \? ideasPath\(brand\) : workPath\(c, brand\)/);
    // A column reads on its own only past its first page (or for Archived ideas), so opening sends nothing more.
    assert.match(board, /useApi\(page \? workPath\(kind, brand, page\) : null\)/);
    assert.match(board, /const ownPage = archived \|\| page;\s*const own = useApi\(ownPage \? ideasPath\(brand, archived, page\) : null\);/);
});

test('the board shows the same cards as the old pages, so Done, Skip, New idea and Copy work the same', () => {
    assert.match(board, /<IdeaBank /);
    assert.match(board, /<WorkList /);
    assert.match(read('../src/components/instagramWork.jsx'), /export function WorkPage[^]*?return <WorkList /);
    assert.match(read('../src/components/instagramIdeas.jsx'), /export function IdeasPage[^]*?return <IdeaBank /);
});

test('an old address is rewritten in place to Content, keeping the open post, so Back is not doubled', () => {
    assert.match(view, /pageFor\(sp\.get\('tab'\), contentOn\)/);
    assert.match(view, /next\.set\('tab', 'content'\);\s*next\.set\('column', oldPage\);\s*setSp\(next, \{ replace: true \}\);/);
    assert.match(view, /const contentOn = !\(me\?\.pagesOff \?\? \[\]\)\.includes\('instagramContent'\);/);
    assert.match(view, /tab === 'content' \? <ContentPage /);
});

test('the board has four columns, two by two on a middle width and one under the other on a phone', () => {
    assert.match(css, /\.ig-board \{ display: grid; grid-template-columns: repeat\(4, minmax\(0, 1fr\)\);/);
    assert.match(css, /@container \(max-width: 1180px\) \{ \.ig-board \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \} \}/);
    assert.match(css, /@container \(max-width: 640px\) \{ \.ig-board \{ grid-template-columns: minmax\(0, 1fr\); \} \}/);
});

test('every list the server pages takes its page size from the answer; no 50-row pages are left', () => {
    for (const name of ['Work', 'Ideas', 'Creators', 'Collabs']) {
        const src = read(`../src/components/instagram${name}.jsx`);
        assert.doesNotMatch(src, /const PAGE = 50/, name);
        assert.match(src, /foot=\{pageFoot\(\{ page, total: d\.total, size: d\.page_size, onPage: setPage \}\)\}/, name);
    }
});

test('a list that fits on one page gets no footer at all, not an empty strip', () => {
    // A card draws its footer whenever `foot` is set, so the pager must hand back null, not an element that draws nothing.
    const work = read('../src/components/instagramWork.jsx');
    assert.match(work, /export function pageFoot\(\{ page, total, size, onPage \}\) \{\r?\n\s*const last = lastPage\(total, size\);\r?\n\s*if \(!last\) return null;/);
    assert.doesNotMatch(work, /<PageFoot/);
});

test('a save in any column, on any page, reloads the whole board, so a finished step shows in the next column', () => {
    assert.equal((board.match(/reloadBoard=\{board\.reload\}/g) ?? []).length, 2, 'ideas and work columns');
    assert.equal((board.match(/const saved = \(\) => \{ if \((?:ownPage|page)\) own\.reload\(\); reloadBoard\(\); \};/g) ?? []).length, 2);
    assert.match(read('../src/components/instagramWork.jsx'), /const saved = onSaved \?\? q\.reload;[^]*onSaved=\{saved\}/);
    assert.match(read('../src/components/instagramIdeas.jsx'), /const saved = onSaved \?\? q\.reload;[^]*setEditing\(null\); saved\(\);/);
});

test('the long lists read whole show 15 rows a page', () => {
    const paged = (name) => (read(`../src/components/instagram${name}.jsx`).match(/<Paged rows=\{[^}]+\} size=\{IG_ROWS\}/g) ?? []).length;
    assert.equal(paged('Today'), 3, 'Today: the groups (both looks) and the creator reminders');
    assert.equal(paged('Calendar'), 1, 'the list view');
    assert.equal(paged('Collabs'), 1, "the results' creator table");
    assert.equal(paged('Creators'), 2, "a creator's gift rounds and history");
    assert.equal(paged('Post'), 1, "a post's history");
});
