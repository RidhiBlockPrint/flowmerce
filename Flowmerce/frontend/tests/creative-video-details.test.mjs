// Run with: node --test tests/creative-video-details.test.mjs   (from the frontend folder; no packages needed)
// Creative > what happens in an ad's video (owner, 22 Dec 2026): the button and line on a Winners card, what a reading
// costs, who may press, and that nothing is read or paid before a person asks.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { clock, leftLine, notesButton, readCost, videoChangeable } from '../src/lib/creativeVideoDetails.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const box = read('../src/components/creativeVideoDetails.jsx');
const winners = read('../src/components/creativeWinners.jsx');
const brief = read('../src/components/creativeBrief.jsx');

test('times read as on a player', () => {
    assert.deepEqual([0, 7.9, 60, 75.4].map(clock), ['0:00', '0:07', '1:00', '1:15']);
});

test('the button says the next step', () => {
    assert.equal(notesButton(null), 'Find its video');
    assert.equal(notesButton({ state: 'file', opening: null }), 'Read its video');
    assert.equal(notesButton({ state: 'reading', opening: 'x' }), 'Google is watching…');
    assert.equal(notesButton({ state: 'ready', opening: 'x', checked: false }), 'Check what happens in it');
    assert.equal(notesButton({ state: 'ready', opening: 'x', checked: true }), 'What happens in it');
});

test('what was on screen where viewers left, marked until a person checked it', () => {
    const left = { from: 5, to: 10, seen: ['A table is set.', 'The logo.'] };
    assert.equal(leftLine({ left, checked: false }), 'On screen at 0:05–0:10: A table is set. The logo. (not checked)');
    assert.equal(leftLine({ left, checked: true }), 'On screen at 0:05–0:10: A table is set. The logo.');
    assert.equal(leftLine({ left: null }), null);
    assert.equal(leftLine(null), null);
});

test('the cost is said before the button, and a full week stops it', () => {
    const budget = { spentUsd: 2.9, limitUsd: 3, videoUsd: 0.1 };
    assert.deepEqual(readCost(budget), { fits: true, line: 'Costs at most $0.10. $2.90 of $3.00 used this week.' });
    const full = readCost({ ...budget, spentUsd: 2.95 });
    assert.equal(full.fits, false);
    assert.match(full.line, /limit is used.*Monday/);
    assert.match(box, /disabled=\{locked \|\| !readable\} onClick=\{\(\) => send\(\{ read: true \}\)\}/);
});

test('only full Creative access changes a video', () => {
    assert.equal(videoChangeable(undefined), true);
    assert.equal(videoChangeable({ creative: 'full' }), true);
    assert.equal(videoChangeable({ creative: 'view' }), false);
    assert.equal(videoChangeable({ creators: 'full' }), false);
});

test('Winners asks for a video only when its box is open, and the box looks again only while Google watches', () => {
    assert.match(winners, /\{watching \? <VideoNotes/);
    assert.match(winners, /onVideo=\{d\.videoDetails \? setWatching : null\}/);
    assert.match(box, /if \(!watching\) return undefined;/);
    assert.match(box, /clearInterval\(timer\)/);
});

test('a brief shows the shots and whether they were checked', () => {
    assert.match(brief, /\{c\.video \? <Card title="The original, shot by shot" actions=\{<CheckedPill checked=\{c\.video\.checked\}\/>\}>/);
});
