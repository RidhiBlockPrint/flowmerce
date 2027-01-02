// Run with: node --test tests/cro-interest.test.mjs   (from the frontend folder; no packages needed)
// CRO > Customer interest (owner, 14 Dec 2026; docs/plans/cro-customer-interest.md): the sidebar page, the words the
// page uses (lib/croInterest.js) and the demo answer in the same shape as /api/cro/interest.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { TABS } from '../src/lib/cro.js';
import { INTEREST_CARDS, INTEREST_TAGS, barWords, bars, beforeOf, cardItems, changeOf, evidence, gapEvidence, interestTabs, partText, per1000Text, periodsText, printNote, pushNote, salesText, shareWas, waitingText } from '../src/lib/croInterest.js';
import { NAV, tabLabel } from '../src/lib/routes.mjs';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);

test('Customer interest is its own CRO page, under Sales & products (owner, 16 Dec 2026)', () => {
    const cro = NAV.find((m) => m.id === 'cro');
    assert.ok(cro.groups.find((g) => g.id === 'sales').items.some((i) => i.tab === 'interest'));
    assert.equal(tabLabel('/cro', 'interest'), 'Customer interest');
    assert.ok(TABS.some((t) => t.key === 'interest' && t.label === 'Customer interest'));
});

test('the four cards come in the agreed order, each with what to do', () => {
    assert.deepEqual(INTEREST_CARDS.map((c) => c.key), ['push', 'easy', 'fix', 'gaps']);
    for (const c of INTEREST_CARDS) assert.ok(c.tab && c.title && c.lead && c.todo, c.key);
    assert.deepEqual(Object.keys(INTEREST_TAGS), ['push', 'easy', 'fix', 'fading']);
});

test('shares say now and before, and "new" only when there was none and now there is some', () => {
    assert.equal(shareWas(0.154, 0.069), '15% (was 6.9%)');
    assert.equal(shareWas(0.05, 0), '5.0% (new)');
    assert.equal(shareWas(0, 0), '0%'); // none before and none now is not new
    assert.equal(shareWas(0.05, null), '5.0%');
    assert.equal(shareWas(null, 0.1), '—');
    assert.equal(shareWas(0, 0.1), '0% (was 10%)');
    assert.equal(partText(0.004), '0.4%'); // small groups do not all read 0%
    assert.equal(partText(0.0999), '10.0%');
    assert.equal(partText(0.1), '10%');
});

test('sales per 1,000 views: whole above 10, one decimal below', () => {
    assert.equal(per1000Text(132.6), '133');
    assert.equal(per1000Text(10), '10');
    assert.equal(per1000Text(9.94), '9.9');
    assert.equal(per1000Text(0), '0');
    assert.equal(per1000Text(null), '—');
});

test('a card line carries its proof in one short line', () => {
    const row = { share: 0.158, share_before: 0.114, unit_share: 0.263, unit_share_before: 0.198, per_1000: 82.9 };
    assert.equal(evidence(row), 'Views 16% (was 11%) · Sold 26% (was 20%) · 83 per 1,000 views');
    // the store's own figure is a tile at the top, and the info mark there says what Views and Sold are a part of
    const page = readFileSync(new URL('../src/components/croInterest.jsx', import.meta.url), 'utf8');
    assert.match(page, /label: 'Sold per 1,000 views', value: per1000Text\(t\.per_1000\), text: 'Whole store'/);
    assert.match(page, /Views and Sold are the group's part of all views and of all pieces sold/);
});

test('a search line names where it was searched, singular or plural', () => {
    assert.equal(gapEvidence({ site: 33, google: 1 }), 'Searched 33 times on our site · shown 1 time on Google');
    assert.equal(gapEvidence({ site: 0, google: 87 }), 'Shown 87 times on Google');
    assert.equal(gapEvidence({ site: 1, google: 0 }), 'Searched 1 time on our site');
    assert.equal(gapEvidence({ site: 0, google: 0 }), '');
});

test('sales are cents shown as whole money', () => {
    assert.equal(salesText(24323266, 'USD'), '$243,233');
    assert.equal(salesText(0, 'USD'), '$0');
    assert.equal(salesText(null, 'USD'), '—');
});

test('the periods and the waiting text', () => {
    assert.equal(periodsText({ from: '2026-11-09', to: '2026-12-06' }), '9 Nov – 6 Dec');
    assert.equal(periodsText(null), '');
    assert.equal(waitingText({ complete: true, weeks_stored: 8, weeks_needed: 8 }), null);
    assert.match(waitingText({ complete: false, weeks_stored: 0, weeks_needed: 8 }), /No week has been read yet/);
    assert.match(waitingText({ complete: false, weeks_stored: 3, weeks_needed: 8 }), /^3 of 8 weeks are read/);
    assert.match(waitingText({ complete: false, weeks_stored: 8, weeks_needed: 8, weeks_usable: 3 }), /^GA4 has product views for 3 of the 8 weeks/);
    assert.match(printNote(0.29), /^Only 29% of the views/);
    assert.equal(printNote(null), '');
    assert.deepEqual(cardItems(null, 'push'), []);
});

test('the demo answers in the shape of /api/cro/interest, smaller for CPC', async () => {
    resetDemo();
    const r = await get('/cro/interest?brand=ridhi');
    const c = await get('/cro/interest?brand=cpc');
    assert.equal(r.complete, true);
    assert.deepEqual(r.dimensions.map((d) => d.key), ['category', 'shape', 'edge', 'colour', 'print']);
    assert.ok(r.totals.units < r.totals.views && c.totals.views < r.totals.views);
    for (const key of ['push', 'easy', 'fix']) {
        assert.ok(r.cards[key].length > 0, key);
        for (const x of r.cards[key]) assert.equal(x.tag, key);
    }
    assert.ok(r.cards.gaps.every((g) => g.example && (g.site || g.google)));
    // as the server: a group under 200 views gets no verdict
    for (const d of c.dimensions) for (const x of d.rows) if (x.views < 200) assert.equal(x.tag, null, x.name);
    // the recent weeks end on a Sunday and the before weeks end the day before they start
    assert.equal(new Date(`${r.recent.to}T00:00:00Z`).getUTCDay(), 0);
    assert.equal(new Date(`${r.recent.from}T00:00:00Z`).getUTCDay(), 1);
    const dayBefore = new Date(`${r.recent.from}T00:00:00Z`); dayBefore.setUTCDate(dayBefore.getUTCDate() - 1);
    assert.equal(r.before.to, dayBefore.toISOString().slice(0, 10));
});

test('the tabs count their lines, and only the figures show while the lists wait for weeks', async () => {
    resetDemo();
    const r = await get('/cro/interest?brand=ridhi');
    const tabs = interestTabs(r);
    assert.deepEqual(tabs.map((t) => t.key), ['push', 'easy', 'fix', 'gaps', 'figures']);
    assert.equal(tabs[0].label, `Push these (${r.cards.push.length})`);
    assert.deepEqual(interestTabs({ complete: false }).map((t) => t.key), ['figures']);
});

test('the bars: share of pieces sold against before, or sold per 1,000 views against the store', () => {
    const rows = [{ unit_share: 0.51, unit_share_before: 0.38, per_1000: 51 }, { unit_share: 0.102, unit_share_before: null, per_1000: 0 }];
    assert.deepEqual(bars('push', rows, 50), [{ text: '51%', width: 100, mark: 74.5, markText: '38%' }, { text: '10%', width: 20, mark: null, markText: '' }]);
    const fix = bars('fix', [{ per_1000: 19 }, { per_1000: 0 }, { per_1000: null }], 50);   // the store is the longest: nothing leaves its bar
    assert.deepEqual(fix.map((b) => [b.width, b.mark]), [[38, 100], [0, 100], [0, 100]]);
    assert.deepEqual(bars('push', [], 50), []);
    assert.equal(bars('push', [{ unit_share: 0, unit_share_before: 0 }], 50)[0].width, 0);   // no division by nothing
    assert.equal(barWords('push').mark, '4 weeks before');
    assert.equal(barWords('easy').mark, 'Whole store');
});

test('a change is an arrow and a whole percent, and nothing without a figure before', () => {
    assert.deepEqual(changeOf(3798, 2753), { text: '↑ 38%', up: true });
    assert.deepEqual(changeOf(76157, 80640), { text: '↓ 6%', up: false });
    assert.deepEqual(changeOf(1000, 1001), { text: 'Same as before', up: null });
    assert.equal(changeOf(5, 0), null);
    assert.equal(changeOf(null, 5), null);
});

test('no rise or fall while weeks are missing: the two sides cover different numbers of weeks', () => {
    assert.deepEqual(beforeOf({ complete: true, before: { weeks: 4 } }, 80000, 20000), { change: { text: '↑ 300%', up: true }, text: 'Before: 20,000' });
    assert.deepEqual(beforeOf({ complete: false, before: { weeks: 1 } }, 80000, 20000), { change: null, text: 'Before (1 of 4 weeks): 20,000' });
    assert.equal(beforeOf({ complete: false, before: null }, 5, 0).text, 'Before (0 of 4 weeks): 0');
});

test('Push these: a group there only for its views says so beside a bar that fell', () => {
    assert.equal(pushNote({ unit_share: 0.05, unit_share_before: 0.052 }), ' · more views');
    assert.equal(pushNote({ unit_share: 0.06, unit_share_before: 0.05 }), '');
    assert.equal(pushNote({ unit_share: 0.06, unit_share_before: null }), '');
});
