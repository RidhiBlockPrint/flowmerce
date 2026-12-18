// Run with: node --test tests/ads-tester-fixes.test.mjs   (from the frontend folder; no packages needed)
// The fixes from the tester review of the Meta Ads module (18 Dec 2026), one idea per test.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { READ_LATE_HOURS, ZERO_ALLOWED, campaignStrip, fewSales, readProblem, ruleChanges, ruleError, withoutToday } from '../src/lib/ads.js';

const NOW = new Date('2026-12-18T10:00:00Z').getTime();
const hoursAgo = (h) => new Date(NOW - h * 3600000).toISOString();
const meta = (over) => ({ platform: 'meta', status: 'ok', last_read_at: hoursAgo(1), last_error: null, ...over });

test('a fresh read that worked raises nothing', () => {
    assert.equal(readProblem(meta(), NOW), null);
});

test('a read just under the late mark is still fresh', () => {
    assert.equal(readProblem(meta({ last_read_at: hoursAgo(READ_LATE_HOURS - 0.1) }), NOW), null);
});

test('a read at the late mark says how old the figures are', () => {
    const p = readProblem(meta({ last_read_at: hoursAgo(READ_LATE_HOURS) }), NOW);
    assert.equal(p.tone, 'warn');
    assert.match(p.title, /Meta figures are 3 hours old/);
});

test('a failed read says so with the reason, even when it was recent', () => {
    const p = readProblem(meta({ status: 'failed', last_error: 'Meta asked to slow down.' }), NOW);
    assert.equal(p.tone, 'crit');
    assert.match(p.text, /Meta asked to slow down/);
});

test('an account never read says it fills after the first read', () => {
    assert.match(readProblem(meta({ last_read_at: null }), NOW).title, /has not been read yet/);
});

// --- Campaigns headline ---------------------------------------------------------------------------------------------

const camp = (platform, spend, roas, over = {}) => ({ platform, spend, roas, purchases: 10, is_brand: false, ...over });

test('the headline keeps Meta and Google ROAS apart instead of adding their claims', () => {
    const s = campaignStrip([camp('meta', 100, 1.5), camp('google', 100, 6)], 2.2);
    assert.deepEqual(s.platforms.map((p) => [p.platform, p.roas]), [['meta', 1.5], ['google', 6]]);
    assert.equal(s.spend, 200);
});

test('only Meta campaigns are counted below the Meta target', () => {
    const s = campaignStrip([camp('meta', 100, 1.5), camp('google', 100, 1.0), camp('meta', 50, 0.5, { is_brand: true })], 2.2);
    assert.equal(s.below, 1);
});

test('the headline follows the campaigns it is given (the filters)', () => {
    assert.equal(campaignStrip([camp('meta', 40, 3)], 2.2).spend, 40);
});

test('campaigns that spent nothing are left out of the headline', () => {
    assert.deepEqual(campaignStrip([camp('meta', 0, null)], 2.2).platforms, []);
});

// --- Rules ------------------------------------------------------------------------------------------------------------

test('a server message names the setting as the Rules page shows it', () => {
    const e = ruleError(Object.assign(new Error('gate_red must be a number between 0.1 and 100000.'), { status: 400 }));
    assert.equal(e.message, "'Red: MER below' must be a number between 0.1 and 100000.");
    assert.equal(e.status, 400);
});

test('a message without a setting name is passed on unchanged', () => {
    const err = new Error('Network down');
    assert.equal(ruleError(err), err);
});

test('only the highest live discount may be saved as 0', () => {
    assert.deepEqual([...ZERO_ALLOWED], ['max_offer_pct']);
});

test('a kept Rules draft sends only what was typed, never a rule someone else saved meanwhile', () => {
    const defaults = { stop_roas: 1.2, scale_roas: 2.2 };
    const savedSince = { stop_roas: 1.2, scale_roas: 3.0 };  // another manager raised scale_roas
    assert.deepEqual(ruleChanges(savedSince, { stop_roas: '1.4' }, defaults), { stop_roas: 1.4 });
});

test('a typed value equal to the saved one is no change', () => {
    assert.deepEqual(ruleChanges({ stop_roas: 1.2 }, { stop_roas: '1.2' }, { stop_roas: 1 }), {});
    assert.deepEqual(ruleChanges({ stop_roas: 1.2 }, null, { stop_roas: 1 }), {});
});

// --- Audiences: few sales could be luck (owner, 18 Dec 2026) ------------------------------------------------------------

test('a group with 1 to 4 sales is marked as few sales; none or 5 and more are not', () => {
    assert.deepEqual([0, 1, 4, 5, 30].map(fewSales), [false, true, true, false, false]);
});

test('a tile names the figure before today only when today was left out of its change', () => {
    assert.equal(withoutToday({ value: 6100, compared_value: 6000 }), true);
    assert.equal(withoutToday({ value: 7000, compared_value: 7000 }), false);
    assert.equal(withoutToday({ value: 7000 }), false); // older answers have no compared figure
});
