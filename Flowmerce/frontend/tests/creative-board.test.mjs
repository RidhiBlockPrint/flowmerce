// Run with: node --test tests/creative-board.test.mjs   (from the frontend folder; no packages needed)
// Creative Strategist > To make (owner, 22 Dec 2026): the words of the board, who may change it, no money on it, and few
// requests when it opens. The rules of moving a card are the server's (tests/unit/creative/test_board.py).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { boardChangeable, changeOf, dueNote, moveLabel, needsLine, openStage, PAGE, testNote } from '../src/lib/creativeBoard.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const board = read('../src/components/creativeBoard.jsx');
const brief = read('../src/components/creativeBrief.jsx');
const shell = read('../src/components/Shell.jsx');
const css = read('../src/app/creative/creative.css');

test('the due date says how late or how near, across a month end', () => {
    const today = '2026-12-31';
    assert.deepEqual(dueNote('2026-12-29', 'making', today), ['2 days late', 'crit']);
    assert.deepEqual(dueNote('2026-12-30', 'making', today), ['1 day late', 'crit']);
    assert.deepEqual(dueNote('2026-12-31', 'review', today), ['Due today', 'warn']);
    assert.deepEqual(dueNote('2027-01-01', 'brief', today), ['Due tomorrow', 'warn']);
    assert.deepEqual(dueNote('2027-01-02', 'brief', today), ['Due in 2 days', 'warn']);
    assert.deepEqual(dueNote('2027-01-03', 'brief', today), ['Due in 3 days', 'neutral']);
    assert.deepEqual(dueNote(null, 'brief', today), ['No due date', 'neutral']);
});

test('finished or dropped work is never late', () => {
    for (const stage of ['live', 'dropped'])
        for (const due of ['2026-01-01', null]) assert.equal(dueNote(due, stage, '2026-12-31'), null);
});

test('what a card needs reads as a sentence', () => {
    assert.equal(needsLine([]), '');
    assert.equal(needsLine(['an owner']), 'Needs an owner.');
    assert.equal(needsLine(['an owner', 'a due date', 'approved words']), 'Needs an owner, a due date and approved words.');
});

test('the board opens on the work nearest the end, else on the ideas', () => {
    const at = (...stages) => openStage(stages.map((stage) => ({ stage })));
    assert.equal(at('brief', 'review', 'making'), 'review');
    assert.equal(at('brief', 'making'), 'making');
    assert.equal(at('brief', 'live'), 'brief');
    assert.equal(at('live', 'dropped'), 'idea');
    assert.equal(at(), 'idea');
});

test('a move is named by what it does from where the card is', () => {
    assert.equal(moveLabel('brief', 'making'), 'Start making');
    assert.equal(moveLabel('review', 'making'), 'Send back to Making');
    assert.equal(moveLabel('dropped', 'brief'), 'Bring back');
    assert.equal(moveLabel('making', 'brief'), 'Back to Brief');
});

test('only My creatives at full changes the board; nobody signed in changes everything', () => {
    assert.ok(boardChangeable(undefined));
    assert.ok(boardChangeable({ creators: 'full' }));
    assert.ok(!boardChangeable({ creators: 'view', creative: 'view' }));
});

test('every save sends the state on screen, so newer work is not overwritten', () => {
    assert.deepEqual(changeOf({ updatedAt: 't1' }, { note: 'x' }), { seen: 't1', note: 'x' });
    assert.equal((brief.match(/api\.patch\(/g) ?? []).length, 1);
    assert.match(brief, /api\.patch\([^;]*changeOf\(c, what\)/);
});

test('one request for the board, one more only while Idea is open, one for a brief', () => {
    assert.equal((board.match(/useApi\(/g) ?? []).length, 2);
    assert.match(board, /function Ideas[\s\S]{0,120}board\/suggestions/);
    assert.match(board, /open === 'idea' \? <Ideas/);
    assert.equal((brief.match(/useApi\(/g) ?? []).length, 1);
    assert.equal(PAGE, 15);
});

test('no money on the board or the brief', () => {
    for (const code of [board, brief]) assert.doesNotMatch(code, /fmtMoney|roas|purchases|spend|revenue/i);
});

test('a fix is labelled as one, started as one, and its brief says what is lacking', () => {
    assert.match(board, /i\.fix \? \['Fix this ad', 'warn'\] : IDEA_KIND/);
    assert.match(board, /\.\.\.\(idea\.fix \? \{ fix: \{\} \} : \{\}\)/);
    assert.match(board, /more\.data\?\.moreFixes \?/);
    assert.match(brief, /\{b\.fix \? <FixPart fix=\{b\.fix\}\/> : null\}/);
    assert.match(brief, /Why remake it[\s\S]{0,200}Learn from/);
});

test('where a test stands, from the last day before its answer to the winner', () => {
    const at = (stage, answerFrom = null) => testNote({ stage, answerFrom }, '2026-12-31');
    assert.deepEqual(at('testing', '2027-01-01'), ['Testing: earliest answer on 1 Jan', 'info']);
    assert.deepEqual(at('testing', '2026-12-31'), ['Testing: no answer yet', 'info']);
    assert.deepEqual(at('testing'), ['Testing: no answer yet', 'info']);
    assert.deepEqual(['passed', 'failed', 'winner', 'unclear', 'early'].map((s) => at(s)[0]), ['Passed its test', 'Did not pass', 'Winner', 'Unclear', 'Too early']);
    assert.equal(testNote(null, '2026-12-31'), null);
    assert.equal(testNote(undefined, '2026-12-31'), null);
});

test('the brief shows the test only when the server sends one, and says why words wait for somebody else', () => {
    assert.match(brief, /\{c\.test \? <TestPlan/);
    assert.match(brief, /disabled=\{locked \|\| changed \|\| Boolean\(c\.approveNote\)\}/);
});

test('the weekly plan task opens the board only while it is on', () => {
    assert.match(shell, /boardOn && plan\.open \? 'board&stage=idea' : 'week'/);
    assert.match(shell, /planTasks\(toTag\.data, !\(me\?\.pagesOff \?\? \[\]\)\.includes\('creativeToMake'\)\)/);
});

test('on a phone the stages are two across and the brief one column', () => {
    assert.match(css, /max-width: 900px\) \{ \.cb-brief \{ grid-template-columns: minmax\(0, 1fr\)/);
    assert.match(css, /max-width: 680px\) \{ \.cb-stages \{ grid-auto-flow: row; grid-template-columns: repeat\(2/);
});
