// Run with: node --test tests/instagram-script.test.mjs   (from the frontend folder; no packages needed)
// A post's script and shot plan (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md, part B). What the server
// writes, checks and stores is pinned in tests/unit/instagram/test_script*.py; these pin the screen's own rules.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { historyText } from '../src/lib/instagram.js';
import { addRow, asSeen, changeRow, closedByGoodToShoot, earlierText, emptyRow, hiddenBoxes, moveRow, planFields, planSize, planStatus, problemsOf, removeRow, rowLines, rowTitle, secondsOf, splitChanges, withSeconds } from '../src/lib/instagramScript.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const panel = read('../src/components/instagramPostStage.jsx');
const part = read('../src/components/instagramScript.jsx');
const engine = read('../src/components/instagramEngine.jsx');
const css = read('../src/app/globals.css');
const overlays = read('../src/components/overlays.jsx');

const REEL = { row_name: 'Shot', timed: true, fields: [{ key: 'camera', label: 'Camera' }, { key: 'action', label: 'What happens' }, { key: 'words', label: 'On-screen words' }, { key: 'voice', label: 'Spoken words' }] };
const FRAME = { ...REEL, row_name: 'Frame', timed: false };
const shot = (from, to, action = 'Hands lay the cloth') => ({ from, to, action, camera: 'Eye height', words: '', voice: 'It softens', products: [{ id: 'vine', title: 'Vine Cloth' }] });
const PLAN = { big_idea: 'One cloth', length: 9, rows: [shot(0, 3, 'first'), shot(3, 6, 'second'), shot(6, 9, 'third')] };
const told = (plan) => plan.rows.map((r) => r.action);

test('the plan stands in for the boxes it fills only while it counts or is being written', () => {
    const script = { available: true, state: 'ready', counts: true, boxes: ['hook', 'script'] };
    assert.deepEqual(planFields(script), ['hook', 'script']);
    assert.deepEqual(planFields({ ...script, counts: false }), [], 'words changed by hand: the boxes are shown again');
    assert.deepEqual(planFields({ ...script, counts: false, state: 'writing' }), ['hook', 'script']);
    assert.deepEqual(planFields({ available: false }), []);
    assert.deepEqual(planFields(undefined), [], 'content engine off: the panel is as before');
});

test("a Story's frames ask to be read, a Reel's script, until somebody says it is good to shoot", () => {
    assert.equal(planStatus({ form: REEL }).word, 'Script to read');
    assert.equal(planStatus({ form: FRAME }).word, 'Frames to read');
    assert.equal(planStatus({ form: FRAME, good_at: '2026-12-22T05:00:00Z' }).word, 'Good to shoot');
});

test('one button closes the script: Good to shoot while a plan waits, Done otherwise', () => {
    assert.equal(closedByGoodToShoot('script', { counts: true }), true);
    assert.equal(closedByGoodToShoot('idea', { counts: true }), true);
    assert.equal(closedByGoodToShoot('shoot', { counts: true }), false);
    assert.equal(closedByGoodToShoot('script', { counts: true, good_at: 'x' }), false, 'sent back after Good to shoot: Done is there');
    assert.equal(closedByGoodToShoot('script', { counts: false }), false);
    assert.equal(closedByGoodToShoot('script', undefined), false);
    assert.match(panel, /closedByGoodToShoot\(stage, page\.script\) \? null/);
});

test('a shot is named with its seconds, a frame without', () => {
    assert.equal(rowTitle(REEL, shot(3, 9), 1), 'Shot 2 · 3-9 s');
    assert.equal(rowTitle(FRAME, shot(0, 0), 0), 'Frame 1');
    assert.equal(planSize(REEL, PLAN), '3 shots, 9 s');
    assert.equal(planSize(FRAME, { rows: [shot(0, 0)] }), '1 frame');
});

test('the editor reads the words first, the camera last; empty fields are left out', () => {
    const labels = (cut) => rowLines(REEL, shot(0, 3), cut).map(([label]) => label);
    assert.deepEqual(labels(false), ['Camera', 'Spoken words', 'Products']);
    assert.deepEqual(labels(true), ['Spoken words', 'Camera', 'Products']);
});

test('problems stand beside their own shot', () => {
    const script = { problems: [{ key: 'a', row: 0 }, { key: 'b', row: null }, { key: 'c', row: 2 }] };
    assert.deepEqual(problemsOf(script, 0).map((p) => p.key), ['a']);
    assert.deepEqual(problemsOf(script, null).map((p) => p.key), ['b']);
    assert.deepEqual(problemsOf(script, 1), []);
});

test('a row is changed, moved, added and removed in a copy', () => {
    const before = JSON.stringify(PLAN);
    assert.deepEqual(told(changeRow(PLAN, 1, shot(3, 6, 'new'))), ['first', 'new', 'third']);
    assert.deepEqual(told(moveRow(PLAN, 0, 1)), ['second', 'first', 'third']);
    assert.deepEqual(told(moveRow(PLAN, 2, -1)), ['first', 'third', 'second']);
    assert.equal(moveRow(PLAN, 0, -1), PLAN, 'the first shot cannot move up');
    assert.equal(moveRow(PLAN, 2, 1), PLAN);
    assert.deepEqual(told(removeRow(PLAN, 0)), ['second', 'third']);
    assert.deepEqual(told(addRow(PLAN, 2, shot(0, 3, 'last'))), ['first', 'second', 'third', 'last']);
    assert.equal(JSON.stringify(PLAN), before);
});

test('seconds are edited as a length', () => {
    assert.equal(secondsOf(shot(3, 9)), 6);
    assert.deepEqual([withSeconds(shot(3, 9), 4).from, withSeconds(shot(3, 9), 4).to], [3, 7]);
    assert.equal(secondsOf(emptyRow(REEL)), 3);
    assert.equal(secondsOf(emptyRow(FRAME)), 0);
    assert.equal(emptyRow(REEL).voice, '');
});

test('earlier versions and history read as sentences', () => {
    assert.equal(earlierText({ plan: PLAN }, REEL), '3 shots, 9 s: One cloth');
    assert.equal(earlierText({ words: { on_screen_text: 'x', hook: 'y' } }, REEL), 'Words written by hand: on screen text, hook');
    assert.equal(historyText({ change: { plan: 'written' } }, []), 'Shot plan: written');
    assert.equal(historyText({ change: { plan: 'good to shoot' } }, []), 'Good to shoot');
});

test('the panel draws the plan once and leaves out the boxes it fills, on screen and on paper', () => {
    assert.match(panel, /besidePack\(list\.filter\(\(f\) => !inPlan\.includes\(f\)\)/);
    assert.match(panel, /const drawnApart = \[\.\.\.inPlan, /);
    assert.match(panel, /sectionFields\(stage, p\)\.filter\(\(f\) => !drawnApart\.includes\(f\)\)/);
    assert.match(panel, /!inPlan\.includes\(key\) && draft\[key\]/);
    assert.match(panel, /stage === 'script' \? <ScriptPart/);
});

test('only typed words are held, so a finished script shows up and is never wiped by a blank draft', () => {
    assert.match(panel, /const draft = \{ \.\.\.postDraft\(p, zone\), \.\.\.typed \};/);
    assert.match(panel, /filter\(\(\[k, v\]\) => held\.includes\(k\) \|\| v !== sent\[k\]\)/, 'words typed while saving stay');
});

test('a new date or a failed re-read never takes typed words away', () => {
    assert.match(panel, /<StagePost key=\{q\.data\.post\.id\} /, 'the panel is not built anew when the date changes');
    assert.match(part, /open && page\.script\?\.available === false \? lastRead : page\.script/);
});

test('moving a shot or adding one after it keeps what was typed in it', () => {
    assert.match(part, /const edited = changeRow\(plan, at, changed\);/);
    assert.match(part, /moveRow\(edited, at, -1\)/);
    assert.match(part, /moveRow\(edited, at, 1\)/);
    assert.match(part, /setPlan\(edited\); setAdding\(true\)/);
});

test('writing asks first with its cost and every press sends the version read', () => {
    assert.match(part, /About \$\{script\.write_usd\.toFixed\(2\)\} of Claude/);
    assert.match(part, /\{ version: script\.version, \.\.\.body \}/);
    assert.match(part, /press\('write', \{ ask, use_my_words: rebuild \}/);
    assert.equal((part.match(/press\('write'/g) ?? []).length, 1, 'one place spends money');
});

test("a dialog saves on the plan it was opened with, never an older plan over somebody's newer one", () => {
    const saves = [...part.matchAll(/press\('save', (.*)/g)].map(([, sent]) => sent);
    const inDialogs = saves.filter((sent) => /plan: (next|\{ \.\.\.plan, \.\.\.draft \})/.test(sent));
    assert.equal(inDialogs.length, 2);
    for (const sent of inDialogs) assert.match(sent, /version: opened\.version/);
    assert.match(part, /const \[opened\] = useState\(script\);/);
    assert.match(part, /outdated: opened\.version !== script\.version/);
    assert.equal((part.match(/outdated \? <OutdatedNote\/>/g) ?? []).length, 2);
});

test('words typed in a box the plan took over stay on screen, and the rest of the post can be saved', () => {
    const script = { available: true, state: 'writing', boxes: ['hook', 'script'] };
    assert.deepEqual(hiddenBoxes(script, ['hook', 'caption']), ['script']);
    assert.deepEqual(splitChanges({ hook: 'Mine', caption: 'Mine too' }, script), { free: { caption: 'Mine too' }, held: ['hook'] });
    assert.deepEqual(splitChanges({ hook: 'Mine' }, undefined), { free: { hook: 'Mine' }, held: [] }, 'content engine off: as before');
    assert.match(panel, /wordsToSend\(free\)/);
    assert.match(panel, /held\.includes\(k\) \|\| v !== sent\[k\]/);
});

test('a script being written is asked about again until it is there, in the panel and on Content', () => {
    assert.match(part, /if \(!writing\) return undefined;\s*const t = setInterval\(onReload, WRITING_MS\);\s*return \(\) => clearInterval\(t\);/);
    assert.match(engine, /scripts\.some\(\(s\) => s\.state === 'writing'\)/);
    assert.match(engine, /post\.no_script/, 'an approval whose script did not start says so');
});

test('people who may only view get no button that changes the plan', () => {
    for (const press of ["press('good'", "press('use-plan'", "press('put-away'"]) {
        for (const at of [...part.matchAll(new RegExp(press.replace(/[()']/g, '\\$&'), 'g'))]) {
            const before = part.slice(Math.max(0, at.index - 700), at.index);
            assert.match(before, /canChange/, `${press} stands behind canChange`);
        }
    }
});

test("the phone preview shows the words a viewer sees, not the team's shot labels", () => {
    const draft = { hook: 'x', on_screen_text: 'Shot 1 (0-3 s): One cloth' };
    const script = { counts: true, plan: { rows: [{ words: 'One cloth' }, { words: '' }, { words: 'Still here' }] } };
    assert.deepEqual(asSeen(draft, script), { hook: 'x', on_screen_text: 'One cloth\nStill here' });
    assert.equal(asSeen(draft, { ...script, counts: false }), draft);
    assert.equal(asSeen(draft, undefined), draft);
});

test('Escape closes the dialog on top and leaves the post under it open', () => {
    assert.match(overlays, /e\.preventDefault\(\);[^\n]*\n\s*closeRef\.current\(\);/);
    assert.match(overlays, /e\.key === 'Escape' && !e\.defaultPrevented && !document\.querySelector\('\.dialog'\)/);
});

test('the shoot view can be read and pressed on a phone', () => {
    const size = (rule) => Number(css.match(new RegExp(`\\${rule} \\{[^}]*font-size: (\\d+)px`))[1]);
    assert.ok(size('.ig-shoot') >= 16 && size('.ig-shoot-action') >= 20);
    assert.match(css, /\.ig-shoot-nav \.btn \{ min-height: 44px/);
});
