// Run with: node --test tests/ads-today.test.mjs   (from the frontend folder; no packages needed)
// Ads > Today (owner, 11 Dec 2026; docs/plans/ads-today.md): the page's small helpers and the demo's answers, which
// follow the same rules as the server (ads/today.py): one ranked list, a mark that holds, and the reasons asked for.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';
import { TABS, TODAY_TONES, breakEvenWord, lookAgainDefault, nextLook, todayDoneLabel, waitingLine } from '../src/lib/ads.js';

const get = (p) => demoRequest('GET', p);
const post = (p, body) => demoRequest('POST', p, body);
const today = (brand = 'ridhi') => get(`/ads/today?brand=${brand}`);
const day = (iso) => iso.slice(5);

/* ------------------------------------------------------------------ helpers */
test('Look again offers three days after the ad account\'s today, across a month end and a year end', () => {
    assert.equal(lookAgainDefault('2026-12-11'), '2026-12-14');
    assert.equal(lookAgainDefault('2026-11-29'), '2026-12-02');
    assert.equal(lookAgainDefault('2026-12-30'), '2027-01-02');
});

test('the next look is the earliest day among the waiting items, and none when no item has a day', () => {
    assert.equal(nextLook([{ look_again: '2026-12-20' }, { look_again: null }, { look_again: '2026-12-13' }]), '2026-12-13');
    assert.equal(nextLook([{ look_again: null }]), null);
    assert.equal(nextLook([]), null);
});

test('the folded line says how many wait and when the next is due, and says plainly when nothing waits', () => {
    assert.equal(waitingLine(0, [], day), 'Nothing is waiting for more data.');
    assert.equal(waitingLine(3, [{ look_again: '2026-12-14' }], day), '3 waiting for more data · next look 12-14');
    assert.equal(waitingLine(2, [{ look_again: null }], day), '2 waiting for more data');
});

test('Today is an Ads tab for both platforms with no date range, and every kind of card has a colour', () => {
    const tab = TABS.find((t) => t.key === 'today');
    assert.ok(tab);
    assert.equal(tab.range, undefined);
    assert.equal(tab.only, undefined);
    assert.equal(tab.platforms, false, 'no platform switch: both platforms show together');
    for (const group of ['stop', 'budget', 'idle', 'offer', 'result', 'refresh', 'test', 'stalled', 'iterate', 'grow', 'diagnosis', 'google'])
        assert.ok(TODAY_TONES[group], group);
});

test('Done names where the change is made: Ads Manager, Google Ads, or nowhere in particular for a site fix', () => {
    assert.equal(todayDoneLabel({ group: 'stop', platform: 'meta' }), 'Done in Ads Manager');
    assert.equal(todayDoneLabel({ group: 'google', platform: 'google' }), 'Done in Google Ads');
    assert.equal(todayDoneLabel({ group: 'diagnosis', platform: 'meta' }), 'Done');
});

test('the store line says above, at or below break-even, and nothing made up without ad spend', () => {
    assert.deepEqual(breakEvenWord('above'), { tone: 'ok', word: 'above break-even' });
    assert.deepEqual(breakEvenWord('at'), { tone: 'warn', word: 'at break-even' });
    assert.deepEqual(breakEvenWord('below'), { tone: 'crit', word: 'below break-even' });
    assert.equal(breakEvenWord(null).word, 'no ad spend in these days');
});

/* ------------------------------------------------------------------ the demo's answers */
test('the demo answers with the fields the page reads, the most money per day first', async () => {
    resetDemo();
    const d = await today();
    for (const k of ['as_of', 'today', 'store', 'cards', 'later', 'marked', 'waiting', 'waiting_count', 'history', 'groups', 'notes', 'rule', 'read_only'])
        assert.ok(k in d, k);
    assert.ok(!('enabled' in d), 'Today has no switch any more (owner, 11 Dec 2026)');
    assert.ok(d.cards.length > 0, 'the demo has something to do today');
    for (let i = 1; i < d.cards.length; i += 1) assert.ok(d.cards[i - 1].money_per_day >= d.cards[i].money_per_day);
    for (const c of d.cards) assert.ok(d.groups[c.group], `the kind ${c.group} has a name`);
    assert.equal(d.store.break_even, 3);
    assert.equal(d.store.state, d.store.mer > 3 ? 'above' : d.store.mer === 3 ? 'at' : 'below');
    assert.ok(!('reality_pct' in d.store), 'the platforms\' claims are never added together');
});

test('a test ad stalled for weeks is a Stalled tests card for its ad set, not a Fair test or a wait', async () => {
    resetDemo();
    const d = await today();
    const stalled = d.cards.filter((c) => c.group === 'stalled');
    assert.equal(stalled.length, 1);
    assert.equal(stalled[0].proposed, 'Turn off 1');
    assert.match(stalled[0].current, /^1 test ad under \$110 after 30 full days$/);
    assert.match(stalled[0].evidence, /Turn off: DM\d+ \| [^(]+ \(\$\d+, no purchase\)\.$/, 'each ad by its full name');
    const code = stalled[0].evidence.match(/DM\d+/)[0];
    assert.ok(!d.cards.some((c) => c.group === 'test' && c.title.startsWith(code)), 'no Fair test card for it as well');
    assert.ok(!d.waiting.some((w) => w.title.startsWith(code)), 'it has left the waiting list');
});

test('Done moves a card out of the list into Marked, and Undo brings it back', async () => {
    resetDemo();
    const card = (await today()).cards[0];
    await post('/ads/today/mark?brand=ridhi', { id: card.id, status: 'done' });
    let d = await today();
    assert.ok(!d.cards.some((c) => c.id === card.id));
    assert.equal(d.marked.find((c) => c.id === card.id).state, 'done');
    assert.equal(d.history[0].status, 'done');
    await post('/ads/today/mark?brand=ridhi', { id: card.id, status: 'open' });
    d = await today();
    assert.ok(d.cards.some((c) => c.id === card.id));
});

test('Dismiss needs a reason of at least 3 characters, and keeps it in the history', async () => {
    resetDemo();
    const card = (await today()).cards[0];
    for (const reason of [undefined, '', '   ', 'no'])
        await assert.rejects(post('/ads/today/mark?brand=ridhi', { id: card.id, status: 'dismissed', reason }), /3 to 300/);
    await post('/ads/today/mark?brand=ridhi', { id: card.id, status: 'dismissed', reason: '  Seasonal   ad, keep it  ' });
    const d = await today();
    assert.equal(d.marked.find((c) => c.id === card.id).reason, 'Seasonal ad, keep it');
    assert.equal(d.history[0].reason, 'Seasonal ad, keep it');
});

test('Look again takes a day from tomorrow to 60 days ahead and puts the card under Snoozed until then', async () => {
    resetDemo();
    const d0 = await today();
    const card = d0.cards[0];
    const ahead = (n) => new Date(Date.parse(`${d0.today}T00:00:00Z`) + n * 86400000).toISOString().slice(0, 10);
    for (const n of [0, 61])
        await assert.rejects(post('/ads/today/mark?brand=ridhi', { id: card.id, status: 'later', look_again: ahead(n) }), /tomorrow to 60 days/);
    await post('/ads/today/mark?brand=ridhi', { id: card.id, status: 'later', look_again: ahead(60) });
    const d = await today();
    assert.equal(d.later.find((c) => c.id === card.id).look_again, ahead(60));
    assert.ok(!d.cards.some((c) => c.id === card.id));
});

test('a card that is no longer on Today, or an unknown mark, is refused with what to do next', async () => {
    resetDemo();
    await assert.rejects(post('/ads/today/mark?brand=ridhi', { id: 'stop:gone', status: 'done' }), /reload the page/);
    const card = (await today()).cards[0];
    await assert.rejects(post('/ads/today/mark?brand=ridhi', { id: card.id, status: 'skipped' }), /status must be/);
});

test('each brand keeps its own marks', async () => {
    resetDemo();
    const card = (await today('cpc')).cards[0];
    await post('/ads/today/mark?brand=cpc', { id: card.id, status: 'done' });
    assert.equal((await today('ridhi')).marked.length, 0);
    assert.equal((await today('cpc')).marked.length, 1);
});
