// Run with: node --test tests/instagram-script.test.mjs   (from the frontend folder; no packages needed)
// A post's script and shot plan (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md, part B). What the server
// writes, checks and stores is pinned in tests/unit/instagram/test_script*.py; these pin the screen's own rules.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { historyText, peekFields, sectionFields } from '../src/lib/instagram.js';
import { addRow, asSeen, changeRow, closedByGoodToShoot, earlierText, earlyBoxes, emptyRow, hiddenBoxes, moveRow, placeOf, planFields, planSize, planStatus, problemsOf, removeRow, rowLines, rowTitle, secondsOf, splitChanges, withSeconds, withAngles } from '../src/lib/instagramScript.js';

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

const PLANNED = { available: true, state: 'ready', counts: true, boxes: ['hook', 'script', 'shot_list', 'voiceover', 'on_screen_text', 'props'] };
const PACK = { available: true, boxes: { caption: 'caption', hashtags: 'hashtags' } };
/** The Script stage of a Reel as the panel draws it: the plan's boxes are gone, these are asked for. */
const atScript = (post = {}, page = {}) => {
    const p = { format: 'reel', ...post };
    const asked = peekFields('script', p).ask.filter((f) => !PLANNED.boxes.includes(f));
    return earlyBoxes('script', asked, { post: p, script: PLANNED, pack: PACK, ...page }, {});
};

test('with a plan the Script step keeps the caption open, folds the optional boxes and leaves hashtags to the pack', () => {
    assert.deepEqual(atScript(), { open: ['caption'], more: ['cta', 'pinned_comment', 'story_frames'], later: ['hashtags'] });
    assert.deepEqual(atScript({}, { script: { ...PLANNED, counts: false, state: 'writing' } }).open, ['caption'], 'already while it is written');
});

test('a box with words never disappears', () => {
    const words = { cta: 'Tap the link', hashtags: '#ours', pinned_comment: 'Which print?', story_frames: [{ text: 'One' }] };
    assert.deepEqual(atScript(words), { open: ['caption', 'cta', 'hashtags', 'pinned_comment', 'story_frames'], more: [], later: [] });
    assert.deepEqual(atScript({ cta: 'Tap the link' }).more, ['pinned_comment', 'story_frames'], 'the empty ones stay folded');
    assert.deepEqual(atScript({ cta: '  ', story_frames: [] }).more, ['cta', 'pinned_comment', 'story_frames'], 'blanks are no words');
});

test('no box is lost: what is asked for is open, folded or waits for the pack', () => {
    for (const format of ['reel', 'carousel', 'image', 'story']) {
        const post = { format };
        const fields = sectionFields('script', post);
        const { open, more, later } = earlyBoxes('script', fields, { post, script: PLANNED, pack: PACK }, {});
        assert.deepEqual([...open, ...more, ...later].sort(), [...fields].sort(), format);
    }
});

test('without a plan, at another step, or while the engine is off, every box stays open', () => {
    const fields = ['caption', 'cta', 'hashtags', 'pinned_comment', 'story_frames'];
    const all = { open: fields, more: [], later: [] };
    const post = { format: 'reel' };
    for (const script of [undefined, { available: false }, { ...PLANNED, counts: false }]) assert.deepEqual(earlyBoxes('script', fields, { post, script, pack: PACK }, {}), all);
    assert.deepEqual(earlyBoxes('editing', fields, { post, script: PLANNED, pack: PACK }, {}), all);
});

test('hashtags stay on screen when no pack will write them', () => {
    for (const pack of [undefined, { available: false }]) assert.ok(atScript({}, { pack }).open.includes('hashtags'));
});

test('a box somebody typed in stays where it stood, whatever is saved, written or withdrawn meanwhile', () => {
    const fields = ['caption', 'cta', 'hashtags'];
    const page = { post: { format: 'reel' }, script: PLANNED, pack: PACK };
    const none = { ...page, script: { ...PLANNED, counts: false, state: 'failed' } };
    const saved = { ...page, post: { format: 'reel', cta: 'Tap', hashtags: '#ours' } };
    assert.equal(placeOf('cta', page), 'more');
    assert.equal(placeOf('hashtags', page), 'more', 'typed on the full post, where early hashtags are in the fold');
    assert.equal(placeOf('cta', none), 'open');
    assert.equal(placeOf('cta', saved), 'open');
    const inFold = { cta: placeOf('cta', page), hashtags: placeOf('hashtags', page) };
    for (const now of [page, none, saved]) assert.deepEqual(earlyBoxes('script', fields, now, inFold).more, ['cta', 'hashtags']);
    const outside = { cta: placeOf('cta', none), hashtags: placeOf('hashtags', none) };
    for (const now of [page, none, saved]) assert.deepEqual(earlyBoxes('script', fields, now, outside).open, fields);
});

test('the panel and the full post both go by every box typed in, not by what differs right now', () => {
    assert.match(panel, /const holds = fields\.some\(\(field\) => field in touched\)/);
    assert.match(panel, /open=\{holds \|\| undefined\}/);
    assert.match(panel, /onClick=\{holds \? \(e\) => e\.preventDefault\(\)/);
    assert.match(panel, /const shared = \{[^}]*touched \}/);
    assert.match(panel, /<SectionBoxes [^>]*touched=\{touched\}/);
    assert.match(panel, /k in t \? t : \{ \.\.\.t, \[k\]: placeOf\(k, page\) \}/, 'kept from the first letter on');
    assert.equal([...panel.matchAll(/<MoreWords [^\n]*touched=\{touched\}/g)].length, 2);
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
    assert.match(part, /About \$\$\{script\.write_usd\.toFixed\(2\)\} of Claude/);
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

// Gemini's script as plain text (owner, 24 Dec 2026; docs/plans/instagram-gemini-script.md).
test('the camera angles stand right under the script at the Script step, only for a Gemini script', () => {
    const asked = peekFields('script', { format: 'reel' }).ask;
    const seen = withAngles(asked, 'script', { as_text: true });
    assert.equal(seen[seen.indexOf('script') + 1], 'shot_list');
    assert.equal(seen.length, asked.length + 1);
    assert.deepEqual(withAngles(asked, 'script', { as_text: false }), asked);
    assert.deepEqual(withAngles(asked, 'script', undefined), asked, 'switched off: as before');
    assert.deepEqual(withAngles(['shot_list', 'props'], 'shoot', { as_text: true }), ['shot_list', 'props']);
    assert.deepEqual(withAngles(['script', 'shot_list'], 'script', { as_text: true }), ['script', 'shot_list'], 'never twice');
    assert.match(panel, /withAngles\(all\.ask, stage, page\.script\)/);
});

test('a post box is as tall as its words, so a shot list is read without scrolling in one line', () => {
    assert.match(panel, /<textarea className="input ig-words"/);
    assert.match(css, /textarea\.input\.ig-words \{ field-sizing: content; height: auto;/);
});

test('asking Gemini for a change needs words, so an empty press never costs money', () => {
    assert.match(part, /const changing = \(script\.counts \|\| \(script\.as_text && script\.next_is_rewrite\)\) && !script\.error;/);
    assert.match(part, /disabled=\{!!save\.busy \|\| \(changing && !ask\.trim\(\)\)\}/);
});

test('the button names Google Gemini and its price while Gemini writes', () => {
    assert.match(part, /script\.as_text \? `At most \$\$\{script\.write_usd\.toFixed\(2\)\} of Google Gemini`/);
    assert.match(part, /script\.as_text && !script\.plan \? script\.notes\.map/);
});
