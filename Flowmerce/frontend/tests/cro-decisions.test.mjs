// Run with: node --test tests/cro-decisions.test.mjs   (from the frontend folder; no packages needed)
// CRO > Action plan > "Quick fixes" (owner, 18 Dec 2026; docs/plans/cro-decisions.md): the lines around the cards,
// no extra request when the page opens, the switch, text 15 px or more, and the demo answer in the server's shape.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { copyLabel, decisionsLine, decisionsShown, historyLine, historyRows, IGNORE_REASONS, ignoreProblem, openAgain, putAside } from '../src/lib/cro.js';
import { demoRequest } from '../src/demo/index.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replaceAll('\r\n', '\n');
const sure = { sure: true };
const look = { sure: false };
const line = (decisions, not_checked = []) => decisionsLine({ decisions, not_checked });

test('the line counts the sure ones and the ones to look at first', () => {
    assert.equal(line([sure]), '1 thing to do now');
    assert.equal(line([sure, sure, look]), '2 things to do now · 1 to look at first');
    assert.equal(line([look]), '1 to look at first');
    assert.equal(line([sure, { sure: true, wait: 'Start in January' }, { sure: false, wait: 'Start in January' }]), '1 thing to do now · 2 can wait');
});

test('"nothing to do" is only said when everything was checked', () => {
    assert.equal(line([]), 'Nothing to do now. The checks found nothing.');
    assert.equal(line([], ['our homepage']), 'Nothing found yet, but not everything could be checked.');
});

test('the copy button names who the message is for', () => {
    assert.equal(copyLabel({ needs_yes: true }), 'Copy message for the manager');
    assert.equal(copyLabel({ needs_yes: false }), 'Copy message for the team');
});

test('the decisions come with the plan\'s own request and stand first on the tab', () => {
    const page = read('../src/views/Cro.jsx');
    const tab = page.slice(page.indexOf('function RecommendationsTab'), page.indexOf('/** The Results tab:'));
    const first = tab.slice(0, tab.indexOf('});'));
    assert.match(first, /decisions: `\/cro\/decisions\$\{qs\(\{ brand \}\)\}`/);
    assert.equal(tab.match(/= useBatch\(/g).length, 2);
    assert.ok(tab.indexOf('<Decisions key={brand} q={decisions}') > 0 && tab.indexOf('<Decisions key={brand} q={decisions}') < tab.indexOf('<>Most extra sales '));
    assert.doesNotMatch(first, /cro\/experiments|cro\/brief/);   // the Results tab asks for these when it is opened
    assert.match(first, /history: `\/cro\/action-history\$\{qs\(\{ brand \}\)\}`/);   // the History too: no request of its own
    const card = read('../src/components/croDecisions.jsx');
    assert.doesNotMatch(card, /useApi|useBatch|useEffect|api\./);   // it reads and saves nothing itself
    assert.match(tab, /if \(q\.loading\) q\.reload\(\);/);   // an older answer on its way must not undo a save
    assert.match(card, /onFixed=\{onSetAside && x\.seen \?/);   // only a gap the team looks at
    assert.match(card, /onIgnore=\{onSetAside && !x\.urgent \?/);   // never a payment alert
    assert.match(tab, /<Decisions [^\n]*onSetAside=\{canChange \? save : null\}/);   // only for people who may change it
    assert.match(tab, /<AiAdvice [^\n]*onSetAside=\{canChange \? save : null\}/);
    assert.match(tab, /onSetAside=\{canChange && d\.statuses_available \?/);
    assert.match(tab, /onOpen=\{canChange \?/);
    assert.match(tab, /history: history\.data \? aside\.length : null/);   // no number before the History is read
    assert.match(tab, /<StoreNotes [^\n]*text=\{draft\} setText=\{setDraft\}/);   // a draft outlives a change of tab
});

test('switched off it shows nothing, and it says what could not be checked', () => {
    const card = read('../src/components/croDecisions.jsx');
    assert.match(card, /if \(!q\.data\?\.on\) return null;/);
    assert.match(card, /d\.not_checked\.length \? .*Could not be checked now/);
});

test('a payment alert is red and says to do it first', () => {
    assert.match(read('../src/components/croDecisions.jsx'), /x\.urgent \? ' urgent' : ''/);
    assert.match(read('../src/components/croDecisions.jsx'), /\{x\.urgent \? <Pill tone="crit">Do this first<\/Pill> : null\}/);
    assert.match(read('../src/app/globals.css'), /\.plan-row\.urgent \{[^}]*var\(--crit\)/);
});

test('its text is 15 px or more', () => {
    const css = read('../src/app/globals.css');
    const own = css.slice(css.indexOf('/* CRO > Action plan > Decisions')).split('\n/* ')[0];
    const sizes = [...own.matchAll(/font-size: ([\d.]+)px/g)].map((m) => Number(m[1]));
    assert.ok(sizes.length >= 5 && sizes.every((x) => x >= 15), sizes.join(', '));
});

test('fixed moves a card out of the list and open again puts it back in its place', () => {
    const d = { today: '2026-12-18', decisions: [{ key: 'a', order: 0 }, { key: 'b', order: 2 }, { key: 'c', order: 4 }], fixed: [{ key: 'z', order: 4, fixed_on: '2026-12-01' }] };
    const after = putAside(d, 'b', 'fixed');
    assert.deepEqual(after.decisions.map((x) => x.key), ['a', 'c']);
    assert.deepEqual(after.fixed.map((x) => [x.key, x.fixed_on]), [['b', '2026-12-18'], ['z', '2026-12-01']]);
    const back = openAgain(after, 'b');
    assert.deepEqual(back.decisions, d.decisions);
    assert.deepEqual(back.fixed, d.fixed);
    assert.equal(putAside(d, 'nobody', 'fixed'), d);
    const gone = putAside(d, 'b', 'ignored');
    assert.deepEqual([gone.decisions.length, gone.ignored.length, gone.fixed.length], [2, 1, 1]);
    assert.deepEqual(openAgain(gone, 'b').decisions, d.decisions);
    assert.equal(openAgain(d, 'nobody'), d);
    const old = { today: '2026-12-18', decisions: [{ key: 'a', order: 0 }] };   // remembered from before "Fixed" existed
    assert.equal(putAside(old, 'a', 'fixed').fixed.length, 1);
    assert.equal(openAgain(old, 'a'), old);
});

test('three quick fixes show and the rest wait behind a button, but never a payment alert', () => {
    const rows = (urgent, rest) => [...Array(urgent).fill({ urgent: true }), ...Array(rest).fill({ urgent: false })];
    assert.deepEqual([[0, 0], [0, 3], [0, 9], [1, 9], [4, 2]].map(([u, r]) => decisionsShown(rows(u, r)).length), [0, 3, 3, 3, 4]);
    const card = read('../src/components/croDecisions.jsx');
    assert.match(card, /const shown = all \? d\.decisions : few;/);
    assert.match(card, /more > 0 \?/);
});

test('in the demo "Fixed" is kept and can be opened again', async () => {
    const path = '/cro/recommendations/status?brand=ridhi';
    const key = 'store_gap:delivery_date';
    const has = async (list) => (await demoRequest('GET', '/cro/decisions?brand=ridhi'))[list].some((x) => x.key === key);
    await demoRequest('POST', path, { key, status: 'done' });
    assert.deepEqual([await has('decisions'), await has('fixed')], [false, true]);
    await demoRequest('POST', path, { key, status: 'open' });
    assert.deepEqual([await has('decisions'), await has('fixed')], [true, false]);
});

test('the demo answers in the server\'s shape, in order, each card with its message', async () => {
    const d = await demoRequest('GET', '/cro/decisions?brand=cpc');
    assert.equal(d.on, true);
    assert.deepEqual(d.decisions.map((x) => x.order), [0, 1, 2, 3, 4, 5, 6]);
    assert.deepEqual([d.fixed, d.ignored], [[], []]);
    for (const x of d.decisions) {
        assert.deepEqual(Object.keys(x).sort(), ['check', 'facts', 'key', 'message', 'needs_yes', 'order', 'seen', 'steps', 'sure', 'title', 'unsure', 'urgent', 'wait', 'watch', 'who', 'why']);
        assert.ok(x.message.startsWith(`Cotton Print Club: ${x.title}`) && x.message.includes(x.steps[0]));
    }
    assert.match(d.today, /^\d{4}-\d\d-\d\d$/);
    // each store's payment alert stands first, and only it is urgent
    const ridhi = await demoRequest('GET', '/cro/decisions?brand=ridhi');
    assert.deepEqual([d, ridhi].map((a) => a.decisions[0].key), ['no_orders', 'payments_failed']);
    assert.deepEqual([d, ridhi].map((a) => a.decisions.filter((x) => x.urgent).length), [1, 1]);
});

/* Fixed, Ignore and History on all three lists (owner, 31 Dec 2026) */
const POST = '/cro/recommendations/status?brand=cpc';
const history = async () => (await demoRequest('GET', '/cro/action-history?brand=cpc')).rows;

test('ignoring needs a reason, and "Other" needs a note; the server knows the same reasons', () => {
    assert.equal(ignoreProblem('', 'a note'), 'Choose a reason first.');
    assert.equal(ignoreProblem('other', '  '), 'Write a short note first.');
    assert.equal(ignoreProblem('other', 'why'), '');
    assert.equal(ignoreProblem('not_now', ''), '');
    const server = read('../../src/flowmerce/modules/cro/set_aside.py');
    const own = [...server.slice(server.indexOf('REASONS = {'), server.indexOf('NOT_NOW_DAYS =')).matchAll(/"(\w+)": "([^"]+)"/g)].map((m) => [m[1], m[2]]);
    assert.deepEqual(own, IGNORE_REASONS.map((r) => [r.key, r.label]));
});

test('history has each card once, newest first, with older ones that have no note', () => {
    const kept = [{ key: 'a', title: 'A', status: 'ignored', on: '2026-12-20' }];
    const recs = [{ key: 'a', title: 'A', status: 'ignored' }, { key: 'b', title: 'B', status: 'done', status_updated_at: '2026-12-25T10:00:00Z' }, { key: 'c', title: 'C', status: 'open' }, { key: 'e', title: 'E', status: 'in_progress' }];
    const rows = historyRows(kept, recs, { fixed: [{ key: 'd', title: 'D', fixed_on: '2026-12-22' }] });
    assert.deepEqual(rows.map((r) => [r.key, r.status]), [['b', 'done'], ['d', 'done'], ['a', 'ignored']]);
    assert.deepEqual(historyRows(undefined, undefined, null), []);
    assert.deepEqual(historyRows(kept, [], null, [{ key: 'a' }]), []);   // Claude found it again: it stands under To do
    const page = read('../src/views/Cro.jsx');
    assert.match(page, /const late = \[\.\.\.first, \.\.\.smaller, \.\.\.ideas\]\.filter\(\(r\) => r\.overdue\)/);   // open cards only
    assert.match(page, /r\.task\.status !== 'done' && onTaskStatus \?/);   // a finished task cannot be finished again: the card itself is
    assert.equal(kept.length, 1);
});

test('a history line says when, who, why and when it comes back, and leaves out what is not known', () => {
    assert.equal(historyLine({ on: '2026-12-31', by: 'asha@example.test', reason: 'Not now', back_on: '2027-01-30' }), '31 Dec · asha · Not now · comes back 30 Jan');
    assert.equal(historyLine({ on: null, by: '', reason: '', back_on: null }), '');
});

test('in the demo an ignored card of each list moves to history with its note and can be opened again', async () => {
    const lists = {
        'store_gap:size_help': async () => (await demoRequest('GET', '/cro/decisions?brand=cpc')).decisions,
        'claude:demo-1': async () => (await demoRequest('GET', '/cro/ai-advice?brand=cpc')).advice.actions,
        'playbook:gift_threshold': async () => (await demoRequest('GET', '/cro/recommendations?brand=cpc')).recommendations.filter((r) => r.status === 'open'),
    };
    for (const [key, list] of Object.entries(lists)) {
        assert.ok((await list()).some((x) => x.key === key), key);
        const res = await demoRequest('POST', POST, { key, status: 'ignored', title: key, reason: 'not_our_brand', note: 'We do not do this' });
        assert.equal(res.history.note, 'We do not do this');
        assert.ok(!(await list()).some((x) => x.key === key), key);
        assert.equal((await history())[0].key, key);
        await demoRequest('POST', POST, { key, status: 'open' });
        assert.ok((await list()).some((x) => x.key === key), key);
        assert.ok(!(await history()).some((x) => x.key === key), key);
    }
    await assert.rejects(demoRequest('POST', POST, { key: 'no_orders', status: 'ignored', reason: 'not_now' }), (e) => e.status === 400);
});

test('its text is 15 px or more too', () => {
    const css = read('../src/app/globals.css');
    const own = css.slice(css.indexOf('/* CRO > Action plan > Fixed, Ignore and History')).split('\n/* ')[0];
    const sizes = [...own.matchAll(/font-size: ([\d.]+)px/g)].map((m) => Number(m[1]));
    assert.ok(sizes.length >= 5 && sizes.every((x) => x >= 15), sizes.join(', '));
});
