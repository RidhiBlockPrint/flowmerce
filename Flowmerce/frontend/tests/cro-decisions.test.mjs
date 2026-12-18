// Run with: node --test tests/cro-decisions.test.mjs   (from the frontend folder; no packages needed)
// CRO > Action plan > "What to do now" (owner, 18 Dec 2026; docs/plans/cro-decisions.md): the lines around the cards,
// no extra request when the page opens, the switch, text 15 px or more, and the demo answer in the server's shape.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { copyLabel, DECISIONS_OPEN, decisionsLine, openAgain, withFixed } from '../src/lib/cro.js';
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
    const tab = page.slice(page.indexOf('function RecommendationsTab'), page.indexOf('function trackOf'));
    const first = tab.slice(0, tab.indexOf('});'));
    assert.match(first, /decisions: `\/cro\/decisions\$\{qs\(\{ brand \}\)\}`/);
    assert.equal(tab.match(/= useBatch\(/g).length, 2);
    assert.ok(tab.indexOf('<Decisions key={brand} q={decisions}') > 0 && tab.indexOf('<Decisions key={brand} q={decisions}') < tab.indexOf('<FixResults'));
    const card = read('../src/components/croDecisions.jsx');
    assert.doesNotMatch(card, /useApi|useBatch|useEffect|api\.get/);   // it reads nothing itself; "Fixed" is its one save
    assert.equal(card.match(/api\./g).length, 1);
    assert.match(card, /if \(q\.loading\) q\.reload\(\);/);   // an older answer on its way must not undo a save
    assert.match(card, /onFixed=\{canChange && x\.seen \?/);   // only a gap the team looks at, and only for people who may change it
});

test('switched off it shows nothing, and it says what could not be checked', () => {
    const card = read('../src/components/croDecisions.jsx');
    assert.match(card, /if \(!q\.data\?\.on\) return null;/);
    assert.match(card, /d\.not_checked\.length \? .*Could not be checked now/);
});

test('a payment alert is red and says to do it first', () => {
    assert.match(read('../src/components/croDecisions.jsx'), /x\.urgent \? ' urgent' : ''/);
    assert.match(read('../src/components/croDecisions.jsx'), /\{x\.urgent \? <Pill tone="crit">Do this first<\/Pill> : null\}/);
    assert.match(read('../src/app/globals.css'), /\.dec\.urgent \{[^}]*var\(--crit\)/);
});

test('its text is 15 px or more', () => {
    const css = read('../src/app/globals.css');
    const own = css.slice(css.indexOf('/* CRO > Action plan > Decisions')).split('\n/* ')[0];
    const sizes = [...own.matchAll(/font-size: ([\d.]+)px/g)].map((m) => Number(m[1]));
    assert.ok(sizes.length >= 5 && sizes.every((x) => x >= 15), sizes.join(', '));
});

test('fixed moves a card out of the list and open again puts it back in its place', () => {
    const d = { today: '2026-12-18', decisions: [{ key: 'a', order: 0 }, { key: 'b', order: 2 }, { key: 'c', order: 4 }], fixed: [{ key: 'z', order: 4, fixed_on: '2026-12-01' }] };
    const after = withFixed(d, 'b');
    assert.deepEqual(after.decisions.map((x) => x.key), ['a', 'c']);
    assert.deepEqual(after.fixed.map((x) => [x.key, x.fixed_on]), [['b', '2026-12-18'], ['z', '2026-12-01']]);
    const back = openAgain(after, 'b');
    assert.deepEqual(back.decisions, d.decisions);
    assert.deepEqual(back.fixed, d.fixed);
    assert.equal(withFixed(d, 'nobody'), d);
    assert.equal(openAgain(d, 'nobody'), d);
    const old = { today: '2026-12-18', decisions: [{ key: 'a', order: 0 }] };   // remembered from before "Fixed" existed
    assert.equal(withFixed(old, 'a').fixed.length, 1);
    assert.equal(openAgain(old, 'a'), old);
    assert.doesNotMatch(read('../src/components/croDecisions.jsx'), /d\.fixed\.(length|map)/);
});

test('five cards stand open and the rest wait behind a button', () => {
    const card = read('../src/components/croDecisions.jsx');
    assert.equal(DECISIONS_OPEN, 5);
    assert.match(card, /all \? d\.decisions : d\.decisions\.slice\(0, DECISIONS_OPEN\)/);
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
    assert.deepEqual(d.fixed, []);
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
