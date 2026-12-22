// Run with: node --test tests/instagram-content.test.mjs   (from the frontend folder; no packages needed)
// Instagram > Content (owner, 21 Dec 2026; docs/plans/instagram-content-board.md): one board for Ideas, Script,
// Shoot & edit and Verification, and 15 rows a page on every long Instagram list. The server's paging and the combined
// read are pinned in the backend tests (tests/unit/instagram/test_service.py); these pin how the screens use them.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import {
    CONTENT_COLUMNS, IG_ROWS, PAGE_TABS, engineStatus, focusFacts, lastPage, needsProducts, nextIdeas, pageFor, planOf, stepHref,
} from '../src/lib/instagram.js';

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

// This week's ideas (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md, part A).
const engine = read('../src/components/instagramEngine.jsx');
const week = (over) => ({ running: false, ready: true, error: null, left_out: 0, finished_at: '2026-12-21T03:00:00Z', ideas: [], ...over });

test("the ideas' line says what a person should know next", () => {
    assert.match(engineStatus(week({ running: true, error: 'x' })), /Reading US trends/);
    assert.match(engineStatus(week({ ready: false, error: 'No money' })), /did not finish.*Updates/);
    assert.match(engineStatus(week({ ready: false, cannot_read: 'No brand guide' })), /is waiting.*Updates/);
    assert.match(engineStatus(week({ cannot_read: 'No money' })), /to decide/, 'a finished week is not waiting');
    assert.match(engineStatus(week({ ready: false })), /every Monday at 8:00, India time/);
    assert.match(engineStatus(week({ ideas: [1, 2], left_out: 3 })), /^2 to decide .* 3 left out by the checks$/);
    assert.doesNotMatch(engineStatus(week()), /left out/, 'nothing left out is not mentioned');
});

test("this week's ideas come with the board's one request and only when the server sends them", () => {
    assert.match(board, /ideas\.data\?\.engine \? <WeekIdeas /);
    assert.doesNotMatch(engine, /useApi\(/);
    assert.match(engine, /if \(!watching\) return undefined;/, 'nothing is asked again while no read runs and no script is being written');
});

test('spending asks first with the cost, and approving sends the day and version the person saw', () => {
    assert.match(engine, /costs up to \$\{cost\.toFixed\(2\)\}/);
    assert.match(engine, /\/approve`, \{ publish_day: idea\.proposed_day, version: idea\.version \}/);
    assert.match(engine, /\{ suggestion: text, proposed_day: idea\.proposed_day, version: idea\.version \}/, 'a suggestion keeps the day shown');
    assert.match(engine, /\/pass`, \{ reason: text, version: idea\.version \}/);
});

test('a person who cannot press Read now is still told why the read waits', () => {
    assert.match(engine, /!engine\.ready && !engine\.error \? engine\.cannot_read/);
    assert.match(engine, /\{waiting \? <Notice [^>]*>\{waiting\}/);
});

test('new ideas arriving do not close a dialog somebody is typing in', () => {
    const card = engine.slice(engine.indexOf('function WeekIdea('), engine.indexOf('function IdeaDialog('));
    assert.doesNotMatch(card, /<(ChangeIdea|OneBox|IdeaDialog)/, 'the dialogs belong to the list, not to a card');
    assert.match(board, /if \(board\.error && !ideas\.data\?\.engine\) return <IgError/, 'nor does one lost refresh');
    assert.match(board, /const lastRead = \{ \.\.\.board, error: null \};/);
    assert.doesNotMatch(board, /partOf\(board/, 'no column takes over the error of a lost refresh');
    assert.match(engine, /\{open \? <IdeaDialog open=\{open\}/);
});

test('a source is only ever a link to an https page, opened without handing over this one', () => {
    assert.match(engine, /s\.url\?\.startsWith\('https:\/\/'\)/);
    assert.match(engine, /rel="noopener noreferrer nofollow"/);
    assert.doesNotMatch(engine, /dangerouslySetInnerHTML/);
});

// The month's focus and balanced days (owner, 22 Dec 2026; docs/plans/instagram-content-planner-fixes.md, phase A).
const focusBox = read('../src/components/instagramFocus.jsx');
const focusOf = (over) => ({ month: '2027-02', coming: '', products: [], posts_a_week: null, version: 0, ...over });

test('the ideas line tells a rewrite, a failed rewrite and a week that needed nothing apart', () => {
    assert.match(engineStatus(week({ running: true, rewriting: true })), /^Writing one store’s ideas again/);
    assert.match(engineStatus(week({ error: 'busy' })), /not written again.*Updates/);
    assert.match(engineStatus(week({ studied: false })), /No new ideas were needed.*Updates/);
    assert.match(engineStatus(week({ studied: false, ideas: [1] })), /^1 to decide/, 'ideas still waiting are counted');
});

test('a focus shows only what is filled in, and nought posts a week is a real answer', () => {
    assert.deepEqual(focusFacts(focusOf()), []);
    assert.deepEqual(focusFacts(focusOf({ posts_a_week: 0 })), [['Posts to film a week', '0']]);
    const full = focusFacts(focusOf({ coming: 'New quilts', products: [{ id: 'a', title: 'Vine' }, { id: 'b', title: 'Fern' }] }));
    assert.deepEqual(full, [['What is coming', 'New quilts'], ['Products to push', 'Vine · Fern']]);
});

test('words without a product ask for one, products alone do not', () => {
    assert.equal(needsProducts(focusOf({ coming: 'New quilts' })), true);
    assert.equal(needsProducts(focusOf({ coming: '  ' })), false);
    assert.equal(needsProducts(focusOf({ coming: 'New quilts', products: [{ id: 'a' }] })), false);
    assert.equal(needsProducts(focusOf({ products: [{ id: 'a' }] })), false);
});

test('a store says which days its next ideas are for, or why there are none', () => {
    const next = { reading: '2027-01-04', days: ['2027-01-18', '2027-01-26'], why_not: '' };
    assert.match(nextIdeas(next), /for 2 days: .*18.* to .*26/);
    assert.match(nextIdeas({ ...next, days: ['2027-01-18'] }), /for 1 day: [^:]*18[^:]*\.$/);
    assert.equal(nextIdeas({ ...next, days: [], why_not: 'Planned to 31 January.' }), 'Planned to 31 January.');
});

test('an idea names the plan it rests on; the plan is words, never a link', () => {
    assert.equal(planOf([{ kind: 'trend', title: 'x' }, { kind: 'plan', title: 'Your plan for February' }]), 'Your plan for February');
    assert.equal(planOf(undefined), '');
});

test('the focus asks nothing itself, saves the version it was read at, and asks before spending', () => {
    assert.doesNotMatch(focusBox, /useApi\(/, 'its data comes with the board');
    assert.match(focusBox, /version: focus\.version, \.\.\.draft/);
    assert.match(focusBox, /costs up to \$\{budget\.ideas_usd\.toFixed\(2\)\}/);
    assert.match(board, /engine\?\.available \? <MonthFocus /);
});

test('an open focus dialog keeps the month and version it was opened with, whatever a refresh brings', () => {
    assert.match(focusBox, /onOpen\(\{ kind: 'focus', brand, focus \}\)/, 'the focus is copied when the dialog opens');
    assert.match(focusBox, /<FocusForm brand=\{open\.brand\} focus=\{open\.focus\}/);
    assert.equal(focusBox.match(/<FocusForm /g).length, 1);
    const stores = focusBox.slice(focusBox.indexOf('function StoresFocus'), focusBox.indexOf('function FocusForm'));
    assert.doesNotMatch(stores, /<(FocusForm|WriteAgain|Dialog)/, 'a refresh without the focus would close it');
});

test('an idea too late for its day offers Change, not Approve', () => {
    assert.match(engine, /\{tooLate \? null : <Button [^>]*onClick=\{approve\}/);
    assert.match(engine, /variant=\{tooLate \? 'primary' : undefined\} icon="edit"/);
});

test('a suggested week is offered only for an empty week and only while the server sends one', () => {
    const series = read('../src/components/instagramWeekSeries.jsx');
    assert.match(series, /rows\.length \|\| !suggested\.length \? null : <Button .*>Start with a suggested week/);
    assert.match(series, /suggested=\{suggested \?\? \[\]\}/);
});
