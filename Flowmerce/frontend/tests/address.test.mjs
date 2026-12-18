// Run with: node --test tests/address.test.mjs   (from the frontend folder; no packages needed)
// Links and the Back button (owner approved 18 Dec 2026, after the Ads tester review): a shared link opens the brand
// it names, the top bar stays the only brand switch, a new tab is a Back step while a filter is not, and the top bar's
// Back button never leaves Flowmerce.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import {
    addressStep, backStaysInApp, brandFromLink, brandStep, depthOnArrival, keepBrand, keptBrandStep, linkWithBrand, startingBrand, stepKey,
    stepsBackTo, withBrand,
} from '../src/lib/address.mjs';

const BOTH = ['ridhi', 'cpc'];
const RIDHI_ONLY = ['ridhi'];

test('a link names a brand the person may see', () => {
    assert.equal(brandFromLink('?brand=cpc', BOTH), 'cpc');
    assert.equal(brandFromLink('tab=ads&brand=ridhi', BOTH), 'ridhi');
    assert.equal(brandFromLink('brand=all', BOTH), 'all');
});

test('a link naming a brand the person may not see, or none, names nothing', () => {
    assert.equal(brandFromLink('brand=cpc', RIDHI_ONLY), null);
    assert.equal(brandFromLink('brand=amazon', BOTH), null);
    assert.equal(brandFromLink('brand=', BOTH), null);
    assert.equal(brandFromLink('', BOTH), null);
    assert.equal(brandFromLink('tab=ads', BOTH), null);
});

test('opening a shared link starts on its brand, not the one this browser remembers', () => {
    assert.equal(startingBrand('?brand=cpc', 'ridhi', BOTH), 'cpc');
    assert.equal(startingBrand('?brand=all', 'ridhi', BOTH), 'all');
});

test('without a brand in the link, the remembered brand stays if the person may still see it', () => {
    assert.equal(startingBrand('', 'ridhi', BOTH), 'ridhi');
    assert.equal(startingBrand('', 'cpc', RIDHI_ONLY), 'all');
    assert.equal(startingBrand('brand=cpc', 'cpc', RIDHI_ONLY), 'all');
    assert.equal(startingBrand('', undefined, BOTH), 'all');
});

test('adding the brand keeps the rest of the address and its order', () => {
    assert.equal(withBrand('tab=ads&r=7d', 'cpc'), 'tab=ads&r=7d&brand=cpc');
    assert.equal(withBrand('brand=ridhi&tab=ads', 'cpc'), 'brand=cpc&tab=ads');
    assert.equal(withBrand('', 'all'), 'brand=all');
});

test('an address with no brand gets the brand on screen', () => {
    assert.deepEqual(brandStep('tab=ads', 'ridhi', BOTH), { write: 'tab=ads&brand=ridhi' });
    assert.deepEqual(brandStep('', 'all', BOTH), { write: 'brand=all' });
});

test('an address naming a brand the person may not see is overwritten with the brand on screen', () => {
    assert.deepEqual(brandStep('brand=cpc&tab=ads', 'ridhi', RIDHI_ONLY), { write: 'brand=ridhi&tab=ads' });
});

test('a link naming another brand the person may see selects it', () => {
    assert.deepEqual(brandStep('brand=cpc', 'ridhi', BOTH), { adopt: 'cpc' });
    assert.deepEqual(brandStep('tab=ads&brand=all', 'cpc', BOTH), { adopt: 'all' });
});

// Back keeps the brand chosen in the top bar (owner, 18 Dec 2026: "keep the top bar brand on Back").
test('Back to a step viewed on another brand keeps the top-bar brand and writes it into that step', () => {
    assert.deepEqual(keptBrandStep('tab=ads&brand=cpc', 'ridhi'), { write: 'tab=ads&brand=ridhi' });
    assert.deepEqual(keptBrandStep('brand=ridhi&post=7', 'all'), { write: 'brand=all&post=7' });
});

test('Back to a step with no brand in its address gets the top-bar brand', () => {
    assert.deepEqual(keptBrandStep('tab=ads', 'cpc'), { write: 'tab=ads&brand=cpc' });
});

test('Back to a step already on the top-bar brand needs nothing', () => {
    assert.equal(keptBrandStep('tab=ads&brand=cpc', 'cpc'), null);
});

test('the frame keeps the brand on a step reached with Back or Forward, and takes it only from a link', () => {
    const app = readFileSync(new URL('../src/lib/app.jsx', import.meta.url), 'utf8');
    assert.match(app, /const byHistory = cameThroughHistory\(\);/);
    assert.match(app, /byHistory \? keptBrandStep\(query, brandNow\.current\)/);
    const nav = readFileSync(new URL('../src/lib/nav.js', import.meta.url), 'utf8');
    assert.match(nav, /throughHistory = byBack;/);
    // Heard as the file loads, before Next.js draws the earlier page: inside markStepDepth it was heard too late.
    assert.match(nav, /^if \(typeof window !== 'undefined'\) window\.addEventListener\('popstate'/m);
});

test('an address that already agrees with the screen needs nothing', () => {
    assert.equal(brandStep('tab=ads&brand=cpc', 'cpc', BOTH), null);
});

test('a brand the person may no longer see is written once, never in a loop', () => {
    assert.equal(brandStep('brand=cpc', 'cpc', RIDHI_ONLY), null);
});

test('a page never changes the brand: the address it replaces decides', () => {
    assert.equal(keepBrand('tab=ads&brand=all', 'tab=overview&brand=cpc'), 'tab=ads&brand=cpc');
    assert.equal(keepBrand('status=draft', 'brand=ridhi'), 'status=draft&brand=ridhi');
    assert.equal(keepBrand('', 'brand=ridhi'), 'brand=ridhi');
});

test('with no brand in the address yet, a page cannot put one there', () => {
    assert.equal(keepBrand('tab=ads&brand=cpc', 'tab=overview'), 'tab=ads');
});

test('moving to another tab is a new Back step, even when the page asked to replace', () => {
    assert.equal(addressStep('tab=overview', 'tab=campaigns', { replace: true }), 'push');
    assert.equal(addressStep('', 'tab=checks', { replace: true }), 'push');
    assert.equal(addressStep('tab=checks', '', { replace: true }), 'push');
});

test('a filter change on the same tab replaces the step when the page asks', () => {
    assert.equal(addressStep('tab=ads&r=7d', 'tab=ads&r=28d', { replace: true }), 'replace');
    assert.equal(addressStep('status=draft', 'status=', { replace: true }), 'replace');
});

test('opening a panel on the same tab is a step when the page does not ask to replace', () => {
    assert.equal(addressStep('tab=calendar', 'tab=calendar&post=12'), 'push');
});

test('the first Flowmerce page in a browser tab has depth 0', () => {
    assert.equal(depthOnArrival(null, null), 0);
    assert.equal(depthOnArrival({ __NA: true }, undefined), 0);
});

test('a page opened from the sidebar is one deeper than the page before it', () => {
    assert.equal(depthOnArrival({ __NA: true }, 0), 1);
    assert.equal(depthOnArrival({ __NA: true }, 4), 5);
});

test('a step keeps the depth it stored (Back, Forward, reload)', () => {
    assert.equal(depthOnArrival({ fmDepth: 2 }, 7), 2);
    assert.equal(depthOnArrival({ fmDepth: 0 }, 3), 0);
});

test('the Back button goes back only when an earlier Flowmerce page is there', () => {
    assert.equal(backStaysInApp({ fmDepth: 1 }), true);
    assert.equal(backStaysInApp({ fmDepth: 0 }), false);
    assert.equal(backStaysInApp(null), false);
    assert.equal(backStaysInApp({ __NA: true }), false);
});

test('a step reached with Back that stored no depth (made before this change) counts as the first page', () => {
    assert.equal(depthOnArrival({ __NA: true }, 4, { byBack: true }), 0);
    assert.equal(depthOnArrival({ fmDepth: 3 }, 4, { byBack: true }), 3);
});

test('the brand is not part of a step: a top-bar click while a panel is open keeps it the same step', () => {
    assert.equal(stepKey('/instagram', 'brand=cpc&post=12'), stepKey('/instagram', 'post=12&brand=ridhi'));
    assert.equal(stepKey('/instagram', 'brand=cpc'), '/instagram');
    assert.equal(stepKey('/ads', 'tab=today&brand=all'), '/ads?tab=today');
});

// Steps a page load added, each to the step it was added on: list -> creator -> the creator's round.
const LIST = '/instagram?tab=lists';
const CREATOR = '/instagram?tab=lists&creator=7';
const ROUND = '/instagram?tab=lists&collab=3';
const CHAIN = new Map([[CREATOR, LIST], [ROUND, CREATOR]]);

test('closing a panel opened from the list goes back one step', () => {
    assert.equal(stepsBackTo(CHAIN, CREATOR, LIST, 5), 1);
});

test("closing a creator's round goes back past the creator too, straight to the list", () => {
    assert.equal(stepsBackTo(CHAIN, ROUND, LIST, 5), 2);
});

test('a panel opened from a shared link is closed by replacing, not by Back', () => {
    assert.equal(stepsBackTo(new Map(), CREATOR, LIST, 5), 0);
    assert.equal(stepsBackTo(CHAIN, '/instagram?tab=calendar&post=1', '/instagram?tab=calendar', 5), 0);
});

test('nothing open: no step back', () => {
    assert.equal(stepsBackTo(CHAIN, LIST, LIST, 5), 0);
});

test('sidebar links name the brand on screen, after any tab they carry', () => {
    assert.equal(linkWithBrand('/shipping', 'cpc'), '/shipping?brand=cpc');
    assert.equal(linkWithBrand('/shipping?tab=checks', 'all'), '/shipping?tab=checks&brand=all');
    assert.equal(linkWithBrand('/', 'ridhi'), '/?brand=ridhi');
});

test("a creator opened again from their own round: closing replaces instead of going round in a circle", () => {
    const circle = new Map([[CREATOR, ROUND], [ROUND, CREATOR]]);
    assert.equal(stepsBackTo(circle, CREATOR, LIST, 50), 0);
});

test('closing never goes back further than the Flowmerce steps before this one', () => {
    assert.equal(stepsBackTo(CHAIN, ROUND, LIST, 1), 0);
    assert.equal(stepsBackTo(CHAIN, ROUND, LIST, 2), 2);
    assert.equal(stepsBackTo(CHAIN, CREATOR, LIST, 0), 0);
});
