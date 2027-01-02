// Run with: node --test tests/creative-fresh.test.mjs   (from the frontend folder; no packages needed)
// Creative > fresh ideas (owner, 31 Dec 2026; CREATIVE_FRESH_IDEAS): an idea our ads have not tested always says so, with
// its reason, and the pack shows what Claude was given. The rules are the server's (tests/unit/creative/test_fresh_facts.py).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const pack = read('../src/views/Creative.jsx');
const week = read('../src/components/creativeAgent.jsx');
const facts = read('../../src/flowmerce/modules/creative/agent_facts.py');

test('a fresh idea carries the same label on both pages as in what is saved', () => {
    const label = facts.match(/^FRESH = "(.+)"/m)[1];
    assert.ok(pack.includes(`{concept.fresh ? <Pill tone="info">${label}</Pill> : null}`));
    assert.ok(week.includes(`{item.fresh ? <Pill tone="info">${label}</Pill> : null}`));
});

test('a fresh idea of the pack is never said to come from the ad figures', () => {
    assert.match(pack, /concept\.fresh \? <div className="cc-why"><span className="cc-field-label">Why now · not from your ad figures/);
    assert.match(pack, /concept\.evidence\?\.length && !concept\.fresh \? \(/);
    assert.match(week, /item\.fresh \? 'Why now, from Flowmerce' : 'Figures from Flowmerce'/);
});

test('an idea on an outside finding shows its page and its words, as text', () => {
    const found = week.slice(week.indexOf('export function FoundOn'), week.indexOf('function Work('));
    assert.match(found, /return link \? /, 'nothing without a link');
    assert.match(found, /<a href=\{link\.url\} target="_blank" rel="noopener noreferrer">\{link\.site\}<\/a>/);
    assert.match(found, /\{link\.quote\}/);
    assert.ok(!/dangerouslySetInnerHTML/.test(week + pack));
    assert.match(week, /<FoundOn link=\{item\.freshLink\}\/>/);
    assert.match(pack, /import \{ FoundOn, WeekTab \} from '\.\.\/components\/creativeAgent'/);
    assert.match(pack, /<FoundOn link=\{concept\.freshLink\}\/>/);
    assert.match(pack, /\{s\.text\}<FoundOn link=\{s\.link\}\/>/);
});

test('the pack shows its sources and what was left out, and nothing while the switch is off', () => {
    assert.match(pack, /\{d\.given \? <PackGiven given=\{d\.given\}/);
    const given = pack.slice(pack.indexOf('function PackGiven'), pack.indexOf('function PackConcept'));
    for (const part of ['What Claude was given', 'given.sources.map', 'given.leftOut.join', "given.leftOut.length ? 'None.' : 'None today", 'tagged products'])
        assert.ok(given.includes(part), part);
});
