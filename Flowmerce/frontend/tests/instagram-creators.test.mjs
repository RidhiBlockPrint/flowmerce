// Run with: node --test tests/instagram-creators.test.mjs   (from the frontend folder; no packages needed)
// Instagram > Creators and Collaborations (owner, 17 Dec 2026; docs/plans/instagram-creators.md): the plain helpers
// behind the two pages. The score, gates, red flags and reminder dates are the server's (backend tests/unit/instagram);
// these pin how the screens show them.
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
    allowedDecisions, centsToAmount, changedOnly, costPerPost, creatorHistoryText, fillIn, handleText, moneyText, postShareText, printsText,
    rateText, scoreText, stageLabel, stageRows, undoOf, weightsTotal,
} from '../src/lib/instagramCreators.js';
import { PAGE_TABS } from '../src/lib/instagram.js';

const GATES = ['public_account', 'us_audience', 'no_fake_growth', 'recent_post'];
const allPass = Object.fromEntries(GATES.map((k) => [k, 'pass']));

test('four passed gates allow every decision', () => {
    assert.deepEqual(allowedDecisions(allPass, GATES), ['found', 'proceed', 'conditional', 'drop']);
});

test('one failed gate allows only Found or Drop, even with the others passed', () => {
    assert.deepEqual(allowedDecisions({ ...allPass, us_audience: 'fail' }, GATES), ['found', 'drop']);
});

test('a gate not known yet, or never marked, allows Conditional at most', () => {
    assert.deepEqual(allowedDecisions({ ...allPass, recent_post: 'unknown' }, GATES), ['found', 'conditional', 'drop']);
    assert.deepEqual(allowedDecisions({}, GATES), ['found', 'conditional', 'drop'], 'a new creator');
    assert.deepEqual(allowedDecisions(null, GATES), ['found', 'conditional', 'drop']);
});

test('a fail outweighs a gate not known', () => {
    assert.deepEqual(allowedDecisions({ public_account: 'fail' }, GATES), ['found', 'drop']);
});

test('rates show as percents with one decimal, and a dash with no followers', () => {
    assert.equal(rateText(0.0254), '2.5%');
    assert.equal(rateText(0), '0.0%', 'zero engagement is a real figure, not missing');
    assert.equal(rateText(null), '—');
    assert.equal(rateText(undefined), '—');
});

test('the score reads out of 100, and "Not rated" only before any rating', () => {
    assert.equal(scoreText(72), '72 / 100');
    assert.equal(scoreText(0), '0 / 100', 'all ratings 0 is a score');
    assert.equal(scoreText(null), 'Not rated');
});

test('money is shown per currency and never added across currencies', () => {
    assert.equal(moneyText({ USD: 8150, INR: 50000 }), '$81.50 · ₹500.00');
    assert.equal(moneyText({ USD: 0 }), '—', 'no sales is a dash');
    assert.equal(moneyText({}), '—');
    assert.equal(moneyText(null), '—');
});

test('money with no known currency shows a plain amount, never dollars', () => {
    assert.equal(moneyText({ '': 2450 }), '24.50');
});

test('cost per post divides the typed costs by the posts of those same rounds', () => {
    assert.equal(costPerPost({ cost_cents: 4900, costed_posts: 2, net: { USD: 100 } }), '$24.50');
    assert.equal(costPerPost({ cost_cents: 5000, costed_posts: 3, net: { USD: 1 } }), '$16.67', 'rounded once, at the edge');
});

test('cost per post is a dash with no costed post (never a division by zero)', () => {
    assert.equal(costPerPost({ cost_cents: 2450, costed_posts: 0, net: {} }), '—');
    assert.equal(costPerPost(null), '—');
});

test('cost per post guesses no currency: none or two in the code sales give a plain amount', () => {
    assert.equal(costPerPost({ cost_cents: 4900, costed_posts: 2, net: {} }), '24.50');
    assert.equal(costPerPost({ cost_cents: 4900, costed_posts: 2, net: { USD: 1, INR: 1 } }), '24.50');
});

test('a stored cost goes back into the form as an amount, and none stays blank', () => {
    assert.equal(centsToAmount(2450), '24.50');
    assert.equal(centsToAmount(0), '0.00', 'a free gift is typed as 0');
    assert.equal(centsToAmount(null), '');
});

test('a template is filled in as plain text with the name, prints and brand', () => {
    const t = 'Hi {name}, may we send {product} from {brand}?';
    assert.equal(fillIn(t, { name: 'Maya', handle: 'linen.and.light', product: 'Indigo Quilt', brand: 'ridhi' }),
        'Hi Maya, may we send Indigo Quilt from Ridhi Block Print?');
});

test('with no name the handle is used, and words not known are left for the person to write', () => {
    assert.equal(fillIn('Hi {name}, we loved {post you liked}.', { handle: 'linen.and.light' }), 'Hi @linen.and.light, we loved {post you liked}.');
    assert.equal(fillIn('Send {product} to {handle}', {}), 'Send {product} to {handle}', 'nothing known: placeholders stay');
});

test('a filled-in template stays text: markup in a name is not turned into HTML', () => {
    assert.equal(fillIn('Hi {name}', { name: '<b>x</b>' }), 'Hi <b>x</b>');
    assert.equal(fillIn(null, {}), '');
});

test('the prints of a round read as a list in words', () => {
    assert.equal(printsText([{ title: 'Indigo Quilt' }]), 'Indigo Quilt');
    assert.equal(printsText([{ title: 'A' }, { title: 'B' }]), 'A and B');
    assert.equal(printsText([{ title: 'A' }, { title: 'B' }, { title: 'C' }]), 'A, B and C');
    assert.equal(printsText([]), '');
    assert.equal(printsText(null), '');
});

test('each stage shows its date, Skipped, or nothing, in the server\'s order', () => {
    const list = [{ key: 'contacted', label: 'Contacted' }, { key: 'follow_up_1', label: 'Follow-up 1' }, { key: 'agreed', label: 'Agreed' }];
    assert.deepEqual(stageRows({ contacted: { on: '2026-12-01' }, follow_up_1: { skipped: true } }, list), [
        { key: 'contacted', label: 'Contacted', on: '2026-12-01', skipped: false },
        { key: 'follow_up_1', label: 'Follow-up 1', on: '', skipped: true },
        { key: 'agreed', label: 'Agreed', on: '', skipped: false },
    ]);
    assert.deepEqual(stageRows(null, []), []);
    assert.equal(stageLabel('agreed', list), 'Agreed');
    assert.equal(stageLabel('closed', list), 'closed', 'a stage the list lacks keeps its key');
});

test('a forgotten creator is named "Removed creator", never by a stale handle', () => {
    assert.equal(handleText('linen.and.light'), '@linen.and.light');
    assert.equal(handleText(null), 'Removed creator');
    assert.equal(handleText(''), 'Removed creator');
});

test('a save sends only the fields that changed', () => {
    const before = { notes: 'a', followers: 100, niche_tags: ['home'], archived: false };
    assert.deepEqual(changedOnly(before, { ...before, notes: 'b' }), { notes: 'b' });
    assert.deepEqual(changedOnly(before, { ...before, niche_tags: ['home', 'hosting'] }), { niche_tags: ['home', 'hosting'] });
    assert.deepEqual(changedOnly(before, { ...before }), {});
    assert.deepEqual(changedOnly({ notes: null }, { notes: null }), {}, 'blank stays blank');
});

test('history lines read in words', () => {
    assert.equal(creatorHistoryText({ change: { created: true } }), 'Added');
    assert.equal(creatorHistoryText({ change: { created: 2 } }), 'Gift round 2 started');
    assert.equal(creatorHistoryText({ change: { stages: ['gift_sent'] } }), 'Stages: gift sent');
    assert.equal(creatorHistoryText({ change: { contact_email: true, gift_cost_cents: true } }), 'Changed contact email, gift cost');
    assert.equal(creatorHistoryText({ change: { do_not_work: true } }), 'Marked Do not work with');
    assert.equal(creatorHistoryText({}), 'Changed');
});

test('weights add up as typed, blanks count as 0', () => {
    assert.equal(weightsTotal({ a: 25, b: '20', c: '', d: 55 }), 100);
    assert.equal(weightsTotal({}), 0);
    assert.equal(weightsTotal(null), 0);
});

test('Creators and Collaborations are real Instagram pages', () => {
    assert.ok(PAGE_TABS.includes('creators') && PAGE_TABS.includes('collabs'));
});

test('the share of gifts that became posts reads as a whole percent, and nothing before a gift', () => {
    assert.equal(postShareText({ gifts: 2, posts: 1 }), '50% of gifts');
    assert.equal(postShareText({ gifts: 3, posts: 2 }), '67% of gifts', 'rounded once');
    assert.equal(postShareText({ gifts: 4, posts: 0 }), '0% of gifts', 'no post yet is a real 0%');
    assert.equal(postShareText({ gifts: 0, posts: 0 }), '');
    assert.equal(postShareText(null), '');
});

test('undoing a press puts the dates and fields back as they were', () => {
    const round = { stages: { contacted: { on: '2026-12-01' }, declined: { on: '2026-12-05' } }, posted_url: null, close_outcome: null };

    assert.deepEqual(undoOf(round, { stages: { agreed: { on: '2026-12-24' }, declined: null } }), { stages: { agreed: null, declined: { on: '2026-12-05' } } });
    assert.deepEqual(undoOf(round, { stages: { posted: { on: '2026-12-24' } }, posted_url: 'https://www.instagram.com/p/A/' }), { posted_url: '', stages: { posted: null } });
    assert.deepEqual(undoOf(round, { close_outcome: 'repeat' }), { close_outcome: '', stages: { closed: null } }, 'closing also dates Closed');
});

test('the history names an arrival date Flowmerce filled in', () => {
    assert.equal(creatorHistoryText({ change: { gift_order: 'RBP-GIFT-1', arrived: '2026-12-21' } }), 'Gift order RBP-GIFT-1 delivered by Amazon: arrival date filled in');
});

test('a round shows its dates only when "Fix a date" is opened', () => {
    const screen = readFileSync(new URL('../src/components/instagramCollabs.jsx', import.meta.url), 'utf8');
    const stages = screen.slice(screen.indexOf('function Stages('), screen.indexOf('function formOf'));

    assert.match(stages, /<details aria-label="Stages">/);
    assert.doesNotMatch(stages, /<details[^>]* open/);
    assert.match(screen, /<RoundNow page=\{page\}/);
});
