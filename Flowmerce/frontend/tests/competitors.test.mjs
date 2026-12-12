// Competitors (owner, 10 Dec 2026): the answer line, why a row has no figures, the Ad Library link, running days and the
// Edit list's filters. Plain helpers from src/lib/competitors.js; no network.
import test from 'node:test';
import assert from 'node:assert/strict';
import { adLibraryLink, comparedFor, filterList, isLongRunning, leaders, missingText, runningDays, sharePct, speedAnswer } from '../src/lib/competitors.js';

const site = (name, lcp, ours = false) => ({ name, ours, status: lcp === null ? 'no_data' : 'ok', devices: { phone: { lcp: { p75: lcp } } } });

test('the answer says how fast our store loads on phones and how many compared competitors are faster', () => {
    const got = speedAnswer([site('Ridhi', 2300, true), site('A', 2100), site('B', 3400), site('C', null)]);
    assert.equal(got, 'On phones, Ridhi loads in 2.30 s; 1 of 2 competitors with figures is faster.');
});

test('on All both stores get their own sentence', () => {
    const got = speedAnswer([site('Ridhi', 2300, true), site('Cotton Print Club', 2900, true), site('A', 2500)]);
    assert.match(got, /Ridhi loads in 2\.30 s; no competitor with figures is faster\. Cotton Print Club loads in 2\.90 s; 1 of 1 competitor with figures is faster\.$/);
});

test('on All each store is compared only with the competitors that compete with it', () => {
    const ridhi = { ...site('Ridhi', 2300, true), key: 'ridhi' };
    const cpc = { ...site('Cotton Print Club', 2900, true), key: 'cpc' };
    const ridhiOnly = { ...site('A', 2000), competes_with: 'ridhi' };
    const both = { ...site('B', 2600), competes_with: 'both' };
    assert.equal(speedAnswer([ridhi, cpc, ridhiOnly, both]),
        'On phones, Ridhi loads in 2.30 s; 1 of 2 competitors with figures is faster. Cotton Print Club loads in 2.90 s; 1 of 1 competitor with figures is faster.');
});

test('a competitor exactly as fast as us is not counted as faster', () => {
    assert.match(speedAnswer([site('Ridhi', 2300, true), site('A', 2300)]), /no competitor with figures is faster/);
});

test('two faster competitors are counted with a plural verb', () => {
    assert.match(speedAnswer([site('Ridhi', 3000, true), site('A', 2000), site('B', 2500), site('C', 3500)]), /2 of 3 competitors with figures are faster\.$/);
});

test('without figures for our store there is no answer line', () => {
    assert.equal(speedAnswer([site('Ridhi', null, true), site('A', 2100)]), null);
    assert.equal(speedAnswer([]), null);
});

test('our store alone gets an answer without a comparison', () => {
    assert.equal(speedAnswer([site('Ridhi', 2300, true)]), 'On phones, Ridhi loads in 2.30 s.');
});

test('a row without figures says why, with Google\u2019s message for an error', () => {
    assert.match(missingText({ status: 'no_website' }), /No website yet/);
    assert.match(missingText({ status: 'no_data' }), /too few Chrome visitors/);
    assert.match(missingText({ status: 'error', devices: { phone: { message: 'timed out' } } }), /\(timed out\)$/);
    assert.match(missingText({ status: 'something_new' }), /Not read yet/);
    assert.equal(missingText({ status: 'ok' }), '');
});

test('the Ad Library link searches the brand name, safely encoded', () => {
    const link = adLibraryLink('Fern & Table');
    assert.ok(link.startsWith('https://www.facebook.com/ads/library/?'));
    assert.equal(new URL(link).searchParams.get('q'), 'Fern & Table');
    assert.equal(new URL(link).searchParams.get('country'), 'US');
});

test('running days count whole days, and the playbook marks 30 and over', () => {
    assert.equal(runningDays('2026-11-10', '2026-12-10'), 30);
    assert.equal(runningDays('2026-02-28', '2026-03-01'), 1);
    assert.equal(runningDays('2026-12-11', '2026-12-10'), 0, 'a date a day ahead (time zones) is today, not negative');
    assert.equal(runningDays(null, '2026-12-10'), null);
    assert.equal(isLongRunning(30), true);
    assert.equal(isLongRunning(29), false);
    assert.equal(isLongRunning(null), false);
});

test('a share is a whole percent and a missing one a dash', () => {
    assert.equal(sharePct(0.667), '67%');
    assert.equal(sharePct(0), '0%');
    assert.equal(sharePct(null), '—');
});

test('the leading tag is the one most ads carry, and zero never leads', () => {
    const rows = [
        { value: 'table_hosting', theirs_share: 0.5, ours_share: 0 },
        { value: 'craft_story', theirs_share: 0.3, ours_share: 0.7 },
        { value: 'gift_idea', theirs_share: 0.2, ours_share: 0.3 },
    ];
    assert.deepEqual(leaders(rows), { theirs: { value: 'table_hosting', share: 0.5 }, ours: { value: 'craft_story', share: 0.7 } });
    assert.deepEqual(leaders([{ value: 'x', theirs_share: 0, ours_share: null }]), { theirs: null, ours: null });
});

test('a tie at the top is not called a lead', () => {
    const rows = [{ value: 'a', theirs_share: 0.4, ours_share: 0.5 }, { value: 'b', theirs_share: 0.4, ours_share: 0.5 }, { value: 'c', theirs_share: 0.2, ours_share: 0 }];
    assert.deepEqual(leaders(rows), { theirs: null, ours: null });
    assert.deepEqual(leaders([{ value: 'a', theirs_share: 1, ours_share: null }]).theirs, { value: 'a', share: 1 });
});

const LIST = [
    { name: 'Indigo Table', website: 'https://indigo.example.com', playbook_group: 'block_print', competes_with: 'both', active: true, compare_speed: true },
    { name: 'Quilt Co', website: null, playbook_group: 'home_textile', competes_with: 'ridhi', active: true, compare_speed: true },
    { name: 'Old Brand', website: null, playbook_group: 'block_print', competes_with: 'cpc', active: false, compare_speed: true },
];

test('the Edit list filters by name or website and by group', () => {
    assert.deepEqual(filterList(LIST, { text: 'INDIGO' }).map((r) => r.name), ['Indigo Table']);
    assert.deepEqual(filterList(LIST, { text: 'example.com' }).map((r) => r.name), ['Indigo Table']);
    assert.deepEqual(filterList(LIST, { group: 'block_print' }).map((r) => r.name), ['Indigo Table', 'Old Brand']);
    assert.equal(filterList(LIST).length, 3);
});

test('the count of compared brands per store leaves out brands no longer tracked', () => {
    assert.equal(comparedFor(LIST, 'ridhi'), 2);
    assert.equal(comparedFor(LIST, 'cpc'), 1);
});
