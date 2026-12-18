// Run with: node --test tests/cro-decisions.test.mjs   (from the frontend folder; no packages needed)
// CRO > Action plan > "What to do now" (owner, 18 Dec 2026; docs/plans/cro-decisions.md): the lines around the cards,
// no extra request when the page opens, the switch, text 15 px or more, and the demo answer in the server's shape.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { copyLabel, decisionsLine } from '../src/lib/cro.js';
import { demoRequest } from '../src/demo/index.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replaceAll('\r\n', '\n');
const sure = { sure: true };
const look = { sure: false };
const line = (decisions, not_checked = []) => decisionsLine({ decisions, not_checked });

test('the line counts the sure ones and the ones to look at first', () => {
    assert.equal(line([sure]), '1 thing to do now');
    assert.equal(line([sure, sure, look]), '2 things to do now · 1 to look at first');
    assert.equal(line([look]), '1 to look at first');
});

test('"nothing to do" is only said when everything was checked', () => {
    assert.equal(line([]), 'Nothing to do now. The five checks found nothing.');
    assert.equal(line([], ['our homepage']), 'Nothing found yet, but not everything could be checked.');
});

test('the copy button names who the message is for', () => {
    assert.equal(copyLabel({ needs_yes: true }), 'Copy message for the manager');
    assert.equal(copyLabel({ needs_yes: false }), 'Copy message for the team');
});

test('the decisions come with the plan\'s own request and stand first on the tab', () => {
    const page = read('../src/views/Cro.jsx');
    const tab = page.slice(page.indexOf('function RecommendationsTab'), page.indexOf('function trackOf'));
    const first = tab.slice(0, tab.indexOf('});'));
    assert.match(first, /decisions: `\/cro\/decisions\$\{qs\(\{ brand \}\)\}`/);
    assert.equal(tab.match(/= useBatch\(/g).length, 2);
    assert.ok(tab.indexOf('<Decisions q={decisions}/>') < tab.indexOf('<FixResults'));
    assert.doesNotMatch(read('../src/components/croDecisions.jsx'), /useApi|useBatch|api\.(get|post|put)/);
});

test('switched off it shows nothing, and it says what could not be checked', () => {
    const card = read('../src/components/croDecisions.jsx');
    assert.match(card, /if \(!q\.data\?\.on\) return null;/);
    assert.match(card, /d\.not_checked\.length \? .*Could not be checked now/);
});

test('its text is 15 px or more', () => {
    const css = read('../src/app/globals.css');
    const own = css.slice(css.indexOf('/* CRO > Action plan > Decisions')).split('\n/* ')[0];
    const sizes = [...own.matchAll(/font-size: ([\d.]+)px/g)].map((m) => Number(m[1]));
    assert.ok(sizes.length >= 5 && sizes.every((x) => x >= 15), sizes.join(', '));
});

test('the demo answers with one sure decision and one to look at, each with its message', async () => {
    const d = await demoRequest('GET', '/cro/decisions?brand=cpc');
    assert.equal(d.on, true);
    assert.deepEqual(d.decisions.map((x) => x.sure), [true, false]);
    for (const x of d.decisions) {
        assert.deepEqual(Object.keys(x).sort(), ['facts', 'key', 'message', 'needs_yes', 'steps', 'sure', 'title', 'unsure', 'watch', 'who', 'why']);
        assert.ok(x.message.startsWith(`Cotton Print Club: ${x.title}`) && x.message.includes(x.steps[0]));
    }
    assert.match(d.today, /^\d{4}-\d\d-\d\d$/);
});
