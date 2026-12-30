// Run with: node --test tests/shipping-parcel-status.test.mjs   (from the frontend folder; no packages needed)
// An order is listed in its worst parcel's section with all its parcels (owner, 11 Dec 2026: "Invalid tracking"
// showed numbers that scan). Each row says what its own parcel is doing.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { handCheckCounts, lateReasons, parcelStatus } from '../src/lib/shipping.js';

test('a moving parcel listed with an Invalid tracking order shows its own state and why it is listed', () => {
    assert.deepEqual(parcelStatus({ cat: 'invalid', ownCat: 'on_track', packages: 2 }),
        { cat: 'on_track', note: 'Listed with its order: another parcel is in Invalid tracking' });
});

test('the parcel that has no carrier word, in an order of two, says it is the one to check', () => {
    assert.deepEqual(parcelStatus({ cat: 'invalid', ownCat: 'invalid', packages: 2 }),
        { cat: 'invalid', note: 'This parcel needs the check' });
});

test('every hand-check section names its parcel the same way', () => {
    for (const cat of ['tracking_missing', 'checks'])
        assert.equal(parcelStatus({ cat, ownCat: cat, packages: 3 }).note, 'This parcel needs the check');
});

test('an order of one parcel needs no note', () => {
    assert.deepEqual(parcelStatus({ cat: 'invalid', ownCat: 'invalid', packages: 1 }), { cat: 'invalid', note: '' });
});

test('a late order of several parcels is not a hand check, so no parcel is singled out', () => {
    assert.deepEqual(parcelStatus({ cat: 'red', ownCat: 'red', packages: 2 }), { cat: 'red', note: '' });
});

const PICKUP = [{ type: 'carrier_pickup', label: 'Waiting for customer pickup', detail: 'Tell the customer.' }];

test('a Yellow, Orange or Critical parcel says what is wrong with it', () => {
    for (const cat of ['yellow', 'orange', 'red'])
        assert.deepEqual(lateReasons({ cat, ownCat: cat, issues: PICKUP }), PICKUP, cat);
    assert.deepEqual(lateReasons({ cat: 'red', issues: PICKUP }), PICKUP);
    assert.deepEqual(lateReasons({ cat: 'red', ownCat: 'red' }), []);
});

test('a late parcel keeps its reason when its order is listed under a worse parcel', () => {
    assert.deepEqual(lateReasons({ cat: 'red', ownCat: 'orange', issues: PICKUP }), PICKUP);
    assert.deepEqual(lateReasons({ cat: 'invalid', ownCat: 'yellow', issues: PICKUP }), PICKUP);
});

test('a fresh parcel with a problem says so when its order is listed under a late one', () => {
    for (const cat of ['yellow', 'orange', 'red'])
        assert.deepEqual(lateReasons({ cat, ownCat: 'checks', issues: PICKUP }), PICKUP, cat);
});

test('the reason is not added in Needs checks or outside the active sections', () => {
    assert.deepEqual(lateReasons({ cat: 'checks', ownCat: 'checks', issues: PICKUP }), []);
    assert.deepEqual(lateReasons({ cat: 'resolved', ownCat: 'red', issues: PICKUP }), []);
});

test('the hand-check counts add up to the list, late orders and fresh customs holds included', () => {
    const rows = ['tracking_missing', 'invalid', 'invalid', 'checks', 'red', 'on_track', 'yellow', 'orange'].map((section) => ({ section }));
    const counts = handCheckCounts({ tracking_missing: 1, invalid: 2, checks: 1 }, rows);
    assert.deepEqual(counts.map((c) => [c.key, c.orders]),
        [['tracking_missing', 1], ['invalid', 2], ['checks', 1], ['red', 1], ['late', 2], ['held', 1]]);
    assert.equal(counts.reduce((sum, c) => sum + c.orders, 0), rows.length);
});

test('nothing to check, or the list not loaded yet, counts 0', () => {
    assert.ok(handCheckCounts({}, []).every((c) => c.orders === 0));
    assert.ok(handCheckCounts(undefined, undefined).every((c) => c.orders === 0));
});

test('outside the active sections (Reshipped, Resolved) the row keeps the list\'s own label', () => {
    assert.deepEqual(parcelStatus({ cat: 'reshipped', ownCat: 'on_track', packages: 2 }), { cat: 'reshipped', note: '' });
});

test('a row without its own section (older data) keeps the order\'s', () => {
    assert.deepEqual(parcelStatus({ cat: 'invalid', ownCat: undefined, packages: 1 }), { cat: 'invalid', note: '' });
});
