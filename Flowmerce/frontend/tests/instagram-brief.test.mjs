// Run with: node --test tests/instagram-brief.test.mjs   (from the frontend folder; no packages needed)
// Instagram > Edit brief on a Reel (owner, 22 Dec 2026; docs/plans/instagram-edit-brief.md). The brief and its rules are
// the server's, pinned in tests/unit/instagram/test_brief*.py; these pin the box: where it shows, what stops the button,
// what is sent, and that nobody without the right to change can spend money. Made-up data only.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { routes, seedBriefs, briefMark } from '../src/demo/modules/instagramBrief.js';
import { askBody, briefFileName, briefLine, changeBody, chosenClips, clipsProblem, hasBriefBox, isOpen, progressText, realSeconds, sizeText } from '../src/lib/instagramBrief.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const box = read('../src/components/instagramBrief.jsx').replaceAll('\r\n', '\n');
const stage = read('../src/components/instagramPostStage.jsx');
const css = read('../src/app/globals.css');
const reel = { edit_brief: {}, post: { format: 'reel', archived: false } };
const limits = { clips: [3, 40], gigabytes: 3 };
const clips = (n, size = 1) => Array.from({ length: n }, (_, i) => ({ id: `id:${i}`, name: `${i}.mov`, size, hash: `h${i}` }));

test('the box is for a Reel in the calendar, and only while the server sends it', () => {
    assert.ok(hasBriefBox(reel), 'an empty answer means no brief yet');
    assert.equal(hasBriefBox({ post: reel.post }), false, 'switched off');
    assert.equal(hasBriefBox({ ...reel, post: { format: 'carousel' } }), false);
    assert.equal(hasBriefBox({ ...reel, post: { format: 'reel', archived: true } }), false);
});

test('the panel shows it at Shoot and Editing, the full post always', () => {
    assert.match(stage, /BRIEF_STAGES\.includes\(stage\) && hasBriefBox\(page\) \? <EditBrief/);
    assert.match(stage, /\{hasBriefBox\(page\) \? <EditBrief/);
});

test('the closed line says where the brief stands', () => {
    assert.deepEqual(briefLine({}), ['Not written yet', 'neutral']);
    assert.deepEqual(briefLine({ version: 2, state: 'ready' }), ['Version 2 ready', 'ok']);
    assert.equal(briefLine({ version: 1, state: 'queued' })[0], 'Being written');
    assert.equal(briefLine({ version: 1, state: 'running' })[0], 'Being written');
    assert.equal(briefLine({ version: 1, state: 'failed' })[0], 'Stopped');
    assert.equal(progressText({ state: 'running', step: 'watching the clips' }), 'watching the clips…');
    assert.equal(isOpen(undefined), false);
});

test('3 to 40 clips and at most 3 GB', () => {
    assert.match(clipsProblem(clips(2), limits), /Tick 3 to 40 clips \(2 now\)/);
    assert.equal(clipsProblem(clips(3), limits), '');
    assert.equal(clipsProblem(clips(40), limits), '');
    assert.match(clipsProblem(clips(41), limits), /41 now/);
    assert.equal(clipsProblem(clips(3, 1024 ** 3), limits), '', 'exactly 3 GB');
    assert.match(clipsProblem(clips(4, 1024 ** 3), limits), /4\.0 GB: at most 3 GB/);
});

test('an unticked clip is not sent, and no link is', () => {
    const chosen = chosenClips(clips(4).map((c) => ({ ...c, url: 'https://secret' })), ['id:1']);
    const body = askBody({ id: 'x', folder: 1, chosen, confirmed: true, seconds: 20, bpm: 100, note: ' hi ' });
    assert.deepEqual(body.clips, [{ id: 'id:0', hash: 'h0' }, { id: 'id:2', hash: 'h2' }, { id: 'id:3', hash: 'h3' }]);
    assert.equal(body.note, 'hi');
    assert.equal(JSON.stringify(body).includes('secret'), false);
});

test('a change names a length only when one is picked', () => {
    assert.deepEqual(changeBody({ id: 'x', change: ' pink first ', seconds: 0 }), { id: 'x', change: 'pink first' });
    assert.deepEqual(changeBody({ id: 'x', change: '', seconds: 15 }), { id: 'x', change: '', seconds: 15 });
});

test('the real length, sizes and file name', () => {
    const options = { lengths: [{ seconds: 20, bpm: 100, real_seconds: 19.2 }] };
    assert.equal(realSeconds(options, 20, 100), 19.2);
    assert.equal(sizeText(10), '1 MB');
    assert.equal(sizeText(1.5 * 1024 ** 3), '1.5 GB');
    assert.equal(briefFileName('Hand block / digital: what’s new?', 2), 'edit-brief-hand-block-digital-what-s-new-v2.md');
    assert.equal(briefFileName('गुलाबी', 1), 'edit-brief-reel-v1.md');
});

test('nothing is sent until a person confirms, and another tick asks again', () => {
    assert.match(box, /useState\(false\);\n    const \[busy, send\] = useAsk/);
    assert.match(box, /disabled=\{!confirmed \|\| !!problem \|\| !found\}/);
    assert.match(box, /const pick = \(change\) => \{ change\(\); setConfirmed\(false\); \}/);
    assert.match(box, /onLeft=\{\(ids\) => pick\(/);
    assert.match(box, /Everyone in these clips is an adult who agreed to be filmed, and nothing private is shown\./);
});

test('the clip folder is listed only once the form is unfolded, and can be listed again', () => {
    assert.match(box, /const \[seen, setSeen\] = useState\(false\);/);
    assert.match(box, /\{seen \? <div style=\{\{ marginTop: 10 \}\}>\{form\(\)\}<\/div> : null\}/);
    assert.match(box, /onReload=\{\(\) => pick\(clips\.reload\)\}/); // the confirmation is asked again
});

test('View only people get no button that spends money', () => {
    assert.match(box, /const canAsk = canChange && !writing;/);
    assert.match(box, /\{canAsk \? <NewBrief/);
    assert.match(box, /\{canAsk && id === newest\.id \? <Change/);
    assert.match(box, /\{canChange \? <span><Button size="sm" icon="refresh"/);
});

test('it looks again only while a brief is being written, and stops when closed', () => {
    assert.match(box, /if \(!writing\) return undefined;/);
    assert.match(box, /return \(\) => clearTimeout\(timer\)/);
});

test('paper shows the edit brief alone, a narrow box shows cards', () => {
    assert.match(css, /body:has\(> \.ig-eb-paper\) > \.ig-brief:not\(\.ig-eb-paper\) \{ display: none; \}/);
    assert.match(css, /\.t\.ig-eb-t td::before \{ content: attr\(data-label\)/);
    assert.match(box, /data-label=\{head\[k\]\}><div>/);
});

test('only an action that lands on a beat is bold on the screen', () => {
    assert.match(box, /\{m\.beat \? <b>\{m\.text\}<\/b> : m\.text\}/);
});

test('the demo writes a brief in two looks, in the server\'s shape', () => {
    const posts = Array.from({ length: 6 }, (_, i) => ({ id: `p${i}`, title: `T${i}`, format: 'reel', assets: [] }));
    seedBriefs(posts);
    const db = { instagram: { posts } };
    const call = (method, path, extra) => routes.find(([m, p]) => m === method && p === path)[2]({ params: { id: 'p2' }, body: {}, db, ...extra });
    const look = () => call('GET', '/instagram/posts/:id/edit-brief');
    assert.deepEqual(briefMark(posts[2]), { edit_brief: {} });
    assert.throws(() => call('POST', '/instagram/posts/:id/edit-brief', { body: { id: 'b' } }), /adult who agreed/);
    const body = { id: 'b', confirmed: true };
    call('POST', '/instagram/posts/:id/edit-brief', { body });
    call('POST', '/instagram/posts/:id/edit-brief', { body });
    assert.equal(look().versions[0].state, 'running');
    const page = look();
    assert.deepEqual([page.versions.length, page.brief.version], [1, 1]);
    // Every row the screen draws is one the server sends (backend brief_layout.rows).
    const layout = read('../../src/flowmerce/modules/instagram/brief_layout.py');
    for (const key of [...Object.keys(page.brief.rows), ...Object.keys(page.brief.rows.shots[0]), ...Object.keys(page.brief.rows.shots[0].moments[0]), ...Object.keys(page.brief.rows.music)])
        assert.ok(layout.includes(`"${key}"`), key);
});
