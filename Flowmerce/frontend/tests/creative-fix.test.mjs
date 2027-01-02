// Run with: node --test tests/creative-fix.test.mjs   (from the frontend folder; no packages needed)
// Creative > "Fix this ad" (owner, 31 Dec 2026; CREATIVE_FIX_ADS): the words of every verdict, no money in them, and what a
// card shows once the earlier sales are known. The verdicts are the server's (tests/unit/creative/test_diagnosis.py).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as f from '../src/lib/creativeFix.js';

const opening = { verdict: 'fix_opening', point: 'p1', lacking: { share: 18.2, usual: 24 }, learnFrom: { adId: '9', name: 'CR396', match: 'product', share: 33.6 }, changes: ['hook_first_shot'], differs: [] };
const click = { ...opening, verdict: 'fix_click', point: 'click', lacking: { share: 1.93, usual: 3.2 }, learnFrom: { ...opening.learnFrom, match: 'other', share: 5.02 }, changes: ['headline'] };

test('a weak point is said with its figure beside the usual', () => {
    assert.deepEqual(f.verdictWords(opening), ['Lacking: the opening', '18% stay through it; 24% is usual here.', 'warn']);
    assert.deepEqual(f.verdictWords(click).slice(0, 2), ['Lacking: the click', '1.9% of the people shown it click; 3.2% is usual here.']);
    assert.equal(f.verdictWords({ ...opening, verdict: 'fix_later', point: 'p3' })[0], 'Lacking: the middle');
});

test('every other verdict says what to do', () => {
    const say = (verdict, card, more) => f.verdictWords({ verdict, ...more }, card).slice(0, 2).join('. ');
    assert.equal(say('keep', { verdict: 'winner' }), 'Keep it running. ');
    assert.equal(say('keep', { verdict: 'average' }), 'Keep. Doing its job; nothing to fix.');
    assert.equal(say('keep', { verdict: 'winner', running: false }), 'Nothing to fix. ', 'beside the pill Not running');
    // The change is named by changeLine and the card's own title, so the words here never name another one.
    for (const point of ['p1', 'click']) assert.match(say('bring_back', {}, { point }), /worn out\. Make the same ad again with one thing changed\.$/);
    assert.match(say('not_the_ad'), /product page, the price and the offer/);
    assert.match(say('stop', {}, { kindLosses: 4 }), /lost 4 times here and never won/);
    assert.match(say('stop', {}, { kindLosses: null }), /sold nothing in a fair test/);
    assert.match(say('sells_elsewhere', { marketplace: 'Etsy' }), /sells on Etsy, and Meta does not see/);
    assert.match(say('no_clear_reason'), /No single weak point/);
});

test('the winner to learn from says what it does there and how near it is', () => {
    assert.equal(f.lessonLine(opening), '34% stay through it; a winner for this product.');
    assert.equal(f.lessonLine(click), '5.0% of the people shown it click; the nearest winner; it sells something else.');
    assert.equal(f.lessonLine({ ...opening, learnFrom: { ...opening.learnFrom, share: null, match: 'category' } }), 'a winner in the same category.');
    assert.equal(f.lessonLine({ ...opening, learnFrom: null }), 'No winner to learn from yet.');
    assert.equal(f.changeLine(opening), 'First change to try: a new opening shot.');
});

test('every change the server may name has words', () => {
    const rules = readFileSync(new URL('../../src/flowmerce/modules/creative/diagnosis.py', import.meta.url), 'utf8');
    const named = [...rules.matchAll(/^[A-Z_]*CHANGES = \((.*)\)/gm)].flatMap((m) => [...m[1].matchAll(/"(\w+)"/g)].map((x) => x[1]));
    assert.ok(named.length >= 10);
    for (const change of named) assert.doesNotMatch(f.changeLine({ changes: [change] }), /undefined/);
});

test('no new version is offered where it cannot help, a winner keeps its own', () => {
    const offers = (verdict, result = 'loser') => f.offersVersion({ verdict: result, fix: { verdict } });
    assert.deepEqual(['not_the_ad', 'stop', 'no_clear_reason', 'sells_elsewhere', 'fix_click'].map((v) => offers(v)), [false, false, true, true, true]);
    assert.ok(offers('keep', 'winner') && !offers('keep', 'average'));
    assert.ok(f.offersVersion({ verdict: 'average' }), 'as today while the verdicts are off');
});

test('the earlier sales bring the verdict and its quarter, and drop what was on screen at the old one', () => {
    const left = { from: 1, to: 3, seen: ['Table'] };
    const c = { adId: '1', verdict: 'loser', fix: { verdict: 'stop' }, video: { parts: {}, gap: { part: 'p2' } }, notes: { opening: 'x', left } };
    const moved = f.confirmedCard(c, { ...opening, gap: { part: 'p1' } });
    assert.deepEqual([moved.fix, moved.video.gap.part, moved.notes], [opening, 'p1', { opening: 'x', left: null }]);
    assert.deepEqual(f.confirmedCard(c, { ...opening, gap: { part: 'p2' } }).notes.left, left);
    assert.equal(f.confirmedCard(c, undefined), c);
    assert.equal(c.notes.left, left, 'the answer that was read is not changed');
    const image = { adId: '2', verdict: 'loser', fix: {}, video: null, notes: null };
    assert.deepEqual(f.confirmedCard(image, { ...click, gap: null }), { ...image, fix: click });
});

test('a card with a verdict names one quarter only', () => {
    const c = { verdict: 'loser', fix: opening, video: { gap: { part: 'p1' } } };
    assert.ok(!f.keepsViewersLine(c));
    assert.ok(f.keepsViewersLine({ ...c, verdict: 'winner' }));
    assert.ok(f.keepsViewersLine({ ...c, video: { gap: null } }));
    assert.ok(f.keepsViewersLine({ ...c, fix: undefined }));
});

test('To fix holds the ads worth fixing, Stop those not to remake', () => {
    const of = (verdict) => ({ fix: { verdict } });
    assert.deepEqual(['bring_back', 'fix_later', 'stop', 'keep'].map((v) => f.hasFixResult(of(v), 'fix')), [true, true, false, false]);
    assert.ok(f.hasFixResult(of('stop'), 'stop') && !f.hasFixResult({}, 'stop') && !f.hasFixResult({}, 'fix'));
});

test('how the winner is made differently', () => {
    assert.deepEqual(f.differences({ differs: [{ what: 'visual_style', this: 'product_flatlay', winner: 'lifestyle_room' }] }), [['Look', 'product_flatlay', 'lifestyle_room']]);
    assert.deepEqual(f.differences({}), []);
});
