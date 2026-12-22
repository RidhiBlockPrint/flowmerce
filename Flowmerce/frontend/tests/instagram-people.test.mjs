// Run with: node --test tests/instagram-people.test.mjs   (from the frontend folder; no packages needed)
// Who usually does each step (owner, 22 Dec 2026, phase B of docs/plans/instagram-content-planner-fixes.md): the words and
// choices of the Lists card. Who gets which step is the server's rule (backend tests/unit/instagram/test_people.py).
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';
import { leftSteps, openStepsQuestion, peopleChoices, withStepPerson, withoutPeople } from '../src/lib/instagram.js';

const ASHA = { id: 'a', name: 'Asha', active: true };
const RAVI = { id: 'b', name: 'Ravi', active: true };
const KABIR = { id: 'k', name: 'Kabir', active: false };
const TEAM = [ASHA, RAVI, KABIR];

test('a step can be given to the people on the team now', () => {
    const now = [{ id: 'a', label: 'Asha' }, { id: 'b', label: 'Ravi' }];
    assert.deepEqual(peopleChoices(TEAM, undefined), now);
    assert.deepEqual(peopleChoices(TEAM, 'b'), now, 'the one chosen is listed once');
});

test('the person chosen before stays in the list after leaving, and is named so', () => {
    assert.deepEqual(peopleChoices(TEAM, 'k').at(-1), { id: 'k', label: 'Kabir (left the team)' });
    assert.deepEqual(peopleChoices(TEAM, 'x').at(-1), { id: 'x', label: 'Someone no longer on the team' });
});

test('with no team list nobody is said to have left', () => {
    assert.deepEqual(peopleChoices([], 'a'), [{ id: 'a', label: 'Chosen before' }]);
    assert.deepEqual(leftSteps({ idea: 'a' }, []), []);
});

test('the steps that need another person come in workflow order', () => {
    assert.deepEqual(leftSteps({ post: 'k', shoot: 'a', idea: 'x' }, TEAM), ['idea', 'post']);
    assert.deepEqual(leftSteps({}, TEAM), []);
});

test('choosing a person changes one step of a new copy, and "Nobody yet" takes them off', () => {
    const before = { idea: 'a', shoot: 'b' };
    assert.deepEqual(withStepPerson(before, 'script', 'b'), { idea: 'a', shoot: 'b', script: 'b' });
    assert.deepEqual(withStepPerson(before, 'idea', ''), { shoot: 'b' });
    assert.deepEqual(before, { idea: 'a', shoot: 'b' });
});

test('the question counts the open steps and says what stays', () => {
    const many = openStepsQuestion({ steps: 120, posts: 30, others: 0 });
    assert.equal(many, '120 open steps of 30 posts have nobody. Give them to the people who usually do them? Steps that already have a person stay as they are.');
    assert.match(openStepsQuestion({ steps: 1, posts: 1, others: 0 }), /^1 open step of 1 post has nobody\. Give it to/);
});

test('open steps no usual person does are counted apart', () => {
    assert.match(openStepsQuestion({ steps: 2, posts: 1, others: 3 }), / 3 more open steps have nobody, and nobody on the team is chosen for them\.$/);
    assert.match(openStepsQuestion({ steps: 2, posts: 1, others: 1 }), / 1 more open step has nobody, and nobody on the team is chosen for it\.$/);
    assert.equal(openStepsQuestion({ steps: 0, posts: 0, others: 0 }), 'No open step is waiting for these people.');
});

test('a page says new posts get nobody only when people were chosen and the team list is empty', () => {
    const chosen = { ridhi: {}, cpc: { idea: 'a' } };
    assert.equal(withoutPeople({ people: [], step_people: chosen }), true);
    assert.equal(withoutPeople({ people: TEAM, step_people: chosen }), false);
    assert.equal(withoutPeople({ people: [], step_people: { ridhi: {}, cpc: {} } }), false);
    assert.equal(withoutPeople({ people: [] }), false, 'a column that came with an error has no choices');
});

const source = (name) => readFileSync(new URL(`../src/components/${name}.jsx`, import.meta.url), 'utf8');

test('the button counts first, writes only from the question, and waits for Save lists', () => {
    const card = source('instagramPeople');
    assert.match(card, /disabled=\{busy \|\| unsaved\} onClick=\{\(\) => run\(false\)\}>Give open steps to these people/);
    assert.equal(card.match(/run\(true\)/g).length, 1);
    assert.match(card, /<Dialog [^]*run\(true\)[^]*<\/Dialog>/);
    assert.match(card, /\{readOnly \|\| !people\.length \? null : <GiveOpenSteps /, 'view-only people do not see it');
});

test('every Instagram screen imports or defines each piece it draws', () => {
    // 22 Dec 2026: Content drew NoPeopleNote without importing it, which would have crashed the page and failed no test.
    const files = readdirSync(new URL('../src/components/', import.meta.url)).filter((f) => /^instagram.*\.jsx$/.test(f));
    assert.ok(files.length > 10);
    for (const f of files) {
        const code = source(f.replace('.jsx', '')).replace(/\/\*[^]*?\*\//g, '');
        const drawn = new Set([...code.matchAll(/<([A-Z]\w*)/g)].map((m) => m[1]));
        const rest = code.replace(/<\/?[A-Z]\w*/g, '');
        for (const name of drawn) assert.match(rest, new RegExp(`\\b${name}\\b`), `${f} draws ${name}`);
    }
});

test('Lists sends the people only when they were changed', () => {
    assert.match(source('instagramLists'), /\.\.\.\(whoChanged \? \{ step_people: who \} : \{\}\)/);
});
